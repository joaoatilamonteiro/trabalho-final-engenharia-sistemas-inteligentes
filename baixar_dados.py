"""
Modulo 1 captura de todos os dados

Baixa TODOS os datasets do projeto e monta a tabela de modelagem.

  ANEEL  - acionamento das bandeiras (alvo) + os demais arquivos do conjunto
           (valores adicionais homologados, conta bandeira)
  ONS    - EAR diaria por subsistema, 2015 ate o ano atual
  ONS    - ENA diaria por subsistema (afluencia: agua que chega aos reservatorios)
  ONS    - carga de energia diaria

Uso:
    pip install pandas requests
    python baixar_dados.py                  # baixa tudo e monta a tabela
    python baixar_dados.py --sem-extras     # so ANEEL + EAR (versao minima)
    python baixar_dados.py --pular-download # remonta a partir de dados/raw

Saidas:
    ./dados/                       PASTA com todos os arquivos
        raw/aneel/*.csv
        raw/ear/*.csv
        raw/ena/*.csv
        raw/carga/*.csv
        bandeiras_mensal.csv
        ear_mensal.csv
        extras_mensal.csv          ENA e carga agregadas por mes e subsistema
    ./dataset_modelagem.csv        TABELA PRONTA (pasta acima de dados/):
                                   1 linha por mes ALVO; features do mes anterior

Fontes (citar no README): ANEEL Dados Abertos (licenca ODbL);
ONS Dados Abertos (Creative Commons Atribuicao, CC-BY 4.0).
"""
import argparse
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pandas as pd
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (trabalho academico - previsao bandeira tarifaria)"}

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

# datasets extras do ONS, descobertos pelo nome da pasta no bucket
EXTRAS = {
    "ena":   {"regex": r"(^|[_/])ena([_/]|$).*subsistema|ena_subsistema", "excluir": ("mensal",)},
    "carga": {"regex": r"carga.*energia|carga_energia",                   "excluir": ("mensal", "horari", "curva")},
}

COLS_EAR = ["id_subsistema", "ear_data", "ear_verif_subsistema_percentual"]



# rede
def http_get(url, tentativas=3, **kw):
    ultimo = None
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=HEADERS, timeout=180, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            ultimo = e
            time.sleep(2 * (i + 1))
    raise ultimo


def salvar_csv(conteudo: bytes, destino: Path):
    """Grava so se parecer CSV (e nao uma pagina HTML de erro)."""
    if conteudo.lstrip()[:1] == b"<":
        raise ValueError("a resposta parece HTML, nao CSV")
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(destino.suffix + ".tmp")
    tmp.write_bytes(conteudo)
    tmp.replace(destino)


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


#downloads
def baixar_aneel(dest: Path):
    pasta = dest / "raw" / "aneel"
    alvo = pasta / "bandeira-tarifaria-acionamento.csv"
    print("[baixando] ANEEL - acionamento das bandeiras ...")
    try:
        salvar_csv(http_get(ANEEL_ACIONAMENTO_URL).content, alvo)
    except Exception as e:
        print(f"   link direto falhou ({e}); tentando pela API CKAN ...")
        recursos = http_get(ANEEL_CKAN).json()["result"]["resources"]
        cand = [r for r in recursos
                if "acionamento" in (r.get("url", "") + r.get("name", "")).lower()
                and r.get("url", "").lower().endswith(".csv")]
        if not cand:
            sys.exit("Nao achei o CSV de acionamento da ANEEL. "
                     f"Baixe manualmente e salve em {alvo}")
        salvar_csv(http_get(cand[0]["url"]).content, alvo)

    # demais arquivos do conjunto (nao precisa de vdd)
    try:
        recursos = http_get(ANEEL_CKAN).json()["result"]["resources"]
        for r in recursos:
            url = r.get("url", "")
            nome = url.rsplit("/", 1)[-1]
            if url.lower().endswith(".csv") and nome != alvo.name:
                print(f"[baixando] ANEEL - {nome} ...")
                salvar_csv(http_get(url).content, pasta / nome)
    except Exception as e:
        print(f"   (aviso) nao baixei os demais arquivos da ANEEL: {e}")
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
        try:
            salvar_csv(http_get(ONS_EAR_URL.format(ano=ano)).content, arq)
        except Exception as e:
            print(f"   padrao direto falhou ({e}); procurando no bucket ...")
            try:
                if listagem is None:
                    listagem, _ = _s3_list("dataset/ear_subsistema_di/")
                chave = next((k for k in listagem if _ano(k.rsplit('/', 1)[-1]) == ano
                              and k.lower().endswith(".csv")), None)
                if not chave:
                    raise FileNotFoundError("sem arquivo desse ano no bucket")
                salvar_csv(http_get(f"{ONS_BUCKET}/{chave}").content, arq)
            except Exception as e2:
                print(f"   FALHOU EAR {ano}: {e2}")
                falhas.append(ano)
                continue
        arquivos.append(arq)
    if falhas:
        print(f"\nATENCAO: EAR sem arquivo para {falhas}. Baixe em "
              f"https://dados.ons.org.br/dataset/ear-diario-por-subsistema "
              f"e salve em {pasta}")
    return arquivos


