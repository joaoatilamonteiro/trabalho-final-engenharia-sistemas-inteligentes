#!/usr/bin/env python3
"""
Modulo 1 (dados) - Previsao da bandeira tarifaria.

Baixa TODOS os datasets do projeto e monta a tabela de modelagem.

  ANEEL  - acionamento das bandeiras (alvo) + os demais arquivos do conjunto
           (valores adicionais homologados, conta bandeira)
  ONS    - EAR diaria por subsistema, 2015 ate o ano atual
  ONS    - ENA diaria por subsistema (afluencia: agua que chega aos reservatorios)
  ONS    - carga de energia diaria
  CCEE   - PLD media mensal por submercado (preco da energia no curto prazo)
  CCEE   - geracao horaria por submercado -> GSF aproximado (ver nota abaixo)

Uso:
    pip install pandas requests
    python baixar_dados.py                  # baixa tudo e monta as tabelas
    python baixar_dados.py --sem-extras     # so ANEEL + EAR (versao minima)
    python baixar_dados.py --sem-gsf        # tudo, menos o GSF
    python baixar_dados.py --gsf-lag 3      # GSF defasado em 3 meses (padrao: 2)
    python baixar_dados.py --pular-download # remonta a partir de dados/raw

ROBUSTEZ DOS DOWNLOADS
  - Erros sao classificados: bloqueado (403), nao_encontrado (404), limite (429),
    servidor (5xx), rede, conteudo (veio HTML em vez de CSV) e robots.
    So 5xx, 429 e falhas de rede sao repetidos (com espera crescente); 403 e 404 nao.
  - CCEE: tenta 1) link direto, 2) link lido da pagina publica do conjunto (raspagem),
    3) datastore dump. Respeita o robots.txt, espera 1s entre pedidos e, depois do
    primeiro 403 de um servidor, para de insistir nele. O script NAO tenta burlar
    bloqueios (sem disfarce de navegador, proxies ou captcha).
  - Se um download falhar mas existir copia local, usa a copia e avisa.
  - Se a CCEE bloquear, o script imprime os links: baixe pelo navegador, salve em
    dados/raw/pld/ ou dados/raw/gsf/ e rode com --pular-download.
  - Arquivos invalidos (HTML salvo como .csv, colunas inesperadas) sao ignorados com aviso.
  - dados/relatorio_download.json registra o que foi tentado e o resultado.

NOTA sobre o GSF: a CCEE nao publica a serie do GSF pronta. Aqui ele e CALCULADO
como  soma(GERACAO_MRE) / soma(GARANTIA_FISICA_SAZONALIZADA_MRE)  por mes, a partir
da geracao horaria por submercado. E uma aproximacao do fator de ajuste do MRE, e
esses arquivos so existem para poucos anos (nao desde 2015). Por isso o GSF fica
em uma tabela separada. A CCEE contabiliza com atraso: confira a data de
atualizacao dos arquivos e ajuste --gsf-lag.

Saidas:
    ./dados/                       PASTA com todos os arquivos
        raw/aneel/*.csv
        raw/ear/*.csv
        raw/ena/*.csv
        raw/carga/*.csv
        raw/pld/*.csv
        raw/gsf/*.csv
        bandeiras_mensal.csv
        ear_mensal.csv
        extras_mensal.csv          ENA e carga agregadas por mes e subsistema
    ./dataset_modelagem.csv        TABELA PRONTA (pasta acima de dados/), 2015 em diante:
                                   ANEEL + EAR + ENA + carga + PLD
    ./dataset_inferencia.csv       mes a prever (sem alvo, so id + features)
    ./dataset_colunas.json         dicionario das colunas (id, alvo, features, descricoes)
    ./dados/linhas_descartadas.csv linhas com alvo mas features vazias (e o motivo)
    ./dados/metadados_extracao.json  quando e com que parametros as tabelas foram geradas
    ./dataset_modelagem_gsf.csv    mesma tabela + GSF, so nos meses em que o GSF existe
                                   (1 linha por mes ALVO; features defasadas)

Fontes (citar no README): ANEEL Dados Abertos (licenca ODbL);
ONS Dados Abertos (Creative Commons Atribuicao, CC-BY 4.0);
CCEE Dados Abertos (CC-BY 4.0).
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import requests

HEADERS = {
    # identifica o script de forma honesta (nao finge ser um navegador)
    "User-Agent": "Mozilla/5.0 (compatible; TrabalhoUFC-BandeiraTarifaria/1.0; projeto academico CK0444)",
    "Accept": "text/csv,text/html;q=0.9,application/json;q=0.8,*/*;q=0.5",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
}

ANEEL_ACIONAMENTO_URL = (
    "https://dadosabertos.aneel.gov.br/dataset/7f43a020-6dc5-44b8-80b4-d97eaa94436c/"
    "resource/0591b8f6-fe54-437b-b72b-1aa2efd46e42/download/"
    "bandeira-tarifaria-acionamento.csv"
)
ANEEL_CKAN = ("https://dadosabertos.aneel.gov.br/api/3/action/package_show"
              "?id=bandeiras-tarifarias")

ONS_BUCKET = "https://ons-aws-prod-opendata.s3.amazonaws.com"
ONS_EAR_URL = ONS_BUCKET + "/dataset/ear_subsistema_di/EAR_DIARIO_SUBSISTEMA_{ano}.csv"
S3_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

# CCEE Dados Abertos (CKAN)
CCEE = "https://dadosabertos.ccee.org.br"
CCEE_PACOTES = {"pld": "pld_media_mensal", "gsf": "geracao_horaria_submercado"}
# arquivos vistos nas paginas do portal: nome -> (id do recurso, link direto de download)
# (usados quando a API CKAN falha; o link direto e o mesmo botao "download" da pagina)
_PDA = "https://pda-download.ccee.org.br/{}/content"
CCEE_FALLBACK = {
    "pld": {
        "2001_2020": ("a6ac9621-6c2f-48b7-9d72-c4564abfd7c2", _PDA.format("f0XoqvKpQGyTE_eXw1LJvw")),
        "2021": ("cca2e61a-1621-4ff9-984d-78241c486b1e", _PDA.format("n84EY5RxSDuxbn3ijIEzog")),
        "2022": ("12cd1ea2-e998-4098-9dac-fe8c2bcaf01f", _PDA.format("luZm_3f4QZawp493rQcUng")),
        "2023": ("bafe8615-e5f6-4d25-9a18-19b668c97cec", _PDA.format("FFP3SAqERlyCt8YYPRNoKA")),
        "2024": ("65b8a3e4-f5e9-4ea5-9566-1a7b38c70001", _PDA.format("d27b5AyUSGmBvg8kv9roxw")),
        "2025": ("9b9a4ae6-3db4-48f8-8130-ffa229835f7a", _PDA.format("PAZD3cb-QK60HeSTuv5h8Q")),
        "2026": ("e3a256cd-3580-49ae-a843-5a0c3d4eabb9", _PDA.format("NMaqaxA6T-ujInbyFlyN3Q")),
    },
    "gsf": {
        "2023": ("18c785e6-ecb3-465c-af55-77dc9a374f95", _PDA.format("SJXRdLFqSYiTmSX8YzHbLA")),
        "2024": ("9d619679-62fc-4afd-b725-ee63c5d511d8", _PDA.format("iiVaz98aQzGRVft9N8e3DQ")),
        "2025": ("eeafc24a-97de-4e34-805b-bf5fc8146be2", _PDA.format("fyQy6eXzQWS3pByWrHEPOg")),
        "2026": ("4ff8ad16-93fa-4bf2-a7f3-03f23132fb38", _PDA.format("vP-l5W6lRBGA4Eys2Ruj8w")),
    },
}

# datasets extras do ONS, descobertos pelo nome da pasta no bucket
EXTRAS = {
    "ena":   {"regex": r"(^|[_/])ena([_/]|$).*subsistema|ena_subsistema", "excluir": ("mensal",)},
    "carga": {"regex": r"carga.*energia|carga_energia",                   "excluir": ("mensal", "horari", "curva")},
}

COLS_EAR = ["id_subsistema", "ear_data", "ear_verif_subsistema_percentual"]

BANDEIRAS_CONHECIDAS = {
    "Verde",
    "Amarela",
    "Vermelha P1",
    "Vermelha P2",
    "Escassez Hídrica",
}

COLS_ID  = ["mes"]
COLS_ALVO  = ["bandeira", "cobranca"]
class SchemaInvalido(Exception):
    """erro de schema invaldio"""
    pass
COLS_ENA = {
    "ena_bruta_regiao_mwmed": "ena_bruta_mwmed_media",
    "ena_bruta_regiao_percentualmlt": "ena_bruta_pctmlt_media",
    "ena_armazenavel_regiao_mwmed": "ena_armaz_mwmed_media",
    "ena_armazenavel_regiao_percentualmlt": "ena_armaz_pctmlt_media",
}


COLS_CARGA = {
    "val_cargaenergiamwmed": "carga_mwmed_media",
}

COLS_EAR_RENAME = {
    "ear_fim": "ear_pct_fim",
    "ear_media": "ear_pct_media",
    "ear_min": "ear_pct_min",
    "ear_var_mes": "ear_pct_var_mes",
}

# rede: erros classificados, raspagem educada da pagina e relatorio
class FalhaDownload(Exception):
    """tipo: bloqueado (403), nao_encontrado (404), limite (429), servidor (5xx),
    rede (timeout/conexao), conteudo (veio HTML em vez de CSV), robots (robots.txt proibe)."""

    def __init__(self, tipo, url, status=None, detalhe=""):
        self.tipo, self.url, self.status, self.detalhe = tipo, url, status, detalhe
        msg = tipo + (f" (HTTP {status})" if status else "") + (f": {detalhe}" if detalhe else "")
        super().__init__(f"{msg} - {url[:90]}")


_sessao = requests.Session()
_sessao.headers.update(HEADERS)
RELATORIO = []          # um registro por tentativa; resumido no fim da execucao


def registrar(fonte, arquivo, resultado, etapa="", detalhe=""):
    RELATORIO.append({"fonte": fonte, "arquivo": arquivo, "resultado": resultado,
                      "etapa": etapa, "detalhe": str(detalhe)[:300]})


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


# listagem do bucket do ONS
def _s3_list(prefixo, delimiter=None):
    itens, pastas, token = [], [], None
    while True:
        params = {"list-type": "2", "prefix": prefixo}
        if delimiter:
            params["delimiter"] = delimiter
        if token:
            params["continuation-token"] = token
        raiz = ET.fromstring(http_get(ONS_BUCKET, params=params).content)
        itens += [k.text for k in raiz.findall(".//s3:Contents/s3:Key", S3_NS)]
        pastas += [p.text for p in raiz.findall(".//s3:CommonPrefixes/s3:Prefix", S3_NS)]
        if raiz.findtext("s3:IsTruncated", namespaces=S3_NS) == "true":
            token = raiz.findtext("s3:NextContinuationToken", namespaces=S3_NS)
        else:
            return itens, pastas


def descobrir_pasta(regex, excluir=()):
    """Acha a pasta do dataset em s3://.../dataset/ pelo nome (prefere as '_di' = diarias)."""
    _, pastas = _s3_list("dataset/", delimiter="/")
    cand = [p for p in pastas
            if re.search(regex, p.lower()) and not any(x in p.lower() for x in excluir)]
    if not cand:
        return None
    cand.sort(key=lambda p: (not p.rstrip("/").endswith("_di"), len(p)))
    return cand[0]


