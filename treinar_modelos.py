"""
Modulo 2 (Pipeline de Modelos) - Previsao da Bandeira Tarifaria (CK0444).

Etapas:
  1. Divisao temporal treino/teste (teste = meses >= --inicio-teste).
  2. Baseline: repete a bandeira do mes anterior (bandeira_m1).
  3. Experimentos: varios modelos candidatos, cada um com busca em grade usando
     TimeSeriesSplit SO no treino. A metrica de selecao e o F1 macro.
  4. Campeao: maior F1 macro medio na validacao (o teste NAO participa da escolha).
  5. Avaliacao no teste (baseline x campeao; candidatos so a titulo de informacao).
  6. Binario: pipeline do campeao reajustado com treino+teste (use --sem-refit-total
     para salvar o modelo ajustado so no treino).
  7. Atualiza dataset_colunas.json com alvo, metrica e modelo escolhido.

Uso (na raiz do repositorio):
    python treinar_modelos.py
    python treinar_modelos.py --inicio-teste 2025-01 --n-splits 5

Entradas:  dados/processados/dataset_modelagem.csv, dataset_colunas.json, dataset_inferencia.csv
Saidas:    modelos/modelo_treinado_apenas_nos_dados_de_treino.joblib
           relatorios/modelos/comparacao_candidatos.csv
           relatorios/modelos/metricas_campeao.json
           relatorios/modelos/matriz_confusao_campeao.png
           relatorios/modelos/predicao_inferencia.json
"""

import argparse
import json
import time
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.ensemble import (  # noqa: E402
    ExtraTreesClassifier,
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    make_scorer,
)
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit  # noqa: E402
from sklearn.neighbors import KNeighborsClassifier  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import FunctionTransformer, StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

from pipeline_modelos.preparo import (  # noqa: E402
    ORDEM,
    carregar_dataset,
    normalizar_bandeira,
    preparar_features,
)

SEED = 42
METRICA = "f1_macro"


# ------------------------------------------------------------------ argumentos
def ler_argumentos():
    ap = argparse.ArgumentParser(description="Modulo 2: experimentos, campeao e binario do modelo")
    ap.add_argument("--dados", default="dados/processados")
    ap.add_argument("--saida-modelos", default="modelos")
    ap.add_argument("--saida-relatorios", default="relatorios/modelos")
    ap.add_argument("--inicio-teste", default="2025-01", help="primeiro mes (AAAA-MM) do conjunto de teste")
    ap.add_argument("--n-splits", type=int, default=5, help="dobras do TimeSeriesSplit")
    ap.add_argument("--n-jobs", type=int, default=-1)
    ap.add_argument("--sem-refit-total", action="store_true",
                    help="salva o campeao ajustado so no treino (sem incluir o teste)")
    ap.add_argument("--sem-dicionario", action="store_true",
                    help="nao atualiza dataset_colunas.json")
    return ap.parse_args()


# ------------------------------------------------------------------ candidatos
def montar_pipeline(clf, escalar, features):
    passos = [
        ("preparo", FunctionTransformer(preparar_features, kw_args={"colunas": features})),
        ("imputar", SimpleImputer(strategy="median")),
    ]
    if escalar:
        passos.append(("escala", StandardScaler()))
    passos.append(("clf", clf))
    return Pipeline(passos)


