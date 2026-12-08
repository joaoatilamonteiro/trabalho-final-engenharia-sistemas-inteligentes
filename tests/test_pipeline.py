"""Testes unitarios das funcoes de baixar_dados.py com dados minusculos (nao dependem de arquivos)."""
import numpy as np
import pandas as pd
import pytest

import baixar_dados as bd

SUBS = ["N", "NE", "S", "SE"]


def _bandeiras(n=8, inicio="2020-01"):
    meses = pd.period_range(inicio, periods=n, freq="M")
    nomes = ["Verde", "Amarela", "Verde", "Vermelha P1", "Verde", "Escassez Hídrica", "Verde", "Verde"][:n]
    return pd.DataFrame({"mes": meses, "bandeira": nomes,
                         "cobranca": [int(x != "Verde") for x in nomes]})


def _ear(n=8, inicio="2020-01", incompleto_ultimo=False):
    linhas = []
    for i, m in enumerate(pd.period_range(inicio, periods=n, freq="M")):
        for s in SUBS:
            fim = 10.0 * (i + 1) + SUBS.index(s)
            linhas.append({"mes": m, "id_subsistema": s, "ear_fim": fim, "ear_media": fim - 1,
                           "ear_min": fim - 2, "dias": m.days_in_month, "completo": True,
                           "ear_var_mes": np.nan if i == 0 else 10.0})
    df = pd.DataFrame(linhas)
    if incompleto_ultimo:
        df.loc[df["mes"] == df["mes"].max(), "completo"] = False
    return df


# ------------------------------------------------------------ defasagem (sem vazamento)
def test_feature_do_mes_M_vem_do_mes_anterior():
    ds = bd.montar_dataset(_bandeiras(), _ear(), [])
    linha = ds[ds["mes"] == "2020-03"].iloc[0]
    # EAR de fev/2020 (i=1) no subsistema SE (indice 3) = 10*2 + 3
    assert linha["ear_pct_fim_SE_m1"] == 23.0
    assert linha["bandeira_m1"] == "Amarela" and linha["cobranca_m1"] == 1   # bandeira de fev


def test_primeiro_mes_fica_sem_features():
    ds = bd.montar_dataset(_bandeiras(), _ear(), [])
    assert ds.iloc[0].filter(like="_m1").isna().all()


def test_mes_do_ear_incompleto_nao_vira_feature():
    ds = bd.montar_dataset(_bandeiras(), _ear(incompleto_ultimo=True), [])
    # o EAR de 2020-08 e incompleto -> a linha 2020-09 (mes seguinte ao ultimo rotulado) fica sem feature
    assert ds.iloc[-1]["mes"] == "2020-09"
    assert ds.iloc[-1].filter(like="ear_pct_fim").isna().all()


def test_ultima_linha_e_o_mes_seguinte_sem_alvo():
    ds = bd.montar_dataset(_bandeiras(), _ear(), [])
    assert ds.iloc[-1]["mes"] == "2020-09" and pd.isna(ds.iloc[-1]["cobranca"])


# ------------------------------------------------------------ treino x inferencia
def test_separacao_treino_inferencia_descartadas():
    ds = bd.montar_dataset(_bandeiras(), _ear(), [])
    feats = [c for c in ds.columns if c not in bd.COLS_ID + bd.COLS_ALVO]
    treino, infer, desc = bd.separar_treino_inferencia(ds, feats)
    assert infer["mes"].tolist() == ["2020-09"]
    assert set(desc["mes"]) == {"2020-01", "2020-02"}      # 1o mes: sem nada; 2o: sem variacao da EAR
    assert not treino[feats].isna().any().any() and treino["cobranca"].dtype.kind == "i"
    assert len(treino) + len(desc) == 8


def test_alvo_nunca_entra_nas_features():
    ds = bd.montar_dataset(_bandeiras(), _ear(), [])
    feats = [c for c in ds.columns if c not in bd.COLS_ID + bd.COLS_ALVO]
    assert not set(bd.COLS_ID + bd.COLS_ALVO) & set(feats)
    info = bd.montar_colunas(feats, [])
    assert info["proibidas_como_feature"] == ["mes", "bandeira", "cobranca"]


# ------------------------------------------------------------ ANEEL
def _csv_aneel(tmp_path, linhas):
    p = tmp_path / "aneel.csv"
    pd.DataFrame(linhas, columns=["DatCompetencia", "NomBandeiraAcionada"]).to_csv(p, sep=";", index=False)
    return p