# downloads por fonte (todos tolerantes a falha: usam copia local se existir)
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


def _ano(nome):
    m = re.search(r"(20\d{2}|19\d{2})", nome)
    return int(m.group(1)) if m else None


def baixar_ear(dest: Path, ano_ini, ano_fim):
    pasta = dest / "raw" / "ear"
    arquivos, falhas, listagem = [], [], None
    for ano in range(ano_ini, ano_fim + 1):
        arq = pasta / f"EAR_DIARIO_SUBSISTEMA_{ano}.csv"
        if arq.exists() and ano < date.today().year:   # ano corrente muda todo dia
            print(f"[ok] EAR {ano} ja existe")
            arquivos.append(arq)
            continue
        print(f"[baixando] EAR {ano} ...")
        ok = baixar_para(ONS_EAR_URL.format(ano=ano), arq, "ons/ear", arq.name, "padrao direto")
        if not ok:
            try:
                if listagem is None:
                    listagem, _ = _s3_list("dataset/ear_subsistema_di/")
                chave = next((k for k in listagem if _ano(k.rsplit('/', 1)[-1]) == ano
                              and k.lower().endswith(".csv")), None)
                if chave:
                    ok = baixar_para(f"{ONS_BUCKET}/{chave}", arq, "ons/ear", arq.name,
                                     "listagem do bucket")
            except FalhaDownload as e:
                registrar("ons/ear", arq.name, "falha", "listagem do bucket", e)
        if ok:
            arquivos.append(arq)
        elif arq.exists():
            print(f"   [aviso] usando copia LOCAL de {arq.name} (pode estar desatualizada)")
            registrar("ons/ear", arq.name, "copia_local")
            arquivos.append(arq)
        else:
            falhas.append(ano)
    if falhas:
        print(f"\nATENCAO: EAR sem arquivo para {falhas}. Baixe em "
              f"https://dados.ons.org.br/dataset/ear-diario-por-subsistema "
              f"e salve em {pasta}")
    return arquivos


