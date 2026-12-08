"""Agregacao mensal dos dados da CCEE: PLD por submercado e GSF aproximado."""

import pandas as pd

from .leitura import ler_csv

_SUB = {"SE": "SE", "SECO": "SE", "SE/CO": "SE", "SUDESTE": "SE", "SUDESTE/CENTRO-OESTE": "SE",
        "NE": "NE", "NORDESTE": "NE", "N": "N", "NORTE": "N", "S": "S", "SUL": "S"}


def _norm_sub(x):
    x = str(x).strip().upper()
    if x in _SUB:
        return _SUB[x]
    for pref, cod in (("SUDESTE", "SE"), ("NORDESTE", "NE"), ("NORTE", "N"), ("SUL", "S")):
        if x.startswith(pref):
            return cod
    return x


def _ler_ccee(arquivos):
    df = pd.concat([ler_csv(a) for a in arquivos], ignore_index=True)
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df


def _mes_aaaamm(serie):
    s = serie.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    return pd.to_datetime(s, format="%Y%m", errors="coerce").dt.to_period("M")


def montar_pld_mensal(arquivos):
    """PLD media mensal por submercado (R$/MWh) -> colunas pld_SE, pld_NE, pld_N, pld_S, pld_medio."""
    df = _ler_ccee(arquivos)
    c_mes = next(c for c in df.columns if "MES" in c and "REFER" in c)
    c_sub = next(c for c in df.columns if "SUBMERCADO" in c)
    c_val = next(c for c in df.columns if "PLD" in c)
    print(f"   pld: mes='{c_mes}', submercado='{c_sub}', valor='{c_val}'")
    df["mes"] = _mes_aaaamm(df[c_mes])
    df["_sub"] = df[c_sub].map(_norm_sub)
    v = df[c_val]
    if v.dtype == object:
        v = pd.to_numeric(v.astype(str).str.replace(",", ".", regex=False), errors="coerce")
    df["_v"] = v
    df = df.dropna(subset=["mes", "_v"]).drop_duplicates(["mes", "_sub"], keep="last")
    wide = df.pivot(index="mes", columns="_sub", values="_v")
    wide.columns = [f"pld_rsmwh_{c}" for c in wide.columns]
    wide["pld_rsmwh_medio"] = wide.mean(axis=1)
    return wide.sort_index()


def montar_gsf_mensal(arquivos):
    """GSF aproximado do SIN = soma(GERACAO_MRE) / soma(GARANTIA_FISICA_SAZONALIZADA_MRE) por mes."""
    df = _ler_ccee(arquivos).drop_duplicates()
    c_mes = next(c for c in df.columns if "MES" in c and "REFER" in c)
    c_ger, c_gf = "GERACAO_MRE", "GARANTIA_FISICA_SAZONALIZADA_MRE"
    faltam = [c for c in (c_ger, c_gf) if c not in df.columns]
    if faltam:
        raise ValueError(f"colunas ausentes {faltam}; encontradas {list(df.columns)}")
    df["mes"] = _mes_aaaamm(df[c_mes])
    for c in (c_ger, c_gf):
        if df[c].dtype == object:
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    g = df.dropna(subset=["mes"]).groupby("mes")[[c_ger, c_gf]].sum(min_count=1)
    g = g[g[c_gf] > 0]
    return pd.DataFrame({"gsf_aprox_sin": g[c_ger] / g[c_gf]}).sort_index()
