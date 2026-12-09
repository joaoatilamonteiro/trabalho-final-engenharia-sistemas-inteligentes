"""Carga do binario gerado pelo Modulo 2 e inferencia."""
import json
import logging
from pathlib import Path

import joblib
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
CAMINHO_MODELO = RAIZ / "modelos" / "modelo_campeao.joblib"
CAMINHO_METRICAS = RAIZ / "relatorios" / "modelos" / "metricas_campeao.json"
CAMINHO_INFERENCIA = RAIZ / "dados" / "processados" / "dataset_inferencia.csv"

log = logging.getLogger("servico")


def carregar(caminho=CAMINHO_MODELO):
    """Devolve o artefato ou None (a API sobe mesmo assim e responde 503)."""
    try:
        artefato = joblib.load(caminho)
    except Exception:
        log.exception("Nao foi possivel carregar o modelo em %s", caminho)
        return None
    log.info("Modelo %s carregado (treinado ate %s)", artefato["nome"], artefato["treinado_ate"])
    return artefato


def metricas(caminho=CAMINHO_METRICAS):
    """Metricas do campeao e do baseline; None se o relatorio nao existir."""
    if not caminho.exists():
        return None
    return json.loads(caminho.read_text(encoding="utf-8"))


def prever(artefato, linhas):
    """linhas: lista de dicts com as features cruas. Uma unica chamada vetorizada."""
    pipeline = artefato["pipeline"]
    X = pd.DataFrame(linhas)[artefato["features"]]
    resultados = []
    for proba in pipeline.predict_proba(X):
        probabilidades = {str(c): float(p) for c, p in zip(pipeline.classes_, proba)}
        bandeira = max(probabilidades, key=probabilidades.get)
        resultados.append({
            "bandeira_prevista": bandeira,
            "cobranca_prevista": int(bandeira != "Verde"),
            "probabilidades": probabilidades,
            "modelo": artefato["nome"],
            "treinado_ate": str(artefato["treinado_ate"]),
        })
    return resultados