def baixar_extra(nome, dest: Path, ano_ini, ano_fim):
    cfg = EXTRAS[nome]
    pasta = dest / "raw" / nome
    local = sorted(pasta.glob("*.csv"))
    try:
        prefixo = descobrir_pasta(cfg["regex"], cfg["excluir"])
        if not prefixo:
            raise FalhaDownload("nao_encontrado", ONS_BUCKET, detalhe="pasta nao achada no bucket")
        chaves, _ = _s3_list(prefixo)
    except FalhaDownload as e:
        registrar(f"ons/{nome}", nome, "falha", "descoberta", e)
        print(f"[aviso] {nome.upper()}: nao consegui listar o bucket do ONS ({e}). "
              f"{'Usando arquivos locais.' if local else 'Sem arquivos locais; baixe pelo portal https://dados.ons.org.br e salve em ' + str(pasta)}")
        return local
    print(f"[{nome.upper()}] pasta encontrada: {prefixo}")
    saida = []
    for chave in sorted(chaves):
        if not chave.lower().endswith(".csv"):
            continue
        base = chave.rsplit("/", 1)[-1]
        ano = _ano(base)
        if ano is not None and not (ano_ini <= ano <= ano_fim):
            continue
        arq = pasta / base
        if arq.exists() and ano is not None and ano < date.today().year:
            print(f"[ok] {base} ja existe")
            saida.append(arq)
            continue
        print(f"[baixando] {base} ...")
        if baixar_para(f"{ONS_BUCKET}/{chave}", arq, f"ons/{nome}", base, "bucket"):
            saida.append(arq)
        elif arq.exists():
            print(f"   [aviso] usando copia LOCAL de {base} (pode estar desatualizada)")
            registrar(f"ons/{nome}", base, "copia_local")
            saida.append(arq)
    if not saida:
        print(f"[aviso] {nome.upper()}: nenhum CSV obtido no intervalo de anos.")
    return saida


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


