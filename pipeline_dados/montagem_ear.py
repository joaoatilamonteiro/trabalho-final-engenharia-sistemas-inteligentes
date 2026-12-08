"""Agregacao mensal da EAR (energia armazenada) por subsistema."""

import pandas as pd

from .config import COLS_EAR
from .erros import SchemaInvalido
from .leitura import ler_csv

def montar_ear_mensal(arquivos):
    partes = []
    for a in arquivos:
        d = ler_csv(a)
        faltam = [c for c in COLS_EAR if c not in d.columns]
        if faltam:
            raise SchemaInvalido(f"{a.name}: colunas ausentes {faltam}. Foram encontradas só essas {list(d.columns)}")
        partes.append(d[COLS_EAR])
    df = pd.concat(partes, ignore_index=True)
    df["id_subsistema"] = df["id_subsistema"].astype(str).str.strip()  # 'N ' e 'S ' vem com espaco
    df["ear_data"] = pd.to_datetime(df["ear_data"])
    df = df.drop_duplicates(["id_subsistema", "ear_data"]).sort_values("ear_data")
    df["mes"] = df["ear_data"].dt.to_period("M")

    g = df.groupby(["mes", "id_subsistema"])["ear_verif_subsistema_percentual"]
    mensal = pd.concat({"ear_fim": g.last(), "ear_media": g.mean(),
                        "ear_min": g.min()}, axis=1)
    mensal["dias"] = df.groupby(["mes", "id_subsistema"]).size()
    mensal = mensal.reset_index().sort_values(["id_subsistema", "mes"])
    mensal["ear_var_mes"] = mensal.groupby("id_subsistema")["ear_fim"].diff()
    mensal["completo"] = mensal["dias"] >= mensal["mes"].dt.days_in_month
    return mensal
