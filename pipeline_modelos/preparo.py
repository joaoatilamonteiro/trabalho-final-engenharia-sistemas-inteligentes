"""Preparo compartilhado entre treino e servico (API).

Fica dentro do pipeline serializado: o binario aceita as features "cruas"
(inclusive bandeira_m1 como texto) e converte aqui dentro.
"""

import unicodedata

import numpy as np
import pandas as pd

# Ordem das classes (do menos ao mais grave). Escassez Hidrica entra em Vermelha P2.
ORDEM = ["Verde", "Amarela", "Vermelha P1", "Vermelha P2"]
_CODIGO = {b: i for i, b in enumerate(ORDEM)}


def _sem_acento(texto):
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


def normalizar_bandeira(valor):
    """Converte o rotulo original para uma das 4 classes de ORDEM (NaN continua NaN)."""
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return np.nan
    t = _sem_acento(str(valor)).strip().lower()
    if "escass" in t:
        return "Vermelha P2"
    if "vermelh" in t:
        if "2" in t:
            return "Vermelha P2"
        if "1" in t:
            return "Vermelha P1"
    if "amarel" in t:
        return "Amarela"
    if "verde" in t:
        return "Verde"
    raise ValueError(f"Bandeira desconhecida: {valor!r}")


def _codigo_bandeira(valor):
    b = normalizar_bandeira(valor)
    return np.nan if (isinstance(b, float) and np.isnan(b)) else float(_CODIGO[b])


def preparar_features(X, colunas):
    """Seleciona as colunas na ordem certa e converte bandeira_m1 para codigo ordinal (0-3)."""
    X = pd.DataFrame(X)
    faltando = [c for c in colunas if c not in X.columns]
    if faltando:
        raise ValueError(f"Features ausentes na entrada: {faltando}")
    X = X[colunas].copy()
    if "bandeira_m1" in X.columns:
        X["bandeira_m1"] = X["bandeira_m1"].map(_codigo_bandeira)
    return X.astype(float)


def carregar_dataset(caminho):
    """Le o CSV de treino, cria a coluna `alvo` (4 classes) e ordena por mes."""
    df = pd.read_csv(caminho)
    if "bandeira" not in df.columns or "mes" not in df.columns:
        raise ValueError(f"{caminho} precisa ter as colunas 'mes' e 'bandeira'")
    df["alvo"] = df["bandeira"].map(normalizar_bandeira)
    if df["alvo"].isna().any():
        raise ValueError("Ha linhas sem bandeira no dataset de treino")
    return df.sort_values("mes").reset_index(drop=True)
