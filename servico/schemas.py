"""Contratos de entrada e saida da API."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, create_model

SUBSISTEMAS = ["N", "NE", "S", "SE"]
PREFIXOS = [
    "ear_pct_fim", "ear_pct_media", "ear_pct_min", "ear_pct_var_mes",
    "ena_bruta_mwmed_media", "ena_bruta_pctmlt_media",
    "ena_armaz_mwmed_media", "ena_armaz_pctmlt_media",
    "carga_mwmed_media", "pld_rsmwh",
]
NUMERICAS = [f"{p}_{s}_m1" for p in PREFIXOS for s in SUBSISTEMAS] + ["pld_rsmwh_medio_m1"]

Bandeira = Literal["Verde", "Amarela", "Vermelha P1", "Vermelha P2", "Escassez Hídrica"]

# 41 campos numericos gerados a partir das listas acima + 3 de contexto = 44
Features = create_model(
    "Features",
    __config__=ConfigDict(extra="forbid", allow_inf_nan=False),
    **{nome: (float, ...) for nome in NUMERICAS},
    bandeira_m1=(Bandeira, ...),
    cobranca_m1=(int, Field(ge=0, le=1)),
    mes_do_ano=(int, Field(ge=1, le=12)),
)


class Requisicao(BaseModel):
    identificador: Optional[str] = None
    features: Features


class Lote(BaseModel):
    itens: list[Requisicao] = Field(min_length=1, max_length=100)


class Previsao(BaseModel):
    identificador: Optional[str] = None
    bandeira_prevista: str
    cobranca_prevista: int
    probabilidades: dict[str, float]
    modelo: str
    treinado_ate: str