def candidatos():
    """nome -> (classificador, grade de hiperparametros, precisa_escalar)."""
    return {
        "regressao_logistica": (
            LogisticRegression(max_iter=5000, class_weight="balanced"),
            {"clf__C": [0.01, 0.1, 1, 10]},
            True,
        ),
        "svm_rbf": (
            SVC(class_weight="balanced", probability=True, random_state=SEED),
            {"clf__C": [0.1, 1, 10], "clf__gamma": ["scale", 0.01]},
            True,
        ),
        "knn": (
            KNeighborsClassifier(),
            {"clf__n_neighbors": [3, 5, 9], "clf__weights": ["uniform", "distance"]},
            True,
        ),
        "random_forest": (
            RandomForestClassifier(n_estimators=300, class_weight="balanced_subsample",
                                   random_state=SEED, n_jobs=1),
            {"clf__max_depth": [None, 5, 10], "clf__min_samples_leaf": [1, 3]},
            False,
        ),
        "extra_trees": (
            ExtraTreesClassifier(n_estimators=300, class_weight="balanced",
                                 random_state=SEED, n_jobs=1),
            {"clf__max_depth": [None, 5, 10], "clf__min_samples_leaf": [1, 3]},
            False,
        ),
        "gradient_boosting": (
            GradientBoostingClassifier(random_state=SEED),
            {"clf__n_estimators": [100, 200], "clf__learning_rate": [0.05, 0.1],
             "clf__max_depth": [2, 3]},
            False,
        ),
        "hist_gradient_boosting": (
            HistGradientBoostingClassifier(min_samples_leaf=5, random_state=SEED),
            {"clf__max_iter": [100, 200], "clf__learning_rate": [0.05, 0.1],
             "clf__max_depth": [3, None]},
            False,
        ),
        "mlp": (
            MLPClassifier(max_iter=2000, random_state=SEED),
            {"clf__hidden_layer_sizes": [(16,), (32,)], "clf__alpha": [1e-3, 1e-2, 1e-1]},
            True,
        ),
    }


# ------------------------------------------------------------------ metricas
def avaliar(y_true, y_pred):
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    rel = classification_report(y_true, y_pred, labels=ORDEM, output_dict=True, zero_division=0)
    cob_t = (y_true != "Verde").astype(int)   # cobranca derivada: 1 = qualquer bandeira != Verde
    cob_p = (y_pred != "Verde").astype(int)
    return {
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_ponderado": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "acuracia": float(accuracy_score(y_true, y_pred)),
        "por_classe": {
            c: {k: float(rel[c][k]) for k in ("precision", "recall", "f1-score", "support")}
            for c in ORDEM
        },
        "matriz_confusao": confusion_matrix(y_true, y_pred, labels=ORDEM).tolist(),
        "cobranca": {
            "acuracia": float(accuracy_score(cob_t, cob_p)),
            "f1": float(f1_score(cob_t, cob_p, zero_division=0)),
        },
    }


def prever_baseline(X):
    """Baseline: a bandeira do mes M e igual a do mes M-1."""
    return X["bandeira_m1"].map(normalizar_bandeira).fillna("Verde")


def _nativo(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"Nao serializavel em JSON: {type(o)}")


def salvar_matriz(cm, caminho, titulo):
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(ORDEM)), ORDEM, rotation=30, ha="right")
    ax.set_yticks(range(len(ORDEM)), ORDEM)
    ax.set_xlabel("Previsto")
    ax.set_ylabel("Real")
    ax.set_title(titulo)
    maximo = max(max(l) for l in cm) or 1
    for i in range(len(ORDEM)):
        for j in range(len(ORDEM)):
            ax.text(j, i, cm[i][j], ha="center", va="center",
                    color="white" if cm[i][j] > maximo / 2 else "black")
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


