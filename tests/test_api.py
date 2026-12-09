"""Testes da API. Usam um modelo pequeno e sintetico: nao dependem de dvc pull."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import ExtraTreesClassifier

import api
from servico import modelo
from servico.schemas import NUMERICAS
from treinar_modelos import ORDEM, montar_pipeline

FEATURES = NUMERICAS + ["bandeira_m1", "cobranca_m1", "mes_do_ano"]
EXEMPLO = {**{n: 50.0 for n in NUMERICAS}, "bandeira_m1": "Verde", "cobranca_m1": 0, "mes_do_ano": 12}


@pytest.fixture
def artefato():
    X = pd.DataFrame([{**EXEMPLO, "bandeira_m1": ORDEM[i % 4]} for i in range(40)])
    X[NUMERICAS] = np.random.default_rng(0).random((40, len(NUMERICAS)))
    pipe = montar_pipeline(ExtraTreesClassifier(n_estimators=10, random_state=0), False, FEATURES)
    pipe.fit(X, [ORDEM[i % 4] for i in range(40)])
    return {"pipeline": pipe, "features": FEATURES, "classes": list(pipe.classes_), "nome": "teste",
            "params": {}, "alvo": "bandeira", "metrica": "f1_macro", "treinado_ate": "2026-11",
            "versao_sklearn": "x"}


@pytest.fixture
def cliente(artefato, monkeypatch, tmp_path):
    monkeypatch.setattr(modelo, "carregar", lambda: artefato)
    csv = tmp_path / "inferencia.csv"
    pd.DataFrame([{"mes": "2026-12", **EXEMPLO}]).to_csv(csv, index=False)
    monkeypatch.setattr(modelo, "CAMINHO_INFERENCIA", csv)
    with TestClient(api.app) as c:
        yield c


def test_health(cliente):
    assert cliente.get("/health").json() == {"status": "ok", "modelo_carregado": True}


def test_info(cliente):
    assert len(cliente.get("/modelo/info").json()["features"]) == 44


def test_prever(cliente):
    r = cliente.post("/prever", json={"identificador": "a", "features": EXEMPLO}).json()
    assert r["identificador"] == "a" and r["bandeira_prevista"] in ORDEM
    assert sum(r["probabilidades"].values()) == pytest.approx(1)


def test_escassez_aceita(cliente):
    corpo = {"features": {**EXEMPLO, "bandeira_m1": "Escassez Hídrica", "cobranca_m1": 1}}
    assert cliente.post("/prever", json=corpo).status_code == 200


@pytest.mark.parametrize("campo,valor", [("bandeira_m1", "Roxa"), ("mes_do_ano", 13),
                                         ("cobranca_m1", 2), ("extra", 1)])
def test_invalido(cliente, campo, valor):
    assert cliente.post("/prever", json={"features": {**EXEMPLO, campo: valor}}).status_code == 422


def test_lote(cliente):
    r = cliente.post("/prever/lote", json={"itens": [{"features": EXEMPLO}] * 2})
    assert r.status_code == 200 and len(r.json()) == 2


def test_demonstracao(cliente):
    r = cliente.get("/demonstracao").json()
    assert r["mes"] == "2026-12" and r["bandeira_oficial_aneel"] == "Verde"


def test_sem_modelo(monkeypatch):
    monkeypatch.setattr(modelo, "carregar", lambda: None)
    with TestClient(api.app) as c:
        assert c.get("/health").json()["status"] == "degraded"
        assert c.get("/modelo/info").status_code == 503
        assert c.post("/prever", json={"features": EXEMPLO}).status_code == 503
