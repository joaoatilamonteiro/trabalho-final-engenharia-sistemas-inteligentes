"""
Analise Exploratoria de Dados (AED) - Previsao da Bandeira Tarifaria (CK0444).

Executa a auditoria de qualidade dos datasets consolidados por baixar_dados.py,
analisa a dinamica temporal do alvo (bandeira e cobranca), avalia sazonalidade,
tendencias estruturais, testes estatisticos, multicolinearidade e o dataset
secundario com GSF (2024-2026), salvando os graficos em docs/figuras_aed/.
"""

from pathlib import Path
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats

warnings.filterwarnings("ignore", category=FutureWarning)

ORDEM_BANDEIRAS = ["Verde", "Amarela", "Vermelha P1", "Vermelha P2", "Escassez Hídrica"]
CORES_BANDEIRA = {
    "Verde": "#2ecc71",
    "Amarela": "#f1c40f",
    "Vermelha P1": "#e67e22",
    "Vermelha P2": "#c0392b",
    "Escassez Hídrica": "#6c3483",
}


def configurar_estilo() -> None:
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams["figure.dpi"] = 120
    plt.rcParams["savefig.dpi"] = 150
    plt.rcParams["axes.titlesize"] = 12
    plt.rcParams["axes.labelsize"] = 10


