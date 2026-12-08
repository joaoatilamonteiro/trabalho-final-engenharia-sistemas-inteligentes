"""Validacao dos arquivos brutos baixados (legiveis, nao vazios, com as colunas esperadas)."""

from pathlib import Path

import pandas as pd

from .config import COLS_EAR
from .relatorio import registrar

_EXIGE = {
    "ear": lambda c: {x.upper() for x in COLS_EAR} <= c,
    "pld": lambda c: (any("MES" in x and "REFER" in x for x in c)
                      and any("SUBMERCADO" in x for x in c) and any("PLD" in x for x in c)),
    "gsf": lambda c: {"GERACAO_MRE", "GARANTIA_FISICA_SAZONALIZADA_MRE"} <= c
                     and any("MES" in x and "REFER" in x for x in c),
}


def validar_arquivos(chave, arquivos):
    """Descarta (com aviso) arquivo ilegivel, vazio ou sem as colunas esperadas
    (por exemplo, uma pagina HTML salva como .csv sem querer)."""
    validos = []
    for a in arquivos:
        try:
            cab = None
            for enc in ("utf-8-sig", "latin-1"):
                try:
                    cab = pd.read_csv(a, sep=None, engine="python", encoding=enc, nrows=5)
                    break
                except UnicodeDecodeError:
                    continue
            if cab is None or cab.empty:
                raise ValueError("arquivo vazio ou ilegivel")
            cols = {str(c).strip().upper() for c in cab.columns}
            if chave in _EXIGE and not _EXIGE[chave](cols):
                raise ValueError(f"colunas inesperadas: {list(cab.columns)[:6]}")
        except Exception as e:
            print(f"[aviso] {chave.upper()}: ignorando {Path(a).name} ({e})")
            registrar(chave, Path(a).name, "invalido", "validacao", e)
            continue
        validos.append(a)
    return validos