# validacao dos arquivos brutos e relatorio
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


def resumo_downloads(dest: Path):
    """Imprime e salva o que deu certo, o que usou copia local e o que ficou pendente."""
    final = {}
    for r in RELATORIO:
        k = (r["fonte"], r["arquivo"])
        pri = {"ok": 3, "copia_local": 2, "falha": 1, "invalido": 0}.get(r["resultado"], 1)
        if k not in final or pri > final[k][0]:
            final[k] = (pri, r)
    ok = sum(1 for p, r in final.values() if p == 3)
    local = [k for k, (p, r) in final.items() if p == 2]
    pend = [(k, r) for k, (p, r) in final.items() if p <= 1 and r["etapa"] != "raspar pagina"]
    print(f"\n=== DOWNLOADS: {ok} baixados agora, {len(local)} com copia local, "
          f"{len(pend)} pendentes ===")
    for (fonte, arq), r in pend:
        print(f"  pendente: {fonte} / {arq} ({r['resultado']} em '{r['etapa']}': {r['detalhe'][:100]})")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "relatorio_download.json").write_text(
        json.dumps(RELATORIO, ensure_ascii=False, indent=1), encoding="utf-8")


# leitura e montagem
def ler_csv(caminho):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(caminho, sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"nao consegui ler {caminho}")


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


