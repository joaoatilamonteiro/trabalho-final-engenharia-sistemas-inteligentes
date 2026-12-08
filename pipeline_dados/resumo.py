"""Resumo impresso ao final da execucao."""

def _cobertura(nome, wide):
    if wide is None or wide.empty:
        return f"{nome}: sem dados"
    return f"{nome}: {wide.index.min()} a {wide.index.max()} ({len(wide)} meses)"


def imprimir_resumo(a, dest, band, ear, usados, pld, gsf, treino, descartadas, inferencia,
                    feats, col_gsf, ds_gsf, meta, saida_ds, saida_gsf):
    print("\n=== RESUMO ===")
    print(f"Bandeiras: {len(band)} meses ({band.mes.min()} a {band.mes.max()})")
    print(f"EAR: {ear['mes'].min()} a {ear['mes'].max()}")
    print(f"Extras usados: {usados or 'nenhum'}")
    if pld is not None:
        print(_cobertura("PLD", pld))
    if gsf is not None:
        print(_cobertura("GSF (calculado)", gsf))
    print(f"Tabela principal: {len(treino)} linhas de treino, {len(descartadas)} descartadas, "
          f"{len(inferencia)} de inferencia, {len(feats)} features")
    pior = treino[feats].isna().mean().sort_values(ascending=False)
    if len(pior) and pior.iloc[0] > 0.05:
        print("Colunas com mais de 5% de vazios (confira):")
        print(pior[pior > 0.05].round(2).to_string())
    if col_gsf and len(ds_gsf):
        alvo_gsf = len(ds_gsf)
        print(f"Tabela com GSF (lag {a.gsf_lag}): {len(ds_gsf)} linhas, {alvo_gsf} com alvo "
              f"({ds_gsf['mes'].min()} a {ds_gsf['mes'].max()})")
        if alvo_gsf < 40:
            print("   ATENCAO: poucos meses com GSF; use so como experimento secundario.")
    print(f"Mes a prever: {meta['mes_a_prever']} (sem alvo, so features)")
    print(f"Pasta com todos os arquivos: {dest.resolve()}")
    print(f"Tabela pronta: {saida_ds.resolve()}")
    print(f"Tabela com GSF: {saida_gsf.resolve()}")
