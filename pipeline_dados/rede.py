"""Camada de rede: sessao HTTP, tentativas, robots.txt e gravacao segura de CSV."""

import time
import urllib.parse
import urllib.robotparser
from pathlib import Path

import requests

from .config import HEADERS
from .erros import FalhaDownload
from .relatorio import registrar

_sessao = requests.Session()
_sessao.headers.update(HEADERS)


def _tipo_http(status):
    if status == 403:
        return "bloqueado"
    if status == 404:
        return "nao_encontrado"
    if status == 429:
        return "limite"
    return "servidor" if status >= 500 else "http"


def http_get(url, tentativas=3, referer=None, pausa=0.0, **kw):
    """GET com tratamento de erro. Repete so o que faz sentido repetir (5xx, 429, rede).
    403 e 404 nao sao repetidos: insistir num bloqueio so piora a situacao."""
    cab = {"Referer": referer} if referer else {}
    ultimo = None
    for i in range(tentativas):
        if pausa:
            time.sleep(pausa)
        espera = 2 * (2 ** i)
        try:
            r = _sessao.get(url, headers=cab, timeout=180, **kw)
        except requests.RequestException as e:
            ultimo = FalhaDownload("rede", url, detalhe=type(e).__name__)
        else:
            if r.status_code < 400:
                return r
            tipo = _tipo_http(r.status_code)
            ultimo = FalhaDownload(tipo, url, r.status_code)
            if tipo in ("bloqueado", "nao_encontrado", "http"):
                raise ultimo
            ra = r.headers.get("Retry-After", "")
            espera = min(int(ra), 60) if ra.isdigit() else espera
        if i < tentativas - 1:
            time.sleep(espera)
    raise ultimo


_robots = {}


def permitido_por_robots(url):
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = _sessao.get(base + "/robots.txt", timeout=20)
            if r.status_code == 200:
                rp.parse(r.text.splitlines())
                _robots[base] = rp
            elif r.status_code >= 500:
                _robots[base] = False
            else:
                _robots[base] = None
        except requests.RequestException:
            _robots[base] = None
    rp = _robots[base]
    if rp is None:
        return True
    return False if rp is False else rp.can_fetch(HEADERS["User-Agent"], url)


_hosts_bloqueados = set()


def _ccee_get(url, referer=None, **kw):
    """GET educado: respeita o robots.txt, espera entre pedidos e, depois do primeiro 403
    de um servidor, para de insistir nele durante esta execucao."""
    host = urllib.parse.urlparse(url).netloc
    if host in _hosts_bloqueados:
        raise FalhaDownload("bloqueado", url, detalhe="servidor ja recusou nesta execucao; nao insisto")
    if not permitido_por_robots(url):
        raise FalhaDownload("robots", url, detalhe="o robots.txt do servidor nao permite")
    try:
        return http_get(url, referer=referer, pausa=1.0, **kw)
    except FalhaDownload as e:
        if e.tipo == "bloqueado":
            _hosts_bloqueados.add(host)
        raise


def salvar_csv(conteudo: bytes, destino: Path):
    """Grava so se parecer CSV (e nao uma pagina HTML de erro)."""
    if not conteudo.strip():
        raise ValueError("resposta vazia")
    if conteudo.lstrip()[:1] == b"<":
        raise ValueError("a resposta parece HTML, nao CSV")
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(destino.suffix + ".tmp")
    tmp.write_bytes(conteudo)
    tmp.replace(destino)


def baixar_para(url, destino, fonte, nome, etapa, referer=None, getter=None):
    """Baixa url -> destino. Devolve True/False, registra no relatorio e NUNCA levanta."""
    getter = getter or http_get
    try:
        salvar_csv(getter(url, referer=referer).content, destino)
    except (FalhaDownload, ValueError, OSError) as e:
        registrar(fonte, nome, "falha", etapa, e)
        print(f"   falhou [{etapa}]: {e}")
        return False
    registrar(fonte, nome, "ok", etapa)
    return True
