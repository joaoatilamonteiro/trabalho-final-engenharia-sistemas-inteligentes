"""Downloads do ONS (EAR diaria e datasets extras como ENA e carga) via bucket S3 publico."""

import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from .config import EXTRAS, ONS_BUCKET, ONS_EAR_URL, S3_NS
from .erros import FalhaDownload
from .rede import baixar_para, http_get
from .relatorio import registrar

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
