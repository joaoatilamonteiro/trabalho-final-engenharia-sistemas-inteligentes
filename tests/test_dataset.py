"""
Validacoes AUTOMATICAS das tabelas geradas por baixar_dados.py.

    pip install pytest
    pytest tests/test_dataset.py -v

Por padrao le os arquivos da raiz do repositorio. Para apontar para outra pasta:
    DATASET_DIR=/caminho pytest tests/test_dataset.py
Se as tabelas nao existirem (ex.: ainda nao rodou `dvc pull` ou o script), os testes sao PULADOS.
"""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baixar_dados import BANDEIRAS_CONHECIDAS

RAIZ = Path(os.getenv("DATASET_DIR", Path(__file__).resolve().parents[1]))
DADOS = RAIZ / "dados"
PROCESSADOS = DADOS / "processados"
INTERMEDIARIOS = DADOS / "intermediarios"


def _ler(nome, **kw):
    p = PROCESSADOS / nome
    if not p.exists():
        pytest.skip(f"{nome} nao encontrado em {PROCESSADOS} (rode baixar_dados.py ou dvc pull)")
    return pd.read_csv(p, **kw)


@pytest.fixture(scope="module")
def treino():
    return _ler("dataset_modelagem.csv")


@pytest.fixture(scope="module")
def inferencia():
    return _ler("dataset_inferencia.csv")


@pytest.fixture(scope="module")
def colunas():
    p = PROCESSADOS / "dataset_colunas.json"
    if not p.exists():
        pytest.skip("dataset_colunas.json nao encontrado")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- meses
def test_mes_unico_e_formato(treino):
    assert treino["mes"].is_unique, "ha meses repetidos"
    assert treino["mes"].str.fullmatch(r"\d{4}-\d{2}").all(), "formato de mes deve ser AAAA-MM"


def test_meses_consecutivos_sem_lacunas(treino):
    p = pd.PeriodIndex(treino["mes"], freq="M")
    esperado = pd.period_range(p.min(), p.max(), freq="M")
    assert list(p) == list(esperado), f"faltam meses: {[str(m) for m in esperado.difference(p)]}"


# ---------------------------------------------------------------- alvo
def test_alvo_sem_nulos_e_binario(treino):
    assert treino["cobranca"].notna().all()
    assert set(treino["cobranca"].unique()) <= {0, 1}


def test_bandeira_so_valores_conhecidos(treino):
    assert set(treino["bandeira"].unique()) <= set(BANDEIRAS_CONHECIDAS)


def test_cobranca_consistente_com_bandeira(treino):
    assert ((treino["bandeira"] != "Verde").astype(int) == treino["cobranca"]).all()


def test_as_duas_classes_existem(treino):
    assert treino["cobranca"].nunique() == 2, "o alvo precisa ter as duas classes"


# ---------------------------------------------------------------- features
def test_features_sem_nulos_na_tabela_de_treino(treino, colunas):
    nulos = treino[colunas["features"]].isna().sum()
    assert nulos.sum() == 0, f"features com nulos: {nulos[nulos > 0].to_dict()}"


def test_nenhuma_coluna_proibida_entre_as_features(colunas):
    proibidas = set(colunas["proibidas_como_feature"])
    assert not proibidas & set(colunas["features"]), "alvo/identificador vazou para as features"
    for c in colunas["features"] + colunas["features_extras_gsf"]:
        assert c == "mes_do_ano" or c[-3:] in ("_m1", "_m2", "_m3", "_m4"), (
            f"'{c}' nao tem sufixo de defasagem: pode estar usando dado do proprio mes-alvo")


def test_colunas_da_tabela_batem_com_o_dicionario(treino, colunas):
    assert list(treino.columns) == colunas["id"] + ["bandeira", "cobranca"] + colunas["features"]


def test_toda_feature_tem_descricao(colunas):
    sem = [c for c in colunas["features"] if not colunas["descricoes"].get(c)]
    assert not sem, f"features sem descricao no dicionario: {sem}"


# ---------------------------------------------------------------- faixas plausiveis
def test_ear_entre_0_e_100(treino):
    for c in [c for c in treino.columns if c.startswith(("ear_pct_fim", "ear_pct_media", "ear_pct_min"))]:
        assert treino[c].between(0, 100).all(), f"{c} fora de 0-100"
    for c in [c for c in treino.columns if c.startswith("ear_pct_var_mes")]:
        assert treino[c].between(-100, 100).all(), f"{c} fora de -100..100"


