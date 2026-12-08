"""Montagem da serie mensal de bandeiras tarifarias (variavel-alvo)."""

import pandas as pd

from .config import BANDEIRAS_CONHECIDAS
from .erros import SchemaInvalido
from .leitura import ler_csv

def montar_bandeiras(caminho):
    df = ler_csv(caminho)
    faltam = [c for c in ("DatCompetencia", "NomBandeiraAcionada") if c not in df.columns]
    if faltam:
        raise SchemaInvalido(f"ANEEL: colunas ausentes {faltam}. Encontradas: {list(df.columns)}")
    df["mes"] = pd.to_datetime(df["DatCompetencia"]).dt.to_period("M")
    df["bandeira"] = df["NomBandeiraAcionada"].astype(str).str.strip()
    df["cobranca"] = (~df["bandeira"].str.lower().str.contains("verde")).astype(int)

    # um mes com duas bandeiras DIFERENTES e erro; duplicata identica e aceita
    meses_invalidos = df.groupby("mes")["bandeira"].nunique().loc[lambda s: s > 1]
    if not meses_invalidos.empty:
        raise SchemaInvalido(
            f"ANEEL: meses com bandeiras DIFERENTES: {[str(m) for m in meses_invalidos.index]}")

    desconhecidas = sorted(set(df["bandeira"]) - BANDEIRAS_CONHECIDAS)
    if desconhecidas:
        print(f"ATENCAO: bandeiras fora de BANDEIRAS_CONHECIDAS: {desconhecidas}")

    df = df.drop_duplicates("mes").sort_values("mes")
    out = df[["mes", "bandeira", "cobranca"]].reset_index(drop=True)
    esperado = pd.period_range(out.mes.min(), out.mes.max(), freq="M")
    faltando = esperado.difference(pd.PeriodIndex(out.mes))
    if len(faltando):
        print(f"ATENCAO: meses faltando nas bandeiras: {list(faltando)}")
    return out
