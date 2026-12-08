"""Etapa de montagem das series mensais auxiliares (extras ONS, PLD e GSF)."""

from .erros import SchemaInvalido
from .montagem_ccee import montar_gsf_mensal, montar_pld_mensal
from .montagem_extras import montar_extra_mensal


def montar_fontes_mensais(f_extra, f_pld, f_gsf):
    extras, usados = [], []
    for n, arqs in f_extra.items():
        if not arqs:
            continue
        try:
            w = montar_extra_mensal(n, arqs)
        except SchemaInvalido:
            raise
        except Exception as e:                       # um extra com problema nao derruba o resto
            print(f"[aviso] {n.upper()} ignorado: {e}")
            continue
        if w is not None:
            extras.append(w)
            usados.append(n)

    pld = None
    if f_pld:
        try:
            pld = montar_pld_mensal(f_pld)
            extras.append(pld)
            usados.append("pld")
        except Exception as e:
            print(f"[aviso] PLD ignorado: {e}")

    gsf = None
    if f_gsf:
        try:
            gsf = montar_gsf_mensal(f_gsf)
        except SchemaInvalido:
            raise
        except Exception as e:
            print(f"[aviso] GSF ignorado: {e}")
    return extras, usados, pld, gsf