def test_grandezas_nao_negativas(treino):
    pref = ("ena_", "carga_", "pld_")
    for c in [c for c in treino.columns if c.startswith(pref)]:
        assert (treino[c] >= 0).all(), f"{c} tem valor negativo"


def test_variaveis_auxiliares(treino):
    assert treino["cobranca_m1"].isin([0, 1]).all()
    assert treino["mes_do_ano"].between(1, 12).all()
    assert (treino["mes_do_ano"] == pd.to_datetime(treino["mes"] + "-01").dt.month).all()


# ---------------------------------------------------------------- sem vazamento temporal
def test_bandeira_e_cobranca_m1_sao_do_mes_anterior(treino):
    """Para meses consecutivos, a feature *_m1 do mes M tem de ser o alvo do mes M-1."""
    t = treino.set_index(pd.PeriodIndex(treino["mes"], freq="M"))
    for m in t.index[1:]:
        ant = m - 1
        if ant in t.index:
            assert t.loc[m, "cobranca_m1"] == t.loc[ant, "cobranca"], f"cobranca_m1 errada em {m}"
            assert t.loc[m, "bandeira_m1"] == t.loc[ant, "bandeira"], f"bandeira_m1 errada em {m}"


def test_ear_m1_bate_com_o_fim_do_mes_anterior(treino):
    p = INTERMEDIARIOS / "ear_mensal.csv"
    if not p.exists():
        pytest.skip("dados/intermediarios/ear_mensal.csv nao encontrado")
    ear = pd.read_csv(p)
    ear = ear[ear["completo"]]
    for sub in ("SE", "NE"):
        s = ear[ear["id_subsistema"] == sub].set_index("mes")["ear_fim"]
        col = f"ear_pct_fim_{sub}_m1"
        for _, r in treino.sample(min(25, len(treino)), random_state=0).iterrows():
            ant = str(pd.Period(r["mes"], freq="M") - 1)
            assert ant in s.index, f"EAR de {ant} ausente em ear_mensal.csv"
            assert np.isclose(r[col], s[ant]), f"{col} em {r['mes']} nao e o fim de {ant}"


# ---------------------------------------------------------------- inferencia
def test_inferencia_sem_colunas_de_alvo(inferencia):
    assert not {"bandeira", "cobranca"} & set(inferencia.columns)


def test_inferencia_tem_as_mesmas_features_do_treino(inferencia, colunas):
    assert list(inferencia.columns) == colunas["id"] + colunas["features"]


def test_inferencia_e_posterior_ao_treino(inferencia, treino):
    assert len(inferencia) >= 1
    assert pd.Period(inferencia["mes"].min(), freq="M") > pd.Period(treino["mes"].max(), freq="M")


# ---------------------------------------------------------------- tabela com GSF
def test_tabela_gsf_valida_e_defasada():
    p = PROCESSADOS / "dataset_modelagem_gsf.csv"
    if not p.exists():
        pytest.skip("dataset_modelagem_gsf.csv nao encontrado")
    g = pd.read_csv(p)
    if g.empty:
        pytest.skip("GSF indisponivel nesta extracao (arquivo so com cabecalho)")
    col = [c for c in g.columns if c.startswith("gsf_")][0]
    assert g[col].notna().all() and g[col].between(0, 2).all(), "GSF fora da faixa plausivel (0-2)"
    assert g["cobranca"].notna().all() and g.isna().sum().sum() == 0
    mensal = INTERMEDIARIOS / "gsf_mensal.csv"
    if mensal.exists():
        gm = pd.read_csv(mensal).set_index("mes")["gsf_aprox_sin"]
        lag = int(col.rsplit("_m", 1)[1])
        for _, r in g.head(10).iterrows():
            ref = str(pd.Period(r["mes"], freq="M") - lag)
            assert np.isclose(r[col], gm[ref]), f"{col} em {r['mes']} deveria ser o GSF de {ref}"


def test_metadados_de_extracao_existem():
    p = DADOS / "metadados_extracao.json"
    if not p.exists():
        pytest.skip("metadados_extracao.json nao encontrado")
    meta = json.loads(p.read_text(encoding="utf-8"))
    for chave in ("dataset_gerado_em", "raw_atualizado_em", "ano_fim", "n_treino", "mes_a_prever"):
        assert chave in meta
