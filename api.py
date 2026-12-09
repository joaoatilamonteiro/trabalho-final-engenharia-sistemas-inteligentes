"""Modulo 3 (Servico): API REST que encapsula o modelo campeao.

Uso (na raiz do repositorio):  uvicorn api:app --port 8000
Documentacao interativa:       http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request

from servico import modelo
from servico.schemas import Features, Lote, Previsao, Requisicao

# Bandeiras ja anunciadas pela ANEEL, para conferir a demonstracao
OFICIAL_ANEEL = {"2026-12": "Verde"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.artefato = modelo.carregar()
    yield
    app.state.artefato = None


app = FastAPI(title="API de Previsão da Bandeira Tarifária", version="1.0.0", lifespan=lifespan)


def artefato_pronto(request: Request):
    artefato = request.app.state.artefato
    if artefato is None:
        raise HTTPException(503, "Modelo indisponível. Verifique modelos/modelo_campeao.joblib (dvc pull).")
    return artefato


@app.get("/health")
def health(request: Request):
    pronto = request.app.state.artefato is not None
    return {"status": "ok" if pronto else "degraded", "modelo_carregado": pronto}


@app.get("/modelo/info")
def info(artefato=Depends(artefato_pronto)):
    chaves = ["nome", "params", "alvo", "metrica", "classes", "treinado_ate", "versao_sklearn", "features"]
    return {**{c: artefato[c] for c in chaves}, "avaliacao": modelo.metricas()}


@app.post("/prever", response_model=Previsao)
def prever(req: Requisicao, artefato=Depends(artefato_pronto)):
    resultado = modelo.prever(artefato, [req.features.model_dump()])[0]
    return {**resultado, "identificador": req.identificador}


@app.post("/prever/lote", response_model=list[Previsao])
def prever_lote(lote: Lote, artefato=Depends(artefato_pronto)):
    resultados = modelo.prever(artefato, [i.features.model_dump() for i in lote.itens])
    return [{**r, "identificador": i.identificador} for r, i in zip(resultados, lote.itens)]


@app.get("/demonstracao")
def demonstracao(artefato=Depends(artefato_pronto)):
    if not modelo.CAMINHO_INFERENCIA.exists():
        raise HTTPException(503, "dataset_inferencia.csv ausente (dvc pull).")
    linha = pd.read_csv(modelo.CAMINHO_INFERENCIA).iloc[0].to_dict()
    mes = str(linha.pop("mes"))
    features = Features(**linha).model_dump()
    resultado = modelo.prever(artefato, [features])[0]
    oficial = OFICIAL_ANEEL.get(mes)
    return {
        "mes": mes,
        **resultado,
        "bandeira_oficial_aneel": oficial,
        "acertou": None if oficial is None else resultado["bandeira_prevista"] == oficial,
    }