def carregar_dados(repo: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df = pd.read_csv(repo / "dataset_modelagem.csv")
    df_gsf = pd.read_csv(repo / "dataset_modelagem_gsf.csv")
    ear_mensal = pd.read_csv(repo / "dados" / "ear_mensal.csv")

    df["mes_dt"] = pd.to_datetime(df["mes"] + "-01")
    df_gsf["mes_dt"] = pd.to_datetime(df_gsf["mes"] + "-01")
    return df, df_gsf, ear_mensal


def auditar_qualidade(df: pd.DataFrame, df_gsf: pd.DataFrame, ear_mensal: pd.DataFrame) -> pd.DataFrame:
    print("=" * 72)
    print("1. AUDITORIA DE QUALIDADE, COBERTURA E VALORES AUSENTES")
    print("=" * 72)
    print(f"dataset_modelagem.csv:     {df.shape[0]} linhas x {df.shape[1]-1} colunas | {df['mes'].min()} a {df['mes'].max()}")
    print(f"dataset_modelagem_gsf.csv: {df_gsf.shape[0]} linhas x {df_gsf.shape[1]-1} colunas | {df_gsf['mes'].min()} a {df_gsf['mes'].max()}")
    print(f"Duplicatas em 'mes' (principal / GSF): {df['mes'].duplicated().sum()} / {df_gsf['mes'].duplicated().sum()}")

    incompletos = ear_mensal.loc[~ear_mensal["completo"], ["mes", "id_subsistema", "dias", "ear_fim", "completo"]]
    print("\nMeses incompletos em dados/ear_mensal.csv (excluidos das features):")
    print(incompletos.to_string(index=False))

    cols_resumo = ["mes", "bandeira", "cobranca", "ear_fim_SE_m1", "ear_var_mes_SE_m1", "pld_medio_m1", "bandeira_m1"]
    print("\nLinhas com algum NaN em dataset_modelagem.csv:")
    print(df.loc[df.isna().any(axis=1), cols_resumo].to_string(index=False))

    labeled = df.dropna(subset=["cobranca"]).copy()
    print("\nResumo de aproveitamento (dataset principal):")
    print(f"  - Total de linhas:                                     {len(df)}")
    print(f"  - Meses rotulados (2015-01 a 2026-11):                 {len(labeled)}")
    print(f"  - Meses rotulados 100% completos (2015-03 a 2026-11):  {len(labeled.dropna())}")
    print(f"  - Mes futuro a prever (sem alvo):                      {df.loc[df['cobranca'].isna(), 'mes'].tolist()}")
    return labeled


def analisar_alvo(labeled: pd.DataFrame, fig_dir: Path) -> None:
    print("\n" + "=" * 72)
    print("2. ANALISE DA VARIAVEL-ALVO (bandeira e cobranca)")
    print("=" * 72)
    cont_5 = labeled["bandeira"].value_counts().reindex(ORDEM_BANDEIRAS)
    pct_5 = (cont_5 / len(labeled) * 100).round(2)
    print("Distribuicao multiclasse (n = 143):")
    print(pd.DataFrame({"contagem": cont_5, "percentual_%": pct_5}).to_string())

    cont_bin = labeled["cobranca"].value_counts().sort_index()
    print("\nDistribuicao binaria 'cobranca' (0 = Verde, 1 = Acionada):")
    print(pd.DataFrame({"contagem": cont_bin, "percentual_%": (cont_bin / len(labeled) * 100).round(2)}).to_string())

    # Figura 1: Serie temporal das bandeiras
    mapa_nivel = {b: i for i, b in enumerate(ORDEM_BANDEIRAS)}
    fig, ax = plt.subplots(figsize=(14, 4.4))
    ax.bar(
        labeled["mes_dt"],
        labeled["bandeira"].map(mapa_nivel) + 1,
        width=25,
        color=labeled["bandeira"].map(CORES_BANDEIRA),
        edgecolor="none",
        alpha=0.92,
    )
    ax.set_yticks([1, 2, 3, 4, 5])
    ax.set_yticklabels(ORDEM_BANDEIRAS)
    ax.set_ylim(0, 5.6)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_title("Série Temporal do Acionamento das Bandeiras Tarifárias (2015-01 a 2026-11)", pad=28)
    ax.set_xlabel("Ano")
    ax.set_ylabel("Bandeira Acionada")

    ax.axvspan(pd.Timestamp("2021-09-01"), pd.Timestamp("2022-04-30"), color="#6c3483", alpha=0.10)
    ax.text(pd.Timestamp("2021-08-15"), 5.05, "Crise Hídrica\n(8 meses)", fontsize=8.5, ha="right", color="#4a235a", fontweight="bold")
    ax.axvspan(pd.Timestamp("2022-05-01"), pd.Timestamp("2024-06-30"), color="#2ecc71", alpha=0.10)
    ax.text(pd.Timestamp("2023-06-01"), 4.6, "26 meses seguidos\nem Bandeira Verde", fontsize=8.5, ha="center", color="#1e8449", fontweight="bold")

    legend_patches = [mpatches.Patch(color=CORES_BANDEIRA[b], label=f"{b} ({cont_5[b]})") for b in ORDEM_BANDEIRAS]
    ax.legend(handles=legend_patches, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=5, frameon=True, fontsize=8.5)
    plt.tight_layout()
    plt.savefig(fig_dir / "01_serie_temporal_bandeiras.png")
    plt.close(fig)

    # Figura 2: Distribuicao e matriz de transicao
    trans_5 = pd.crosstab(labeled["bandeira_m1"], labeled["bandeira"]).reindex(
        index=ORDEM_BANDEIRAS, columns=ORDEM_BANDEIRAS, fill_value=0
    )
    trans_5_pct = trans_5.div(trans_5.sum(axis=1), axis=0) * 100
    trans_bin = pd.crosstab(labeled["cobranca_m1"], labeled["cobranca"])
    trans_bin_pct = trans_bin.div(trans_bin.sum(axis=1), axis=0) * 100

    print("\nMatriz de Transicao Binaria (cobranca_m1 -> cobranca) [% por linha]:")
    print(trans_bin_pct.round(1).to_string())

    fig, axes = plt.subplots(1, 2, figsize=(14, 5), gridspec_kw={"width_ratios": [1, 1.55]})
    sns.barplot(x=cont_5.index, y=cont_5.values, hue=cont_5.index, palette=CORES_BANDEIRA, legend=False, ax=axes[0])
    for i, v in enumerate(cont_5.values):
        axes[0].text(i, v + 1.2, f"{v}\n({pct_5.iloc[i]:.1f}%)", ha="center", va="bottom", fontsize=9)
    axes[0].set_ylim(0, 82)
    axes[0].set_title("Distribuição das Classes (n = 143)")
    axes[0].set_ylabel("Número de Meses")
    axes[0].set_xlabel("")
    axes[0].tick_params(axis="x", rotation=20)

    sns.heatmap(trans_5_pct, annot=True, fmt=".1f", cmap="YlOrRd", cbar_kws={"label": "% da linha (M-1)"}, ax=axes[1])
    axes[1].set_title("Matriz de Transição: Bandeira (M-1) -> Bandeira (M) [%]")
    axes[1].set_xlabel("Bandeira no Mês Alvo (M)")
    axes[1].set_ylabel("Bandeira no Mês Anterior (M-1)")

    plt.tight_layout()
    plt.savefig(fig_dir / "02_distribuicao_e_transicao_alvo.png")
    plt.close(fig)


def analisar_sazonalidade_e_tendencias(labeled: pd.DataFrame, fig_dir: Path) -> None:
    print("\n" + "=" * 72)
    print("3. SAZONALIDADE MENSAL E TENDENCIAS ESTRUTURAIS (2015-2026)")
    print("=" * 72)
    labeled["ano"] = labeled["mes"].str[:4].astype(int)
    labeled["ano_frac"] = labeled["ano"] + (labeled["mes_do_ano"] - 1) / 12.0

    sazonal = labeled.groupby("mes_do_ano").agg(
        meses=("cobranca", "count"),
        taxa_cobranca=("cobranca", "mean"),
    ).reset_index()
    sazonal["taxa_pct"] = (sazonal["taxa_cobranca"] * 100).round(1)
    print("Taxa de acionamento por mes do ano:")
    print(sazonal[["mes_do_ano", "meses", "taxa_pct"]].to_string(index=False))

    anual = pd.crosstab(labeled["ano"], labeled["bandeira"]).reindex(columns=ORDEM_BANDEIRAS, fill_value=0)

    # Figura 3: Sazonalidade mensal + composicao anual
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 4.8))
    axes[0].bar(sazonal["mes_do_ano"], sazonal["taxa_pct"], color="#34495e", alpha=0.85)
    for m, val in zip(sazonal["mes_do_ano"], sazonal["taxa_pct"]):
        axes[0].text(m, val + 1.5, f"{val:.0f}%", ha="center", fontsize=8.5)
    axes[0].axhline(labeled["cobranca"].mean() * 100, color="#c0392b", linestyle="--", linewidth=1.2, label="Média histórica (51,7%)")
    axes[0].set_xticks(range(1, 13))
    axes[0].set_ylim(0, 80)
    axes[0].set_title("Sazonalidade: Taxa de Acionamento por Mês do Ano")
    axes[0].set_xlabel("Mês do Ano (1 = Jan ... 12 = Dez)")
    axes[0].set_ylabel("% de Meses com Cobrança (cobranca = 1)")
    axes[0].legend(loc="upper left")

    anual.plot(kind="bar", stacked=True, color=[CORES_BANDEIRA[b] for b in ORDEM_BANDEIRAS], ax=axes[1], width=0.75)
    axes[1].set_title("Composição Anual das Bandeiras Tarifárias (2015–2026)")
    axes[1].set_xlabel("Ano")
    axes[1].set_ylabel("Número de Meses")
    axes[1].legend(title="Bandeira", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8.5)
    axes[1].tick_params(axis="x", rotation=0)

    plt.tight_layout()
    plt.savefig(fig_dir / "03_sazonalidade_mensal_anual.png")
    plt.close(fig)

    # Figura 7: Tendencias estruturais de longo prazo
    r_carga_t = labeled["carga_cargaenergiamwmed_SE_m1"].corr(labeled["ano_frac"])
    r_ear_t = labeled["ear_fim_SE_m1"].corr(labeled["ano_frac"])
    r_pld_t = labeled["pld_medio_m1"].corr(labeled["ano_frac"])
    print(f"\nCorrelacao linear com o tempo (2015-2026): Carga SE r={r_carga_t:.3f} | EAR SE r={r_ear_t:.3f} | PLD medio r={r_pld_t:.3f}")

    fig, axes = plt.subplots(3, 1, figsize=(13.5, 8.2), sharex=True)
    series_cfg = [
        (axes[0], "ear_fim_SE_m1", f"EAR Final Subsistema SE/CO (M-1) — Correlação com tempo r = {r_ear_t:.2f}", "EAR (%)", "#2980b9"),
        (axes[1], "pld_medio_m1", f"PLD Médio Mensal (M-1) — Correlação com tempo r = {r_pld_t:.2f}", "PLD (R$/MWh)", "#d35400"),
        (axes[2], "carga_cargaenergiamwmed_SE_m1", f"Carga de Energia SE/CO (M-1) — Tendência crescente r = {r_carga_t:.2f}", "Carga (MWmed)", "#16a085"),
    ]
    for ax, col, titulo, ylabel, color in series_cfg:
        ax.plot(labeled["mes_dt"], labeled[col], color=color, linewidth=1.7)
        for _, row in labeled.iterrows():
            if row["cobranca"] == 1:
                ax.axvspan(row["mes_dt"] - pd.Timedelta(days=14), row["mes_dt"] + pd.Timedelta(days=14), color="#e74c3c", alpha=0.10)
        ax.set_title(titulo)
        ax.set_ylabel(ylabel)

    axes[2].xaxis.set_major_locator(mdates.YearLocator())
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[2].set_xlabel("Ano (faixas vermelhas ao fundo = meses com cobrança)")
    plt.tight_layout()
    plt.savefig(fig_dir / "07_tendencia_temporal_carga_ear_pld.png")
    plt.close(fig)


