"""Leitura tolerante de CSV (separador e encoding detectados)."""

import pandas as pd

def ler_csv(caminho):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(caminho, sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"nao consegui ler {caminho}")