def baixar_extra(nome, dest: Path, ano_ini, ano_fim):
    cfg = EXTRAS[nome]
    prefixo = descobrir_pasta(cfg["regex"], cfg["excluir"])
    if not prefixo:
        print(f"[aviso] {nome.upper()}: nao achei a pasta no bucket do ONS. "
              f"Procure no portal https://dados.ons.org.br e salve os CSVs em "
              f"{dest / 'raw' / nome}")
        return []
    print(f"[{nome.upper()}] pasta encontrada: {prefixo}")
    chaves, _ = _s3_list(prefixo)
    pasta = dest / "raw" / nome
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
        else:
            print(f"[baixando] {base} ...")
            salvar_csv(http_get(f"{ONS_BUCKET}/{chave}").content, arq)
        saida.append(arq)
    if not saida:
        print(f"[aviso] {nome.upper()}: nenhum CSV no intervalo de anos.")
    return saida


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
    df["mes"] = pd.to_datetime(df["DatCompetencia"]).dt.to_period("M")
    df["bandeira"] = df["NomBandeiraAcionada"].astype(str).str.strip()
    df["cobranca"] = (~df["bandeira"].str.lower().str.contains("verde")).astype(int)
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
            sys.exit(f"{a.name}: colunas ausentes {faltam}. Encontradas: {list(d.columns)}")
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

    numericas = []
    for c in df.columns:
        if c in (c_data, c_sub, "_sub") or c.lower().startswith(("nom_", "id_", "cod_")):
            continue
        s = df[c]
        if s.dtype == object:
            s = pd.to_numeric(s.astype(str).str.replace(",", ".", regex=False), errors="coerce")
        if pd.api.types.is_numeric_dtype(s) and s.notna().mean() > 0.8:
            df[c] = s
            numericas.append(c)
    if not numericas:
        print(f"   [aviso] {nome}: nenhuma coluna numerica detectada; ignorando.")
        return None

    df["mes"] = df[c_data].dt.to_period("M")
    mensal = df.groupby(["mes", "_sub"])[numericas].mean()

    # o ultimo mes dos dados e descartado se estiver incompleto
    ultima = df[c_data].max()
    if ultima < (ultima.to_period("M").end_time.normalize()):
        mensal = mensal.drop(index=ultima.to_period("M"), level="mes", errors="ignore")

    wide = mensal.unstack("_sub")
    wide.columns = [f"{nome}_{re.sub(r'^(val_|ena_)', '', c.lower())}_{s}" for c, s in wide.columns]
    return wide


