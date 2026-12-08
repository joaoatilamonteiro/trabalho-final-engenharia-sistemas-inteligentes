"""
Modulo 1 (dados) - Previsao da Bandeira Tarifaria (CK0444).

Baixa os dados abertos (ANEEL, ONS e CCEE), aplica o recorte metodologico e
monta as tabelas prontas para modelagem, inferencia e analise exploratoria.

Fontes:
  - ANEEL: Acionamento das bandeiras tarifarias (variavel-alvo) [ODbL]
  - ONS:   EAR, ENA e carga de energia diarias por subsistema [CC-BY 4.0]
  - CCEE:  PLD medio mensal e geracao horaria MRE (calculo do GSF) [CC-BY 4.0]

Racional do Recorte dos Dados:
  1. Janela temporal (2015 em diante): descarta historico anterior a 2015 (ex.: PLD
     desde 2001), alinhando a base ao inicio oficial do sistema de bandeiras da ANEEL.
  2. Prevencao de vazamento temporal (defasagem): cada linha representa um mes-alvo M
     com features estritamente de M-1 (e M-gsf_lag para o GSF, devido ao atraso de
     contabilizacao da CCEE).
  3. Descarte de meses incompletos: meses correntes ainda sem todos os dias fechados
     no ONS sao removidos antes da agregacao para nao distorcer medias e valores finais.
  4. Completude sem imputacao artificial: meses iniciais sem historico anterior para
     calcular defasagens ou variacao mensal da EAR sao removidos do treino e registrados
     em dados/intermediarios/linhas_descartadas.csv.
  5. Isolamento do GSF: como os dados horarios da CCEE cobrem apenas anos recentes, o GSF
     fica em dados/processados/dataset_modelagem_gsf.csv para nao truncar a serie principal (2015+) em
     dados/processados/dataset_modelagem.csv.

Uso:
    python baixar_dados.py                  # executa o pipeline completo
    python baixar_dados.py --sem-extras     # apenas ANEEL + EAR
    python baixar_dados.py --sem-gsf        # tudo, exceto GSF
    python baixar_dados.py --gsf-lag 3      # ajusta defasagem do GSF (padrao: 2)
    python baixar_dados.py --pular-download # remonta tabelas a partir de dados/raw

Saidas:
    ./dados/processados/dataset_modelagem.csv      Tabela principal de treino (2015+, sem GSF)
    ./dados/processados/dataset_modelagem_gsf.csv  Tabela secundaria com GSF (janela recente)
    ./dados/processados/dataset_inferencia.csv     Mes seguinte a prever (apenas id + features)
    ./dados/processados/dataset_colunas.json       Dicionario de colunas, tipos e descricoes
    ./dados/raw/<fonte>/*.csv                      Arquivos brutos baixados
    ./dados/intermediarios/*_mensal.csv            Series intermediarias agregadas por mes
    ./dados/intermediarios/linhas_descartadas.csv  Registros excluidos por falta de features e motivo
    ./dados/metadados_extracao.json                Parametros e carimbo temporal da execucao
    ./dados/relatorio_download.json                Log de status das requisicoes e copias locais
"""

import sys
from pathlib import Path

from pipeline_dados.cli import ler_argumentos
from pipeline_dados.coleta import coletar_arquivos
from pipeline_dados.config import EXTRAS
from pipeline_dados.dataset import montar_dataset
from pipeline_dados.erros import SchemaInvalido
from pipeline_dados.fontes import montar_fontes_mensais
from pipeline_dados.montagem_bandeiras import montar_bandeiras
from pipeline_dados.montagem_ear import montar_ear_mensal
from pipeline_dados.relatorio import resumo_downloads
from pipeline_dados.resumo import imprimir_resumo
from pipeline_dados.saidas import salvar_datasets, salvar_metadados, salvar_series_intermediarias
from pipeline_dados.validacao import validar_arquivos

# Reexporta os nomes publicos que antes viviam neste arquivo, para que
# `import baixar_dados as bd` (ex.: tests/) continue funcionando.
from pipeline_dados.colunas import descrever, montar_colunas  # noqa: F401
from pipeline_dados.config import (  # noqa: F401
    ANEEL_ACIONAMENTO_URL, ANEEL_CKAN, BANDEIRAS_CONHECIDAS, CCEE, CCEE_FALLBACK,
    CCEE_PACOTES, COLS_ALVO, COLS_CARGA, COLS_EAR, COLS_EAR_RENAME, COLS_ENA, COLS_ID,
    HEADERS, ONS_BUCKET, ONS_EAR_URL, S3_NS,
)
from pipeline_dados.dataset import separar_treino_inferencia  # noqa: F401
from pipeline_dados.download_aneel import baixar_aneel  # noqa: F401
from pipeline_dados.download_ccee import baixar_ccee, raspar_links_ccee  # noqa: F401
from pipeline_dados.download_ons import baixar_ear, baixar_extra, descobrir_pasta  # noqa: F401
from pipeline_dados.erros import FalhaDownload  # noqa: F401
from pipeline_dados.leitura import ler_csv  # noqa: F401
from pipeline_dados.montagem_ccee import montar_gsf_mensal, montar_pld_mensal  # noqa: F401
from pipeline_dados.montagem_extras import montar_extra_mensal  # noqa: F401
from pipeline_dados.rede import baixar_para, http_get, permitido_por_robots, salvar_csv  # noqa: F401
from pipeline_dados.relatorio import RELATORIO, registrar  # noqa: F401


def main():
    a = ler_argumentos()
    dest = Path(a.dest)
    onsX = [] if a.sem_extras else list(EXTRAS)
    usar_pld = not a.sem_extras
    usar_gsf = not (a.sem_extras or a.sem_gsf)

    f_aneel, f_ear, f_extra, f_pld, f_gsf = coletar_arquivos(a, dest, onsX, usar_pld, usar_gsf)

    f_ear = validar_arquivos("ear", f_ear)
    f_extra = {n: validar_arquivos(n, v) for n, v in f_extra.items()}
    f_pld = validar_arquivos("pld", f_pld)
    f_gsf = validar_arquivos("gsf", f_gsf)
    resumo_downloads(dest)

    if not f_aneel.exists() or not f_ear:
        sys.exit("Faltam arquivos obrigatorios (ANEEL e EAR) para montar o dataset.")

    band = montar_bandeiras(f_aneel)
    ear = montar_ear_mensal(f_ear)

    extras, usados, pld, gsf = montar_fontes_mensais(f_extra, f_pld, f_gsf)

    ds_full = montar_dataset(band, ear, extras, gsf=gsf, gsf_lag=a.gsf_lag)
    col_gsf = [c for c in ds_full.columns if c.startswith("gsf_")]
    ds = ds_full.drop(columns=col_gsf)               # tabela principal: 2015 em diante, sem GSF

    salvar_series_intermediarias(dest, band, ear, extras, gsf)

    feats, treino, inferencia, descartadas, ds_gsf, saida_ds, saida_gsf = salvar_datasets(
        dest, ds, ds_full, col_gsf)
    meta = salvar_metadados(dest, a, band, treino, descartadas, inferencia)

    imprimir_resumo(a, dest, band, ear, usados, pld, gsf, treino, descartadas, inferencia,
                    feats, col_gsf, ds_gsf, meta, saida_ds, saida_gsf)


if __name__ == "__main__":
    try:
        main()
    except SchemaInvalido as e:
        sys.exit(str(e))