def analisar_distribuicoes_e_testes(labeled: pd.DataFrame, fig_dir: Path) -> None:
    print("\n" + "=" * 72)
    print("4. DISTRIBUICOES, OUTLIERS E TESTES ESTATISTICOS")
    print("=" * 72)
    features_chave = [
        "ear_fim_SE_m1",
        "ear_fim_NE_m1",
        "ear_fim_S_m1",
        "ear_fim_N_m1",
        "ear_var_mes_SE_m1",
        "ena_bruta_regiao_percentualmlt_SE_m1",
        "ena_bruta_regiao_percentualmlt_NE_m1",
        "ena_bruta_regiao_percentualmlt_S_m1",
        "carga_cargaenergiamwmed_SE_m1",
        "pld_medio_m1",
    ]

    rows = []
    for col in features_chave:
        s = labeled[col].dropna()
        q1, _, q3 = s.quantile([0.25, 0.50, 0.75])
        iqr = q3 - q1
        n_out = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        g0 = labeled.loc[labeled["cobranca"] == 0, col].dropna()
        g1 = labeled.loc[labeled["cobranca"] == 1, col].dropna()
        _, p_mw = stats.mannwhitneyu(g0, g1, alternative="two-sided")
        grupos_5 = [labeled.loc[labeled["bandeira"] == b, col].dropna() for b in ORDEM_BANDEIRAS]
        _, p_kw = stats.kruskal(*grupos_5)
        rows.append({
            "feature": col,
            "media_Verde": g0.mean(),
            "media_Cobranca": g1.mean(),
            "mediana_Verde": g0.median(),
            "mediana_Cobranca": g1.median(),
            "outliers_IQR": n_out,
            "p_MannWhitney": p_mw,
            "p_Kruskal5": p_kw,
        })

    tabela = pd.DataFrame(rows).set_index("feature")
    print(tabela.round({
        "media_Verde": 2, "media_Cobranca": 2,
        "mediana_Verde": 2, "mediana_Cobranca": 2,
        "p_MannWhitney": 5, "p_Kruskal5": 5,
    }).to_string())

    # Figura 4: Boxplots por bandeira
    plot_cols = [
        ("ear_fim_SE_m1", "EAR Final SE/CO (%)"),
        ("ear_fim_NE_m1", "EAR Final NE (%)"),
        ("pld_medio_m1", "PLD Médio (R$/MWh)"),
        ("ena_bruta_regiao_percentualmlt_SE_m1", "ENA Bruta SE/CO (% MLT)"),
        ("ena_bruta_regiao_percentualmlt_NE_m1", "ENA Bruta NE (% MLT)"),
        ("carga_cargaenergiamwmed_SE_m1", "Carga SE/CO (MWmed)"),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    for ax, (col, titulo) in zip(axes.flat, plot_cols):
        sns.boxplot(
            data=labeled, x="bandeira", y=col, order=ORDEM_BANDEIRAS,
            hue="bandeira", palette=CORES_BANDEIRA, legend=False, ax=ax, fliersize=3
        )
        ax.set_title(titulo)
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.tick_params(axis="x", rotation=22)

    fig.suptitle("Distribuição das Principais Features (M-1) por Bandeira Acionada (M)", fontsize=13, y=1.01)
    plt.tight_layout()
    plt.savefig(fig_dir / "04_features_por_bandeira_boxplots.png", bbox_inches="tight")
    plt.close(fig)


def analisar_correlacoes_e_multicolinearidade(labeled: pd.DataFrame, fig_dir: Path) -> None:
    print("\n" + "=" * 72)
    print("5. CORRELACOES COM O ALVO E MULTICOLINEARIDADE")
    print("=" * 72)
    num_cols = [
        c for c in labeled.select_dtypes(include=[np.number]).columns
        if c not in ("cobranca", "ano", "ano_frac", "mes_do_ano")
    ]
    spearman_alvo = labeled[num_cols].corrwith(labeled["cobranca"], method="spearman").sort_values(key=abs, ascending=False)
    print("Top 15 correlacoes de Spearman com 'cobranca':")
    print(spearman_alvo.head(15).round(4).to_string())

    feat_num = [c for c in num_cols if c != "cobranca_m1"]
    corr_mat = labeled[feat_num].corr(method="pearson")
    pares = [
        (feat_num[i], feat_num[j], corr_mat.iloc[i, j])
        for i in range(len(feat_num))
        for j in range(i + 1, len(feat_num))
        if abs(corr_mat.iloc[i, j]) >= 0.95
    ]
    pares_df = pd.DataFrame(pares, columns=["feature_1", "feature_2", "pearson_r"]).sort_values(
        "pearson_r", key=abs, ascending=False
    )
    print(f"\nTotal de pares de features com |Pearson r| >= 0.95: {len(pares_df)}")
    print(pares_df.round(4).to_string(index=False))

    # Figura 5: Top 15 + Matriz de correlacao representativa
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 6.2), gridspec_kw={"width_ratios": [1, 1.25]})
    top15 = spearman_alvo.head(15).sort_values()
    bar_cols = ["#c0392b" if v > 0 else "#2980b9" for v in top15.values]
    axes[0].barh(top15.index, top15.values, color=bar_cols, alpha=0.9)
    axes[0].axvline(0, color="black", linewidth=0.8)
    axes[0].set_title("Top 15 Correlações de Spearman com 'cobranca'")
    axes[0].set_xlabel("Correlação de Spearman")

    rep_cols = [
        "cobranca", "cobranca_m1", "pld_medio_m1", "pld_SE_m1", "pld_NE_m1",
        "ear_fim_SE_m1", "ear_media_SE_m1", "ear_fim_NE_m1", "ear_fim_S_m1", "ear_fim_N_m1",
        "ear_var_mes_SE_m1", "ena_bruta_regiao_percentualmlt_SE_m1", "ena_armazenavel_regiao_mwmed_SE_m1",
        "carga_cargaenergiamwmed_SE_m1", "mes_do_ano",
    ]
    short_names = {
        "ena_bruta_regiao_percentualmlt_SE_m1": "ena_bruta_pct_SE_m1",
        "ena_armazenavel_regiao_mwmed_SE_m1": "ena_armaz_mw_SE_m1",
        "carga_cargaenergiamwmed_SE_m1": "carga_mw_SE_m1",
    }
    corr_rep = labeled[rep_cols].corr(method="spearman").rename(index=short_names, columns=short_names)
    sns.heatmap(corr_rep, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1, annot_kws={"size": 7}, ax=axes[1])
    axes[1].set_title("Matriz de Correlação (Spearman) — Variáveis Representativas")
    axes[1].set_xticklabels(axes[1].get_xticklabels(), rotation=40, ha="right", fontsize=8)
    axes[1].tick_params(axis="y", labelsize=8)

    plt.tight_layout()
    plt.savefig(fig_dir / "05_correlacoes_e_multicolinearidade.png")
    plt.close(fig)


