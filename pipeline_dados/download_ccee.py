"""Downloads da CCEE (PLD e geracao horaria para o GSF), com raspagem educada da pagina."""

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from .config import CCEE, CCEE_FALLBACK, CCEE_PACOTES
from .erros import FalhaDownload
from .rede import _ccee_get, baixar_para
from .relatorio import registrar

class _ParserRecursos(HTMLParser):
    """Le a pagina de um conjunto CKAN e associa o nome de cada recurso ao seu link de download.
    Estrutura esperada: <a href='.../resource/<id>' title='<nome>'> seguido de
    <a href='https://pda-download.ccee.org.br/<token>/content'>."""

    def __init__(self):
        super().__init__()
        self.nome, self.links = None, {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        href, title = a.get("href") or "", a.get("title") or ""
        if "/resource/" in href and title:
            self.nome = title.strip()
        elif "pda-download" in href and self.nome:
            self.links.setdefault(self.nome, href)


def raspar_links_ccee(pacote):
    url = f"{CCEE}/dataset/{pacote}"
    try:
        html = _ccee_get(url, referer=CCEE + "/dataset/").text
    except FalhaDownload as e:
        registrar("ccee", pacote, "falha", "raspar pagina", e)
        print(f"   nao consegui abrir a pagina do conjunto: {e}")
        return {}
    p = _ParserRecursos()
    p.feed(html)
    registrar("ccee", pacote, "ok", "raspar pagina", f"{len(p.links)} links")
    return p.links


def baixar_ccee(chave, dest: Path, ano_ini):
    """PLD e geracao horaria (GSF) na CCEE.
    Ordem das tentativas, da que faz menos requisicoes para a que faz mais:
      1) link direto conhecido; 2) link raspado da pagina publica do conjunto;
      3) 'datastore dump' do CKAN. Se tudo falhar, mostra o link para baixar pelo navegador.
    Arquivos que voce salvar a mao na pasta raw/<chave>/ tambem sao usados."""
    pasta = dest / "raw" / chave
    pacote = CCEE_PACOTES[chave]
    pagina = f"{CCEE}/dataset/{pacote}"
    fonte = f"ccee/{chave}"
    conhecidos = {f"{pacote}_{k}": (rid, durl) for k, (rid, durl) in CCEE_FALLBACK[chave].items()}
    descoberto, pendentes = None, []

    def anos_de(nome):
        return [int(a) for a in re.findall(r"(?:19|20)\d{2}", nome)]

    for nome, (rid, durl) in conhecidos.items():
        anos = anos_de(nome)
        if anos and max(anos) < ano_ini:
            continue
        arq = pasta / f"{nome}.csv"
        if arq.exists() and anos and max(anos) < date.today().year:
            print(f"[ok] {nome} ja existe")
            continue
        print(f"[baixando] CCEE {nome} ...")
        ok = baixar_para(durl, arq, fonte, nome, "link direto", referer=pagina, getter=_ccee_get)
        if not ok:
            if descoberto is None:
                descoberto = raspar_links_ccee(pacote)
            novo = descoberto.get(nome)
            if novo and novo != durl:
                ok = baixar_para(novo, arq, fonte, nome, "link raspado da pagina",
                                 referer=pagina, getter=_ccee_get)
        if not ok:
            ok = baixar_para(f"{CCEE}/datastore/dump/{rid}?bom=True", arq, fonte, nome,
                             "datastore dump", referer=pagina, getter=_ccee_get)
        if not ok:
            if arq.exists():
                print(f"   [aviso] usando copia LOCAL de {arq.name} (pode estar desatualizada)")
                registrar(fonte, nome, "copia_local")
            else:
                pendentes.append((nome, durl, arq))

    # recursos novos que a pagina lista e nao estao na nossa tabela (ex.: ano seguinte)
    for nome, url in (descoberto or {}).items():
        anos = anos_de(nome)
        if nome in conhecidos or not nome.startswith(pacote) or (anos and max(anos) < ano_ini):
            continue
        print(f"[baixando] CCEE {nome} (novo na pagina) ...")
        baixar_para(url, pasta / f"{nome}.csv", fonte, nome, "link raspado da pagina",
                    referer=pagina, getter=_ccee_get)

    if pendentes:
        print(f"\n[ACAO MANUAL] {chave.upper()}: a CCEE nao liberou o download automatico de "
              f"{len(pendentes)} arquivo(s). O script nao tenta contornar bloqueios.")
        print("Abra cada link no navegador e salve o arquivo na pasta indicada:")
        for nome, url, arq in pendentes:
            print(f"  - {nome}: {url}\n      salvar em: {arq}")
        print("Depois rode:  python baixar_dados.py --pular-download\n")
    return sorted(pasta.glob("*.csv"))       # inclui os que voce salvou a mao
