"""Gravacao das saidas: series intermediarias, datasets, dicionario de colunas e metadados."""

import json
from datetime import datetime

import pandas as pd

from .colunas import montar_colunas
from .config import COLS_ALVO, COLS_ID
from .dataset import separar_treino_inferencia


def salvar_series_intermediarias(dest, band, ear, extras, gsf):
    intermediarios = dest / "intermediarios"
    intermediarios.mkdir(parents=True, exist_ok=True)

    band.assign(mes=band.mes.astype(str)).to_csv(intermediarios / "bandeiras_mensal.csv", index=False)
    ear.assign(mes=ear.mes.astype(str)).to_csv(intermediarios / "ear_mensal.csv", index=False)

    if extras:
        pd.concat(extras, axis=1).reset_index().assign(
            mes=lambda d: d["mes"].astype(str)
        ).to_csv(intermediarios / "extras_mensal.csv", index=False)

    if gsf is not None:
        gsf.reset_index().assign(mes=lambda d: d["mes"].astype(str)).to_csv(
            intermediarios / "gsf_mensal.csv", index=False
        )


def salvar_datasets(dest, ds, ds_full, col_gsf):
    intermediarios = dest / "intermediarios"
    processados = dest / "processados"
    intermediarios.mkdir(parents=True, exist_ok=True)
    processados.mkdir(parents=True, exist_ok=True)

    saida_ds = processados / "dataset_modelagem.csv"

    feats = [c for c in ds.columns if c not in (COLS_ID + COLS_ALVO)]
    treino, inferencia, descartadas = separar_treino_inferencia(ds, feats)
    colunas = montar_colunas(feats, col_gsf)

    with open(processados / "dataset_colunas.json", "w", encoding="utf-8") as f:
        json.dump(colunas, f, ensure_ascii=False, indent=2)

    treino.to_csv(saida_ds, index=False)
    saida_inf = processados / "dataset_inferencia.csv"
    inferencia.to_csv(saida_inf, index=False)
    descartadas.to_csv(intermediarios / "linhas_descartadas.csv", index=False)

    # tabela com GSF: so linhas rotuladas e completas; o arquivo SEMPRE existe
    # (so com cabecalho se nao houver GSF), para o DVC nao acusar saida ausente
    saida_gsf = processados / "dataset_modelagem_gsf.csv"
    if col_gsf:
        ds_gsf, _, _ = separar_treino_inferencia(ds_full, feats + col_gsf)
    else:
        ds_gsf = treino.iloc[0:0]
    ds_gsf.to_csv(saida_gsf, index=False)
    return feats, treino, inferencia, descartadas, ds_gsf, saida_ds, saida_gsf


def salvar_metadados(dest, a, band, treino, descartadas, inferencia):
    arquivos_raw = [p for p in (dest / "raw").rglob("*") if p.is_file()]
    raw_atualizado = (
        datetime.fromtimestamp(max(p.stat().st_mtime for p in arquivos_raw)).date().isoformat()
        if arquivos_raw else None
    )
    meta = {
        "dataset_gerado_em": datetime.now().isoformat(timespec="seconds"),
        "raw_atualizado_em": raw_atualizado,
        "ano_fim": a.ano_fim,
        "n_treino": int(len(treino)),
        "n_descartadas": int(len(descartadas)),
        "mes_a_prever": inferencia["mes"].iloc[0] if len(inferencia) else None,
        "ultimo_mes_com_bandeira": str(band.mes.max()),
    }
    (dest / "metadados_extracao.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return meta