def _achar_col_data(df):
    nomes = [c for c in df.columns
             if any(t in c.lower() for t in ("data", "din_", "dat_", "dt_", "referencia"))]
    for c in nomes + [c for c in df.columns if c not in nomes]:
        amostra = df[c].dropna().head(50)
        if amostra.empty or pd.api.types.is_numeric_dtype(amostra):
            continue
        if pd.to_datetime(amostra, errors="coerce").notna().mean() > 0.9:
            return c
    raise ValueError(f"nao achei coluna de data em {list(df.columns)}")


def _achar_col_sub(df):
    if "id_subsistema" in df.columns:
        return "id_subsistema"
    for c in df.columns:
        if "subsistema" in c.lower() and ("id" in c.lower() or "cod" in c.lower()):
            return c
    return None


def montar_extra_mensal(nome, arquivos):
    """Agrega um dataset diario generico (ENA, carga) por mes e subsistema: media das colunas numericas."""
    df = pd.concat([ler_csv(a) for a in arquivos], ignore_index=True)
    c_data = _achar_col_data(df)
    c_sub = _achar_col_sub(df)
    print(f"   {nome}: data='{c_data}', subsistema='{c_sub}', colunas={list(df.columns)}")

    df[c_data] = pd.to_datetime(df[c_data], errors="coerce")
    df = df.dropna(subset=[c_data])
    df["_sub"] = df[c_sub].astype(str).str.strip() if c_sub else "SIN"

    if nome.lower()=="ena":
        mapa_colunas = COLS_ENA
    elif nome.lower() == "carga":
        mapa_colunas = COLS_CARGA

    else:
        raise SchemaInvalido(f"dataset desconhecido:{nome}")

    faltam = [c for c in mapa_colunas if c not in df.columns]
    if faltam:
        raise SchemaInvalido(f"{nome}: colunas ausentes {faltam}")
    numericas = list(mapa_colunas.keys())

    for c in numericas:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",",".", regex=False), errors="coerce")


    df["mes"] = df[c_data].dt.to_period("M")
    mensal = (df.groupby(["mes", "_sub"])[numericas].mean())

    # o ultimo mes dos dados e descartado se estiver incompleto
    ultima = df[c_data].max()

    if ultima < (ultima.to_period("M").end_time.normalize()):
        mensal = mensal.drop(index=ultima.to_period("M"), level="mes", errors="ignore")

    wide = mensal.unstack("_sub")
    wide.columns = [
        f"{mapa_colunas[col]}_{sub}"
        for col, sub in wide.columns
    ]
    return wide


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


def _deslocar(wide, meses, lag):
    """Coloca em cada mes-alvo M os valores do mes M-lag."""
    feat = wide.reindex(meses.shift(-lag)).copy()
    feat.index = meses
    feat.columns = [f"{c}_m{lag}" for c in feat.columns]
    return feat


def montar_dataset(bandeiras, ear, extras, gsf=None, gsf_lag=2):
    """Uma linha por mes ALVO M. Features usam SO dados de M-1 (GSF: de M-gsf_lag)."""
    ear_ok = ear[ear["completo"]]
    wide = ear_ok.pivot(index="mes", columns="id_subsistema",
                        values=["ear_fim", "ear_media", "ear_min", "ear_var_mes"])

    wide.columns = [
        f"{COLS_EAR_RENAME[m]}_{s}"
        for m, s in wide.columns
    ]

    if extras:
        wide = pd.concat([wide] + extras, axis=1)

    meses = pd.period_range(bandeiras.mes.min(), bandeiras.mes.max() + 1, freq="M")
    base = pd.DataFrame({"mes": meses}).merge(bandeiras, on="mes", how="left").set_index("mes")

    lag = bandeiras.set_index("mes")[["bandeira", "cobranca"]].reindex(meses.shift(-1))
    lag.index = meses
    lag.columns = ["bandeira_m1", "cobranca_m1"]

    out = base.join(_deslocar(wide, meses, 1)).join(lag)
    if gsf is not None:
        out = out.join(_deslocar(gsf, meses, gsf_lag))
    out = out.reset_index()
    out["mes_do_ano"] = out["mes"].dt.month
    out["mes"] = out["mes"].astype(str)
    return out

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


