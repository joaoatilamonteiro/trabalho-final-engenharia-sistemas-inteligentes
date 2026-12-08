"""Montagem da tabela final (uma linha por mes-alvo, features defasadas) e separacao treino/inferencia."""

import pandas as pd

from .config import COLS_ALVO, COLS_EAR_RENAME, COLS_ID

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