def test_cobranca_so_zero_para_verde(tmp_path):
    p = _csv_aneel(tmp_path, [("2020-01-01", "Verde"), ("2020-02-01", "Amarela"),
                              ("2020-03-01", "Vermelha P2"), ("2020-04-01", "Escassez Hídrica")])
    assert bd.montar_bandeiras(p)["cobranca"].tolist() == [0, 1, 1, 1]


def test_duplicata_identica_e_aceita(tmp_path):
    p = _csv_aneel(tmp_path, [("2020-01-01", "Verde"), ("2020-01-01", "Verde"), ("2020-02-01", "Amarela")])
    assert len(bd.montar_bandeiras(p)) == 2


def test_duplicata_conflitante_para_o_script(tmp_path):
    p = _csv_aneel(tmp_path, [("2020-01-01", "Verde"), ("2020-01-01", "Amarela")])
    with pytest.raises(bd.SchemaInvalido, match="DIFERENTES"):
        bd.montar_bandeiras(p)


def test_aneel_sem_coluna_esperada(tmp_path):
    p = tmp_path / "x.csv"
    pd.DataFrame({"outra": [1]}).to_csv(p, sep=";", index=False)
    with pytest.raises(bd.SchemaInvalido):
        bd.montar_bandeiras(p)


# ------------------------------------------------------------ ENA / carga / PLD / GSF
def _csv_ena(tmp_path, ate="2020-03-31", renomear=False):
    dias = pd.date_range("2020-01-01", ate)
    linhas = [{"id_subsistema": s + " ", "nom_subsistema": "x", "ena_data": d.strftime("%Y-%m-%d"),
               "ena_bruta_regiao_mwmed": 100.0, "ena_bruta_regiao_percentualmlt": 80.0,
               "ena_armazenavel_regiao_mwmed": 90.0, "ena_armazenavel_regiao_percentualmlt": 70.0}
              for d in dias for s in SUBS]
    df = pd.DataFrame(linhas)
    if renomear:
        df = df.rename(columns={"ena_bruta_regiao_mwmed": "outro_nome"})
    p = tmp_path / "ena.csv"
    df.to_csv(p, sep=";", index=False)
    return p


def test_ena_usa_nomes_curtos_e_remove_espacos(tmp_path):
    w = bd.montar_extra_mensal("ena", [_csv_ena(tmp_path)])
    assert "ena_bruta_mwmed_media_SE" in w.columns and "ena_armaz_pctmlt_media_N" in w.columns
    assert not any(" " in c for c in w.columns)


def test_ena_descarta_ultimo_mes_incompleto(tmp_path):
    w = bd.montar_extra_mensal("ena", [_csv_ena(tmp_path, ate="2020-03-15")])
    assert [str(m) for m in w.index] == ["2020-01", "2020-02"]


def test_ena_com_coluna_renomeada_para_com_aviso(tmp_path):
    with pytest.raises(bd.SchemaInvalido, match="colunas ausentes"):
        bd.montar_extra_mensal("ena", [_csv_ena(tmp_path, renomear=True)])


def test_pld_normaliza_submercados(tmp_path):
    p = tmp_path / "pld.csv"
    pd.DataFrame({"MES_REFERENCIA": [202001] * 4, "SUBMERCADO": ["SUDESTE", "SUL", "NORDESTE", "NORTE"],
                  "PLD_MEDIA_MES": [100.0, 110.0, 120.0, 130.0]}).to_csv(p, index=False)
    w = bd.montar_pld_mensal([p])
    assert w.loc[pd.Period("2020-01"), "pld_rsmwh_SE"] == 100.0
    assert w.loc[pd.Period("2020-01"), "pld_rsmwh_medio"] == 115.0


def test_gsf_e_a_razao_geracao_sobre_garantia(tmp_path):
    p = tmp_path / "gsf.csv"
    pd.DataFrame({"SUBMERCADO": ["SE", "S"], "MES_REFERENCIA": [202001, 202001],
                  "GERACAO_MRE": [80.0, 70.0], "GARANTIA_FISICA_SAZONALIZADA_MRE": [100.0, 100.0]}
                 ).to_csv(p, index=False)
    assert bd.montar_gsf_mensal([p]).iloc[0, 0] == pytest.approx(0.75)


# ------------------------------------------------------------ dicionario
@pytest.mark.parametrize("col,trecho", [
    ("ear_pct_fim_NE_m1", "Nordeste"),
    ("ena_bruta_pctmlt_media_SE_m1", "Sudeste"),
    ("pld_rsmwh_medio_m1", "media dos submercados"),
    ("gsf_aprox_sin_m2", "M-2"),
    ("mes_do_ano", "sazonalidade"),
])
def test_descricao_das_colunas(col, trecho):
    assert trecho in bd.descrever(col)
