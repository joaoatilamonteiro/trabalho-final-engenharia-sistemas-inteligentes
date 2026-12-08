"""Etapa de coleta: baixa os arquivos brutos (ou reaproveita dados/raw com --pular-download)."""

from pathlib import Path

from .download_aneel import baixar_aneel
from .download_ccee import baixar_ccee
from .download_ons import baixar_ear, baixar_extra


def coletar_arquivos(a, dest, onsX, usar_pld, usar_gsf):
    if a.pular_download:
        f_aneel = dest / "raw/aneel/bandeira-tarifaria-acionamento.csv"
        f_ear = sorted((dest / "raw/ear").glob("*.csv"))
        f_extra = {n: sorted((dest / "raw" / n).glob("*.csv")) for n in onsX}
        f_pld = sorted((dest / "raw/pld").glob("*.csv")) if usar_pld else []
        f_gsf = sorted((dest / "raw/gsf").glob("*.csv")) if usar_gsf else []
    else:
        f_aneel = baixar_aneel(dest)
        f_ear = baixar_ear(dest, a.ano_ini, a.ano_fim)
        f_extra = {n: baixar_extra(n, dest, a.ano_ini, a.ano_fim) for n in onsX}
        f_pld = baixar_ccee("pld", dest, a.ano_ini) if usar_pld else []
        f_gsf = baixar_ccee("gsf", dest, 2000) if usar_gsf else []
    return f_aneel, f_ear, f_extra, f_pld, f_gsf
