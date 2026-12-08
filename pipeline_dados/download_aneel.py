"""Download do acionamento das bandeiras tarifarias (ANEEL)."""

import sys
from pathlib import Path

from .config import ANEEL_ACIONAMENTO_URL, ANEEL_CKAN
from .erros import FalhaDownload
from .rede import baixar_para, http_get
from .relatorio import registrar

_ckan_cache = {}


def _recursos_aneel():
    if "r" not in _ckan_cache:
        try:
            _ckan_cache["r"] = http_get(ANEEL_CKAN).json()["result"]["resources"]
        except (FalhaDownload, ValueError, KeyError) as e:
            print(f"   (API CKAN da ANEEL indisponivel: {e})")
            _ckan_cache["r"] = []
    return _ckan_cache["r"]


def baixar_aneel(dest: Path):
    pasta = dest / "raw" / "aneel"
    alvo = pasta / "bandeira-tarifaria-acionamento.csv"
    print("[baixando] ANEEL - acionamento das bandeiras ...")
    ok = baixar_para(ANEEL_ACIONAMENTO_URL, alvo, "aneel", alvo.name, "link direto")
    if not ok:
        cand = [r for r in _recursos_aneel()
                if "acionamento" in (r.get("url", "") + r.get("name", "")).lower()
                and r.get("url", "").lower().endswith(".csv")]
        if cand:
            ok = baixar_para(cand[0]["url"], alvo, "aneel", alvo.name, "API CKAN")
    if not ok:
        if alvo.exists():
            print(f"   [aviso] usando copia LOCAL de {alvo.name} (pode estar desatualizada)")
            registrar("aneel", alvo.name, "copia_local")
        else:
            sys.exit("Nao consegui o CSV de acionamento da ANEEL. Baixe pelo navegador em "
                     f"{ANEEL_ACIONAMENTO_URL} e salve em {alvo}")
    for r in _recursos_aneel():                       # demais arquivos do conjunto (opcionais)
        url = r.get("url", "")
        nome = url.rsplit("/", 1)[-1]
        if url.lower().endswith(".csv") and nome != alvo.name:
            print(f"[baixando] ANEEL - {nome} ...")
            baixar_para(url, pasta / nome, "aneel", nome, "extra")
    return alvo
