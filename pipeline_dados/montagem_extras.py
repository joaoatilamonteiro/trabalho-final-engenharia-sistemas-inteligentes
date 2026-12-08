"""Agregacao mensal dos datasets extras do ONS (ENA e carga)."""

import pandas as pd

from .config import COLS_CARGA, COLS_ENA
from .erros import SchemaInvalido
from .leitura import ler_csv

def _achar_col_data(df):
    nomes = [c for c in df.columns
             if any(t in c.lower() for t in ("data", "din_", "dat_", "dt_", "referencia"))]
    for c in nomes + [c for c in df.columns if c not in nomes]:
        amostra = df[c].dropna().head(50)
        if amostra.empty or pd.api.types.is_numeric_dtype(amostra):
            continue
        if pd.to_datetime(amostra, errors="coerce").notna().mean() > 0.9:
            return c
    raise ValueError(f"nao achei coluna de data em {list(df.columns)}")


def _achar_col_sub(df):
    if "id_subsistema" in df.columns:
        return "id_subsistema"
    for c in df.columns:
        if "subsistema" in c.lower() and ("id" in c.lower() or "cod" in c.lower()):
            return c
    return None


def montar_extra_mensal(nome, arquivos):
    """Agrega um dataset diario generico (ENA, carga) por mes e subsistema: media das colunas numericas."""
    df = pd.concat([ler_csv(a) for a in arquivos], ignore_index=True)
    c_data = _achar_col_data(df)
    c_sub = _achar_col_sub(df)
    print(f"   {nome}: data='{c_data}', subsistema='{c_sub}', colunas={list(df.columns)}")

    df[c_data] = pd.to_datetime(df[c_data], errors="coerce")
    df = df.dropna(subset=[c_data])
    df["_sub"] = df[c_sub].astype(str).str.strip() if c_sub else "SIN"

    if nome.lower()=="ena":
        mapa_colunas = COLS_ENA
    elif nome.lower() == "carga":
        mapa_colunas = COLS_CARGA

    else:
        raise SchemaInvalido(f"dataset desconhecido:{nome}")

    faltam = [c for c in mapa_colunas if c not in df.columns]
    if faltam:
        raise SchemaInvalido(f"{nome}: colunas ausentes {faltam}")
    numericas = list(mapa_colunas.keys())

    for c in numericas:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",",".", regex=False), errors="coerce")


    df["mes"] = df[c_data].dt.to_period("M")
    mensal = (df.groupby(["mes", "_sub"])[numericas].mean())

    # o ultimo mes dos dados e descartado se estiver incompleto
    ultima = df[c_data].max()

    if ultima < (ultima.to_period("M").end_time.normalize()):
        mensal = mensal.drop(index=ultima.to_period("M"), level="mes", errors="ignore")

    wide = mensal.unstack("_sub")
    wide.columns = [
        f"{mapa_colunas[col]}_{sub}"
        for col, sub in wide.columns
    ]
    return wide
