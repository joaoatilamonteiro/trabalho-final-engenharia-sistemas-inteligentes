"""Dicionario de colunas (dataset_colunas.json): descricao de cada feature."""

import re

from .config import COLS_ALVO, COLS_ID

_SUBN = {"N": "Norte", "NE": "Nordeste", "S": "Sul", "SE": "Sudeste/Centro-Oeste"}
_GRANDEZAS = [
    ("ear_pct_fim", "EAR no ultimo dia do mes (%)"),
    ("ear_pct_media", "EAR media do mes (%)"),
    ("ear_pct_min", "EAR minima do mes (%)"),
    ("ear_pct_var_mes", "variacao da EAR no mes (pontos percentuais)"),
    ("ena_bruta_mwmed", "ENA bruta media (MWmed)"),
    ("ena_bruta_pctmlt", "ENA bruta media (% da MLT)"),
    ("ena_armaz_mwmed", "ENA armazenavel media (MWmed)"),
    ("ena_armaz_pctmlt", "ENA armazenavel media (% da MLT)"),
    ("carga_mwmed", "carga de energia media (MWmed)"),
    ("pld_rsmwh", "PLD medio (R$/MWh)"),
]


def descrever(col):
    """Texto do dicionario para uma coluna de feature."""
    if col == "mes_do_ano":
        return "Mes do ano do mes-alvo (1 a 12); captura a sazonalidade"
    m = re.fullmatch(r"(.+)_m(\d+)", col)
    base, lag = (m.group(1), int(m.group(2))) if m else (col, 0)
    quando = f"M-{lag}" if lag else "mes-alvo"
    if base in ("bandeira", "cobranca"):
        return f"{base.capitalize()} do mes {quando}"
    if base == "gsf_aprox_sin":
        return f"GSF aproximado do SIN (geracao / garantia fisica do MRE), do mes {quando}"
    for pref, texto in _GRANDEZAS:
        if base.startswith(pref + "_"):
            suf = base[len(pref) + 1:].split("_")[-1]
            if suf == "medio":
                return f"{texto} - media dos submercados, do mes {quando}"
            if suf in _SUBN:
                return f"{texto} - {_SUBN[suf]}, do mes {quando}"
    return f"Feature {col} (mes {quando})"


def montar_colunas(feats, feats_gsf):
    """Dicionario das colunas (vai para dataset_colunas.json)."""
    todas = list(feats) + list(feats_gsf)
    return {
        "id": list(COLS_ID),
        "alvo": list(COLS_ALVO),
        "features": list(feats),
        "features_extras_gsf": list(feats_gsf),
        "proibidas_como_feature": COLS_ID + COLS_ALVO,
        "descricoes": {c: descrever(c) for c in todas},
    }
