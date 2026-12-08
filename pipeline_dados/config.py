"""Constantes do pipeline: URLs das fontes, nomes de colunas e dicionarios de renomeacao."""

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