# ------------------------------------------------------------------ principal
def main():
    a = ler_argumentos()
    dados = Path(a.dados)
    dir_modelos = Path(a.saida_modelos)
    dir_rel = Path(a.saida_relatorios)
    dir_modelos.mkdir(parents=True, exist_ok=True)
    dir_rel.mkdir(parents=True, exist_ok=True)

    caminho_colunas = dados / "dataset_colunas.json"
    colunas = json.loads(caminho_colunas.read_text(encoding="utf-8"))
    features = colunas["features"]
    df = carregar_dataset(dados / "dataset_modelagem.csv")

    # 1) divisao temporal
    treino = df[df["mes"] < a.inicio_teste]
    teste = df[df["mes"] >= a.inicio_teste]
    if treino.empty or teste.empty:
        raise SystemExit(f"Divisao invalida com --inicio-teste {a.inicio_teste}: "
                         f"treino={len(treino)} linhas, teste={len(teste)} linhas")
    X_tr, y_tr = treino[features], treino["alvo"]
    X_te, y_te = teste[features], teste["alvo"]
    print(f"Treino: {len(treino)} meses ({treino['mes'].min()} a {treino['mes'].max()}) | "
          f"Teste: {len(teste)} meses ({teste['mes'].min()} a {teste['mes'].max()})")
    print("Classes no treino:", y_tr.value_counts().reindex(ORDEM, fill_value=0).to_dict())
    print("Classes no teste: ", y_te.value_counts().reindex(ORDEM, fill_value=0).to_dict())

    cv = TimeSeriesSplit(n_splits=a.n_splits)
    scorer = make_scorer(f1_score, average="macro", zero_division=0)

    # 2) baseline (mesmas dobras temporais dos candidatos)
    base_tr = prever_baseline(X_tr)
    base_cv = [
        f1_score(y_tr.iloc[te], base_tr.iloc[te], average="macro", zero_division=0)
        for _, te in cv.split(X_tr)
    ]
    base_cv_media, base_cv_std = float(np.mean(base_cv)), float(np.std(base_cv))
    metricas_base = avaliar(y_te, prever_baseline(X_te))
    print(f"\nBASELINE  cv_f1_macro={base_cv_media:.3f}  teste_f1_macro={metricas_base['f1_macro']:.3f}")

    # 3) experimentos
    resultados = {}
    for nome, (clf, grade, escalar) in candidatos().items():
        t0 = time.time()
        gs = GridSearchCV(montar_pipeline(clf, escalar, features), grade, scoring=scorer,
                          cv=cv, n_jobs=a.n_jobs, refit=True, error_score="raise")
        gs.fit(X_tr, y_tr)
        i = gs.best_index_
        m_te = avaliar(y_te, gs.predict(X_te))
        resultados[nome] = {
            "estimador": gs.best_estimator_,
            "params": {k.replace("clf__", ""): v for k, v in gs.best_params_.items()},
            "cv_f1_macro": float(gs.cv_results_["mean_test_score"][i]),
            "cv_f1_macro_std": float(gs.cv_results_["std_test_score"][i]),
            "teste": m_te,
            "segundos": round(time.time() - t0, 1),
        }
        print(f"{nome:<24} cv_f1_macro={resultados[nome]['cv_f1_macro']:.3f} "
              f"(+-{resultados[nome]['cv_f1_macro_std']:.3f})  "
              f"teste_f1_macro={m_te['f1_macro']:.3f}  [{resultados[nome]['segundos']}s]")

    # 4) campeao: so a validacao temporal decide (desempata pelo menor desvio)
    ranking = sorted(resultados, key=lambda n: (-resultados[n]["cv_f1_macro"],
                                                resultados[n]["cv_f1_macro_std"]))
    campeao = ranking[0]
    r = resultados[campeao]
    print(f"\nCAMPEAO: {campeao}  params={r['params']}")
    if r["cv_f1_macro"] <= base_cv_media:
        print("ATENCAO: o campeao nao supera o baseline na validacao temporal.")

    comparacao = pd.DataFrame([
        {"modelo": "baseline_bandeira_anterior", "cv_f1_macro": base_cv_media,
         "cv_f1_macro_std": base_cv_std, "teste_f1_macro": metricas_base["f1_macro"],
         "teste_acuracia": metricas_base["acuracia"], "params": "", "campeao": False}
    ] + [
        {"modelo": n, "cv_f1_macro": resultados[n]["cv_f1_macro"],
         "cv_f1_macro_std": resultados[n]["cv_f1_macro_std"],
         "teste_f1_macro": resultados[n]["teste"]["f1_macro"],
         "teste_acuracia": resultados[n]["teste"]["acuracia"],
         "params": json.dumps(resultados[n]["params"], default=_nativo),
         "campeao": n == campeao}
        for n in ranking
    ])
    comparacao.to_csv(dir_rel / "comparacao_candidatos.csv", index=False)

    # 5) metricas do campeao x baseline no teste
    metricas = {
        "alvo": "bandeira (4 classes; Escassez Hidrica agrupada em Vermelha P2)",
        "metrica_principal": METRICA,
        "divisao": {
            "tipo": "temporal",
            "treino": [treino["mes"].min(), treino["mes"].max(), len(treino)],
            "teste": [teste["mes"].min(), teste["mes"].max(), len(teste)],
            "validacao": f"TimeSeriesSplit({a.n_splits}) dentro do treino",
        },
        "baseline": {"nome": "bandeira do mes anterior", "cv_f1_macro": base_cv_media,
                     "teste": metricas_base},
        "campeao": {"nome": campeao, "params": r["params"], "cv_f1_macro": r["cv_f1_macro"],
                    "cv_f1_macro_std": r["cv_f1_macro_std"], "teste": r["teste"]},
    }
    (dir_rel / "metricas_campeao.json").write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2, default=_nativo), encoding="utf-8")
    salvar_matriz(r["teste"]["matriz_confusao"], dir_rel / "matriz_confusao_campeao.png",
                  f"{campeao} (teste)")
    print(f"TESTE  baseline f1_macro={metricas_base['f1_macro']:.3f} acc={metricas_base['acuracia']:.3f} | "
          f"campeao f1_macro={r['teste']['f1_macro']:.3f} acc={r['teste']['acuracia']:.3f}")

    # 6) binario do campeao
    if a.sem_refit_total:
        final, treinado_ate = r["estimador"], treino["mes"].max()
    else:
        final = clone(r["estimador"]).fit(df[features], df["alvo"])
        treinado_ate = df["mes"].max()
    artefato = {
        "pipeline": final,
        "features": features,
        "classes": [str(c) for c in final.classes_],
        "ordem_bandeiras": ORDEM,
        "nome": campeao,
        "params": r["params"],
        "alvo": "bandeira",
        "metrica": METRICA,
        "treinado_ate": treinado_ate,
        "versao_sklearn": sklearn.__version__,
    }
    caminho_modelo = dir_modelos / "modelo_campeao.joblib"
    joblib.dump(artefato, caminho_modelo)
    print(f"Binario salvo em {caminho_modelo} (treinado ate {treinado_ate})")

    # previsao do mes seguinte (para a demonstracao do servico)
    caminho_inf = dados / "dataset_inferencia.csv"
    if caminho_inf.exists():
        inf = pd.read_csv(caminho_inf)
        if len(inf):
            proba = final.predict_proba(inf)
            previsoes = []
            for k in range(len(inf)):
                pred = str(final.classes_[int(np.argmax(proba[k]))])
                previsoes.append({
                    "mes": str(inf["mes"].iloc[k]),
                    "bandeira_prevista": pred,
                    "cobranca_prevista": int(pred != "Verde"),
                    "probabilidades": {str(c): float(p) for c, p in zip(final.classes_, proba[k])},
                })
            (dir_rel / "predicao_inferencia.json").write_text(
                json.dumps(previsoes, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Previsao do mes seguinte:", previsoes[0]["mes"], "->", previsoes[0]["bandeira_prevista"])

    # 7) dicionario de dados
    if not a.sem_dicionario:
        colunas["modelo"] = {
            "alvo": "bandeira (4 classes: Verde, Amarela, Vermelha P1, Vermelha P2; "
                    "Escassez Hidrica agrupada em Vermelha P2)",
            "alvo_derivado": "cobranca = 1 se a bandeira prevista != Verde",
            "metrica": METRICA,
            "modelo_escolhido": campeao,
            "hiperparametros": r["params"],
            "f1_macro_validacao": round(r["cv_f1_macro"], 4),
            "f1_macro_teste": round(r["teste"]["f1_macro"], 4),
            "f1_macro_teste_baseline": round(metricas_base["f1_macro"], 4),
            "arquivo_binario": str(caminho_modelo).replace("\\", "/"),
            "treinado_ate": treinado_ate,
        }
        caminho_dicionario_modelo = dados/"dicionario_modelo.json"
        caminho_dicionario_modelo.write_text(json.dumps(colunas, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"dicionario do modelo salvo: {caminho_dicionario_modelo}")
        


if __name__ == "__main__":
    main()