def analisar_gsf(df_gsf: pd.DataFrame, fig_dir: Path) -> None:
    print("\n" + "=" * 72)
    print("6. ANALISE DO DATASET SECUNDARIO COM GSF (2024-01 a 2026-11)")
    print("=" * 72)
    lg = df_gsf.dropna(subset=["cobranca"]).copy()
    print(f"Janela GSF rotulada: {lg['mes'].min()} a {lg['mes'].max()} (n = {len(lg)} meses)")
    print(lg.groupby("cobranca")["gsf_aprox_sin_m2"].agg(["count", "mean", "median", "std", "min", "max"]).round(4).to_string())

    r_gsf = lg["gsf_aprox_sin_m2"].corr(lg["cobranca"], method="spearman")
    r_pld_w = lg["pld_medio_m1"].corr(lg["cobranca"], method="spearman")
    r_ear_w = lg["ear_fim_SE_m1"].corr(lg["cobranca"], method="spearman")
    _, p_gsf = stats.mannwhitneyu(
        lg.loc[lg["cobranca"] == 0, "gsf_aprox_sin_m2"],
        lg.loc[lg["cobranca"] == 1, "gsf_aprox_sin_m2"],
    )
    print(f"\nNa janela 2024-01 a 2026-11 (n={len(lg)}):")
    print(f"  Spearman(gsf_aprox_sin_m2, cobranca) = {r_gsf:.4f} (Mann-Whitney p = {p_gsf:.5f})")
    print(f"  Spearman(pld_medio_m1, cobranca)     = {r_pld_w:.4f}")
    print(f"  Spearman(ear_fim_SE_m1, cobranca)    = {r_ear_w:.4f}")

    fig, axes = plt.subplots(1, 2, figsize=(14, 4.8))
    axes[0].plot(lg["mes_dt"], lg["gsf_aprox_sin_m2"], marker="o", color="#2c3e50", linewidth=1.8, label="GSF aprox SIN (M-2)")
    axes[0].axhline(1.0, color="gray", linestyle="--", linewidth=1, label="GSF = 1.0 (equilíbrio MRE)")
    for _, row in lg.iterrows():
        axes[0].scatter(
            row["mes_dt"], row["gsf_aprox_sin_m2"],
            color=CORES_BANDEIRA[row["bandeira"]], s=65, zorder=4, edgecolor="black", linewidth=0.5,
        )
    axes[0].set_title("GSF Aproximado (M-2) vs Bandeira Acionada (2024–2026)")
    axes[0].set_ylabel("gsf_aprox_sin_m2")
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    axes[0].tick_params(axis="x", rotation=30)
    axes[0].legend(loc="upper right", fontsize=8.5)

    sns.boxplot(
        data=lg, x="bandeira", y="gsf_aprox_sin_m2",
        order=[b for b in ORDEM_BANDEIRAS if b in lg["bandeira"].unique()],
        hue="bandeira", palette=CORES_BANDEIRA, legend=False, ax=axes[1],
    )
    axes[1].axhline(1.0, color="gray", linestyle="--", linewidth=1)
    axes[1].set_title(f"Distribuição do GSF (M-2) por Bandeira (Spearman binário = {r_gsf:.2f})")
    axes[1].set_xlabel("")
    axes[1].set_ylabel("gsf_aprox_sin_m2")

    plt.tight_layout()
    plt.savefig(fig_dir / "06_analise_gsf_2024_2026.png")
    plt.close(fig)


def main() -> None:
    configurar_estilo()
    repo = Path(__file__).resolve().parent
    fig_dir = repo / "docs" / "figuras_aed"
    fig_dir.mkdir(parents=True, exist_ok=True)

    df, df_gsf, ear_mensal = carregar_dados(repo)
    labeled = auditar_qualidade(df, df_gsf, ear_mensal)
    analisar_alvo(labeled, fig_dir)
    analisar_sazonalidade_e_tendencias(labeled, fig_dir)
    analisar_distribuicoes_e_testes(labeled, fig_dir)
    analisar_correlacoes_e_multicolinearidade(labeled, fig_dir)
    analisar_gsf(df_gsf, fig_dir)

    print("\n" + "=" * 72)
    print(f"AED concluida com sucesso. 7 graficos salvos em: {fig_dir}")
    print("=" * 72)


if __name__ == "__main__":
    main()