def montar_dataset(bandeiras, ear, extras):
    """Uma linha por mes ALVO M. Features usam SO o que se sabe no fim de M-1."""
    ear_ok = ear[ear["completo"]]
    wide = ear_ok.pivot(index="mes", columns="id_subsistema",
                        values=["ear_fim", "ear_media", "ear_min", "ear_var_mes"])
    wide.columns = [f"{m}_{s}" for m, s in wide.columns]
    if extras:
        wide = pd.concat([wide] + extras, axis=1)

    meses = pd.period_range(bandeiras.mes.min(), bandeiras.mes.max() + 1, freq="M")
    base = pd.DataFrame({"mes": meses}).merge(bandeiras, on="mes", how="left")

    feat = wide.reindex(meses.shift(-1)).copy()      # busca o mes M-1 ...
    feat.index = meses                                # ... e rotula como M
    feat.columns = [c + "_m1" for c in feat.columns]

    lag = bandeiras.set_index("mes")[["bandeira", "cobranca"]].reindex(meses.shift(-1))
    lag.index = meses
    lag.columns = ["bandeira_m1", "cobranca_m1"]

    out = base.set_index("mes").join(feat).join(lag).reset_index()
    out["mes_do_ano"] = out["mes"].dt.month
    out["mes"] = out["mes"].astype(str)
    return out


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano-ini", type=int, default=2015)
    ap.add_argument("--ano-fim", type=int, default=date.today().year)
    ap.add_argument("--dest", default="dados")
    ap.add_argument("--sem-extras", action="store_true", help="so ANEEL + EAR")
    ap.add_argument("--pular-download", action="store_true")
    a = ap.parse_args()
    dest = Path(a.dest)
    nomes_extras = [] if a.sem_extras else list(EXTRAS)

    if a.pular_download:
        f_aneel = dest / "raw/aneel/bandeira-tarifaria-acionamento.csv"
        f_ear = sorted((dest / "raw/ear").glob("*.csv"))
        f_extra = {n: sorted((dest / "raw" / n).glob("*.csv")) for n in nomes_extras}
    else:
        f_aneel = baixar_aneel(dest)
        f_ear = baixar_ear(dest, a.ano_ini, a.ano_fim)
        f_extra = {n: baixar_extra(n, dest, a.ano_ini, a.ano_fim) for n in nomes_extras}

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
        except Exception as e:
            print(f"[aviso] {n.upper()} ignorado: {e}")
            continue
        if w is not None:
            extras.append(w)
            usados.append(n)

    ds = montar_dataset(band, ear, extras)

    dest.mkdir(parents=True, exist_ok=True)
    band.assign(mes=band.mes.astype(str)).to_csv(dest / "bandeiras_mensal.csv", index=False)
    ear.assign(mes=ear.mes.astype(str)).to_csv(dest / "ear_mensal.csv", index=False)
    if extras:
        pd.concat(extras, axis=1).reset_index().assign(
            mes=lambda d: d["mes"].astype(str)).to_csv(dest / "extras_mensal.csv", index=False)
    saida_ds = dest.parent / "dataset_modelagem.csv"
    ds.to_csv(saida_ds, index=False)

    treino = ds.dropna(subset=["cobranca"])
    feats = [c for c in ds.columns if c.endswith("_m1")]
    print("\n=== RESUMO ===")
    print(f"Bandeiras: {len(band)} meses ({band.mes.min()} a {band.mes.max()})")
    print(f"EAR: {ear['mes'].min()} a {ear['mes'].max()}")
    print(f"Extras usados: {usados or 'nenhum'}")
    print(f"Dataset: {len(ds)} linhas, {len(feats)} colunas de features (_m1), "
          f"{len(treino)} linhas com alvo")
    pior = treino[feats].isna().mean().sort_values(ascending=False)
    if pior.iloc[0] > 0.05:
        print("Colunas com mais de 5% de vazios (confira):")
        print(pior[pior > 0.05].round(2).to_string())
    print(f"Mes a prever: {ds.iloc[-1]['mes']} (sem alvo, so features)")
    print(f"Pasta com todos os arquivos: {dest.resolve()}")
    print(f"Tabela pronta: {saida_ds.resolve()}")


if __name__ == "__main__":
    main()