def separar_treino_inferencia(ds, feats):
    """treino = com alvo e features completas; inferencia = sem alvo (so id + features);
    descartadas = com alvo mas alguma feature vazia."""
    feats = list(feats)
    candidatos = ds[ds["cobranca"].notna()].copy()
    mascara = candidatos[feats].isna().any(axis=1)

    descartadas = candidatos.loc[mascara, COLS_ID + COLS_ALVO].copy()
    descartadas["motivo"] = candidatos.loc[mascara, feats].isna().apply(
        lambda r: ";".join(r.index[r.values][:4]) + ("..." if r.sum() > 4 else ""), axis=1)

    treino = candidatos[~mascara].copy()
    treino["cobranca"] = treino["cobranca"].astype(int)

    inferencia = ds.loc[ds["cobranca"].isna(), COLS_ID + feats].copy()
    if inferencia[feats].isna().any().any():
        print("ATENCAO: a linha de inferencia tem features vazias; confira os dados mais recentes.")

    return (treino.reset_index(drop=True), inferencia.reset_index(drop=True),
            descartadas.reset_index(drop=True))


def _cobertura(nome, wide):
    if wide is None or wide.empty:
        return f"{nome}: sem dados"
    return f"{nome}: {wide.index.min()} a {wide.index.max()} ({len(wide)} meses)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano-ini", type=int, default=2015)
    ap.add_argument("--ano-fim", type=int, default=date.today().year)
    ap.add_argument("--dest", default="dados")
    ap.add_argument("--sem-extras", action="store_true", help="so ANEEL + EAR")
    ap.add_argument("--sem-gsf", action="store_true", help="nao usa o GSF")
    ap.add_argument("--gsf-lag", type=int, default=2, help="defasagem do GSF em meses (padrao 2)")
    ap.add_argument("--pular-download", action="store_true")
    a = ap.parse_args()
    dest = Path(a.dest)
    onsX = [] if a.sem_extras else list(EXTRAS)
    usar_pld = not a.sem_extras
    usar_gsf = not (a.sem_extras or a.sem_gsf)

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

    f_ear = validar_arquivos("ear", f_ear)
    f_extra = {n: validar_arquivos(n, v) for n, v in f_extra.items()}
    f_pld = validar_arquivos("pld", f_pld)
    f_gsf = validar_arquivos("gsf", f_gsf)
    resumo_downloads(dest)

    if not f_aneel.exists() or not f_ear:
        sys.exit("Faltam arquivos obrigatorios (ANEEL e EAR) para montar o dataset.")

    band = montar_bandeiras(f_aneel)
    ear = montar_ear_mensal(f_ear)

    extras, usados = [], []
    for n, arqs in f_extra.items():
        if not arqs:
            continue
        try:
            w = montar_extra_mensal(n, arqs)
        except SchemaInvalido:
            raise
        except Exception as e:                       # um extra com problema nao derruba o resto
            print(f"[aviso] {n.upper()} ignorado: {e}")
            continue
        if w is not None:
            extras.append(w)
            usados.append(n)

    pld = None
    if f_pld:
        try:
            pld = montar_pld_mensal(f_pld)
            extras.append(pld)
            usados.append("pld")
        except Exception as e:
            print(f"[aviso] PLD ignorado: {e}")

    gsf = None
    if f_gsf:
        try:
            gsf = montar_gsf_mensal(f_gsf)
        except SchemaInvalido:
            raise
        except Exception as e:
            print(f"[aviso] GSF ignorado: {e}")

    ds_full = montar_dataset(band, ear, extras, gsf=gsf, gsf_lag=a.gsf_lag)
    col_gsf = [c for c in ds_full.columns if c.startswith("gsf_")]
    ds = ds_full.drop(columns=col_gsf)               # tabela principal: 2015 em diante, sem GSF

    dest.mkdir(parents=True, exist_ok=True)
    band.assign(mes=band.mes.astype(str)).to_csv(dest / "bandeiras_mensal.csv", index=False)
    ear.assign(mes=ear.mes.astype(str)).to_csv(dest / "ear_mensal.csv", index=False)
    if extras:
        pd.concat(extras, axis=1).reset_index().assign(
            mes=lambda d: d["mes"].astype(str)).to_csv(dest / "extras_mensal.csv", index=False)
    if gsf is not None:
        gsf.reset_index().assign(mes=lambda d: d["mes"].astype(str)).to_csv(
            dest / "gsf_mensal.csv", index=False)

    saida_ds = dest.parent / "dataset_modelagem.csv"

    feats = [c for c in ds.columns if c not in (COLS_ID + COLS_ALVO)]
    treino, inferencia, descartadas = separar_treino_inferencia(ds, feats)
    colunas = montar_colunas(feats, col_gsf)

    with open(dest.parent / "dataset_colunas.json", "w", encoding="utf-8") as f:
        json.dump(colunas, f, ensure_ascii=False, indent=2)

    treino.to_csv(saida_ds, index=False)
    saida_inf = dest.parent / "dataset_inferencia.csv"
    inferencia.to_csv(saida_inf, index=False)
    descartadas.to_csv(dest / "linhas_descartadas.csv", index=False)

    # tabela com GSF: so linhas rotuladas e completas; o arquivo SEMPRE existe
    # (so com cabecalho se nao houver GSF), para o DVC nao acusar saida ausente
    saida_gsf = dest.parent / "dataset_modelagem_gsf.csv"
    if col_gsf:
        ds_gsf, _, _ = separar_treino_inferencia(ds_full, feats + col_gsf)
    else:
        ds_gsf = treino.iloc[0:0]
    ds_gsf.to_csv(saida_gsf, index=False)

    arquivos_raw = [p for p in (dest / "raw").rglob("*") if p.is_file()]
    raw_atualizado = (datetime.fromtimestamp(max(p.stat().st_mtime for p in arquivos_raw)).date().isoformat()
                      if arquivos_raw else None)
    meta = {
        "dataset_gerado_em": datetime.now().isoformat(timespec="seconds"),
        "raw_atualizado_em": raw_atualizado,
        "ano_fim": a.ano_fim,
        "n_treino": int(len(treino)),
        "n_descartadas": int(len(descartadas)),
        "mes_a_prever": inferencia["mes"].iloc[0] if len(inferencia) else None,
        "ultimo_mes_com_bandeira": str(band.mes.max()),
    }
    (dest / "metadados_extracao.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n=== RESUMO ===")
    print(f"Bandeiras: {len(band)} meses ({band.mes.min()} a {band.mes.max()})")
    print(f"EAR: {ear['mes'].min()} a {ear['mes'].max()}")
    print(f"Extras usados: {usados or 'nenhum'}")
    if pld is not None:
        print(_cobertura("PLD", pld))
    if gsf is not None:
        print(_cobertura("GSF (calculado)", gsf))
    print(f"Tabela principal: {len(treino)} linhas de treino, {len(descartadas)} descartadas, "
          f"{len(inferencia)} de inferencia, {len(feats)} features")
    pior = treino[feats].isna().mean().sort_values(ascending=False)
    if len(pior) and pior.iloc[0] > 0.05:
        print("Colunas com mais de 5% de vazios (confira):")
        print(pior[pior > 0.05].round(2).to_string())
    if col_gsf and len(ds_gsf):
        alvo_gsf = len(ds_gsf)
        print(f"Tabela com GSF (lag {a.gsf_lag}): {len(ds_gsf)} linhas, {alvo_gsf} com alvo "
              f"({ds_gsf['mes'].min()} a {ds_gsf['mes'].max()})")
        if alvo_gsf < 40:
            print("   ATENCAO: poucos meses com GSF; use so como experimento secundario.")
    print(f"Mes a prever: {meta['mes_a_prever']} (sem alvo, so features)")
    print(f"Pasta com todos os arquivos: {dest.resolve()}")
    print(f"Tabela pronta: {saida_ds.resolve()}")
    print(f"Tabela com GSF: {saida_gsf.resolve()}")


if __name__ == "__main__":
    try:
        main()
    except SchemaInvalido as e:
        sys.exit(str(e))