"""Relatorio de downloads: registro de cada tentativa e resumo final."""

import json
from pathlib import Path

RELATORIO = []          # um registro por tentativa; resumido no fim da execucao


def registrar(fonte, arquivo, resultado, etapa="", detalhe=""):
    RELATORIO.append({"fonte": fonte, "arquivo": arquivo, "resultado": resultado,
                      "etapa": etapa, "detalhe": str(detalhe)[:300]})


def resumo_downloads(dest: Path):
    """Imprime e salva o que deu certo, o que usou copia local e o que ficou pendente."""
    final = {}
    for r in RELATORIO:
        k = (r["fonte"], r["arquivo"])
        pri = {"ok": 3, "copia_local": 2, "falha": 1, "invalido": 0}.get(r["resultado"], 1)
        if k not in final or pri > final[k][0]:
            final[k] = (pri, r)
    ok = sum(1 for p, r in final.values() if p == 3)
    local = [k for k, (p, r) in final.items() if p == 2]
    pend = [(k, r) for k, (p, r) in final.items() if p <= 1 and r["etapa"] != "raspar pagina"]
    print(f"\n=== DOWNLOADS: {ok} baixados agora, {len(local)} com copia local, "
          f"{len(pend)} pendentes ===")
    for (fonte, arq), r in pend:
        print(f"  pendente: {fonte} / {arq} ({r['resultado']} em '{r['etapa']}': {r['detalhe'][:100]})")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "relatorio_download.json").write_text(
        json.dumps(RELATORIO, ensure_ascii=False, indent=1), encoding="utf-8")
