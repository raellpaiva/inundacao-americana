"""Item 5 (v2) — Pipeline, calibração e probabilidades out-of-fold.

Substitui train_model.py (v1) como treinador do modelo:

- sklearn Pipeline com ColumnTransformer + OneHotEncoder(handle_unknown=
  "ignore") — o app pode prever pontos novos sem refazer get_dummies.
- Dois candidatos (RF e regressão logística) comparados sob a MESMA
  validação espacial do item 1 (StratifiedGroupKFold, 4 folds, OOF) no
  rótulo v2 e com as features físicas do item 4. O melhor em PR-AUC vira
  o modelo final.
- Calibração com CalibratedClassifierCV, método sigmoid (Platt): com ~3%
  de positivos, a isotônica precisaria de muito mais dados para estimar a
  curva sem sobreajustar. A calibração é espacial: o `cv` do
  CalibratedClassifierCV recebe a lista de splits (treino/calibração) do
  StratifiedGroupKFold — o sklearn 1.9 não roteia `groups` para dentro
  dele, então os splits são passados prontos, como índices.
- Cortes de risco pela curva precisão-recall do OOF calibrado:
    alto  = limiar que maximiza o F1 (as chamadas "confiantes");
    médio = maior limiar com recall >= 0,80 (a faixa "atenção" captura
            pelo menos 80% dos positivos).
  Nada de 0,33/0,66 fixos. Garante-se corte_alto >= corte_medio.
- O mapa usa probabilidades OUT-OF-FOLD (nunca prever pontos que estavam
  no treino). Depois da validação, o modelo final é reajustado com todos
  os dados (mesmo pipeline + calibração) e salvo em
  modelo_random_forest.joblib (binário — fica fora do GitHub).

Uso: .venv/bin/python modelo/train_model_v2.py
Saída: tabela_modelagem.csv, mapa_risco.png, modelo_random_forest.joblib,
modelo/resultados_v2.json (item 5) + seção no relatório.
"""
import json
import os
import sys

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_curve
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (CALIBRACAO_CV, CALIBRACAO_METODO, N_SPLITS_ESPACIAL,
                    OUT, RF_PARAMS, TABELA_CSV)
from geo_utils import bloco_espacial, carregar_ancoras
from report_sections import (carregar_resultados, fmt, salvar_resultados,
                             upsert_secao)
from validacao_espacial import bootstrap_ic, metricas

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NUM = ["altitude_m", "declividade_pct", "distancia_rio_m", "hand_m", "twi",
       "acum_fluxo_log_km2", "curvatura_1m", "solo_confianca"]
CAT = ["solo_unidade"]


def construir_pipeline(modelo):
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("sc", StandardScaler())]), NUM),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT),
    ])
    return Pipeline([("pre", pre), ("clf", modelo)])


def splits_espaciais(y, grupos, n_splits):
    """Lista de (idx_treino, idx_teste) do StratifiedGroupKFold — pronta
    para passar como `cv` ao CalibratedClassifierCV."""
    skf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=42)
    dummy_X = np.zeros((len(y), 1))
    return [(tr, te) for tr, te in skf.split(dummy_X, y, grupos)]


def calibrar(base, X, y, grupos, n_inner=CALIBRACAO_CV):
    """Base + calibração sigmoid com CV espacial interna."""
    splits = splits_espaciais(y, grupos, n_inner)
    return CalibratedClassifierCV(base, method=CALIBRACAO_METODO, cv=splits)


def cortes_pr(y_true, y_proba):
    """Cortes a partir da curva precisão-recall (OOF calibrado).

    alto: limiar de F1 máximo. medio: maior limiar com recall >= 0,80.
    """
    prec, rec, thr = precision_recall_curve(y_true, y_proba)
    f1 = 2 * prec * rec / np.maximum(prec + rec, 1e-12)
    i_f1 = int(np.nanargmax(f1[:-1]))  # último ponto não tem limiar
    corte_alto = float(thr[i_f1])
    ok = np.where(rec[:-1] >= 0.80)[0]
    corte_medio = float(thr[ok[-1]]) if len(ok) else float(thr[0])
    if corte_alto < corte_medio:
        corte_alto, corte_medio = corte_medio, corte_alto
    return {"corte_alto": round(corte_alto, 3),
            "corte_medio": round(corte_medio, 3),
            "precisao_no_corte_alto": round(float(prec[i_f1]), 3),
            "recall_no_corte_alto": round(float(rec[i_f1]), 3),
            "f1_max_oof": round(float(f1[i_f1]), 3)}


def main():
    df = pd.read_csv(TABELA_CSV)
    y = df["alagou_v2"].values
    blocos = bloco_espacial(df["latitude"].values, df["longitude"].values)
    X = df[NUM + CAT]
    print(f"pontos: {len(df)} | positivos v2: {int(y.sum())} ({100*y.mean():.1f}%)")

    candidatos = {
        "random_forest": RandomForestClassifier(**RF_PARAMS),
        "regressao_logistica": LogisticRegression(C=1.0, class_weight="balanced",
                                                  max_iter=2000, random_state=42),
    }
    oof_por_modelo, res_por_modelo = {}, {}
    outer = splits_espaciais(y, blocos, N_SPLITS_ESPACIAL)
    for nome, base in candidatos.items():
        oof = np.full(len(y), np.nan)
        for tr, te in outer:
            cal = calibrar(construir_pipeline(base), X.iloc[tr], y[tr],
                           blocos[tr])
            cal.fit(X.iloc[tr], y[tr])
            oof[te] = cal.predict_proba(X.iloc[te])[:, 1]
        oof_por_modelo[nome] = oof
        m = metricas(y, oof)
        m.update(bootstrap_ic(y, oof))
        res_por_modelo[nome] = m
        print(f"{nome} OOF calibrado: PR-AUC {m['pr_auc']:.3f} "
              f"(IC {m['pr_auc_ic95']}) | ROC-AUC {m['roc_auc']:.3f} | "
              f"P {m['precisao']:.3f} R {m['recall']:.3f} F1 {m['f1']:.3f}")

    melhor = max(res_por_modelo, key=lambda k: res_por_modelo[k]["pr_auc"])
    print("modelo final escolhido (maior PR-AUC OOF):", melhor)
    oof = oof_por_modelo[melhor]
    m_final = res_por_modelo[melhor]

    cortes = cortes_pr(y, oof)
    print("cortes PR:", cortes)
    # risco calculado a partir da probabilidade ARREDONDADA (a que fica na
    # tabela), para tabela e relatório serem auto-consistentes: um ponto
    # com prob real 0,0466 e corte 0,047 não pode aparecer como "medio"
    # por causa do arredondamento.
    oof_r = np.round(oof, 3)
    risco = np.where(oof_r >= cortes["corte_alto"], "alto",
                     np.where(oof_r >= cortes["corte_medio"], "medio", "baixo"))
    dist_risco = {c: int((risco == c).sum()) for c in ("alto", "medio", "baixo")}
    print("risco OOF:", dist_risco)

    # --- modelo final com todos os dados ---
    base_final = (RandomForestClassifier(**RF_PARAMS) if melhor == "random_forest"
                  else LogisticRegression(C=1.0, class_weight="balanced",
                                          max_iter=2000, random_state=42))
    final = calibrar(construir_pipeline(base_final), X, y, blocos)
    final.fit(X, y)
    joblib.dump(final, os.path.join(OUT, "modelo_random_forest.joblib"))
    print("modelo final salvo (joblib — binário, fora do GitHub)")

    # --- tabela: prob OOF + risco dos novos cortes (uma única escrita) ---
    df["prob_inundacao"] = oof_r
    df["risco"] = risco
    df.to_csv(TABELA_CSV, index=False, encoding="utf-8")
    print("tabela atualizada (prob OOF + risco v2)")

    # --- mapa ---
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "expansao", "geometrias_osm.json"), encoding="utf-8") as f:
        geo = json.load(f)
    cores = {"baixo": "#2ca02c", "medio": "#ffbf00", "alto": "#d62728"}
    fig, ax = plt.subplots(figsize=(11, 9))
    for classe in ["baixo", "medio", "alto"]:
        sub = df[df["risco"] == classe]
        ax.scatter(sub["longitude"], sub["latitude"], s=14, c=cores[classe],
                   label=f"risco {classe} (n={len(sub)})", alpha=0.85, edgecolors="none")
    for linha in geo["rios"].get("Ribeirão do Quilombo", []):
        xs = [c[1] for c in linha]
        ys = [c[0] for c in linha]
        ax.plot(xs, ys, c="#1f77b4", lw=1.6, label="Ribeirão Quilombo (traçado OSM)")
    ancoras = carregar_ancoras()
    ax.scatter([lon for _, (lat, lon) in ancoras.items()],
               [lat for _, (lat, lon) in ancoras.items()],
               marker="x", s=70, c="black", linewidths=1.4,
               label="Local de alagamento conhecido (âncora)")
    ax.set_title("Mapa de suscetibilidade a inundação — Americana-SP "
                 f"(modelo v2, {melhor.replace('_', ' ')}, prob. out-of-fold)",
                 fontsize=13, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="box")
    ax.legend(loc="best", fontsize=9, framealpha=0.95)
    ax.grid(True, alpha=0.25)
    fig.text(0.01, 0.01,
             "Fonte dos dados: SRTM/Terrarium (relevo), OpenStreetMap (rios, ruas e âncoras), "
             "IBGE BDIA (solos), CHIRPS (chuva). Rótulo v2 por geometria (250 m de ruas/rio) — "
             "ver modelo_relatorio.md. Não usar para decisões.",
             fontsize=7.5, ha="left", va="bottom", wrap=True)
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(os.path.join(OUT, "mapa_risco.png"), dpi=150)
    print("mapa salvo")

    res = carregar_resultados()
    res["itens"]["5_pipeline_calibracao"] = {
        "descricao": "Pipeline ColumnTransformer+OneHotEncoder, calibração sigmoid com CV espacial, cortes pela curva PR, OOF espacial",
        "modelo_final": melhor,
        "comparacao_oof_calibrado": res_por_modelo,
        "cortes": cortes,
        "distribuicao_risco_oof": dist_risco,
        "n_positivos_v2": int(y.sum()),
        "calibracao": {"metodo": CALIBRACAO_METODO, "cv_interno": CALIBRACAO_CV,
                       "nota": "cv espacial via lista de splits; sklearn 1.9 não roteia groups p/ dentro do CalibratedClassifierCV"},
    }
    salvar_resultados(res)

    comp = res_por_modelo
    corpo = f"""**O que mudou:** `pd.get_dummies` foi trocado por um sklearn **Pipeline**
(ColumnTransformer + OneHotEncoder(handle_unknown="ignore")) — o app pode
prever pontos novos sem refazer o one-hot manualmente. As probabilidades
foram **calibradas** com CalibratedClassifierCV, método **sigmoid** (Platt):
com só {100*y.mean():.1f}% de positivos, a isotônica precisaria de muito mais
dados para estimar a curva sem sobreajustar. A calibração é espacial (os
splits internos respeitam os blocos — passados como lista de índices, porque
o sklearn 1.9 não roteia `groups` para dentro do CalibratedClassifierCV).

**Comparação OOF calibrada (validação espacial, rótulo v2, {int(y.sum())} positivos):**

| Modelo | PR-AUC (IC 95%) | ROC-AUC | Precisão | Recall | F1 |
|---|---|---|---|---|---|
| Random Forest | {fmt(comp['random_forest']['pr_auc'])} ({comp['random_forest']['pr_auc_ic95'][0]:.3f}–{comp['random_forest']['pr_auc_ic95'][1]:.3f}) | {fmt(comp['random_forest']['roc_auc'])} | {fmt(comp['random_forest']['precisao'])} | {fmt(comp['random_forest']['recall'])} | {fmt(comp['random_forest']['f1'])} |
| Regressão logística | {fmt(comp['regressao_logistica']['pr_auc'])} ({comp['regressao_logistica']['pr_auc_ic95'][0]:.3f}–{comp['regressao_logistica']['pr_auc_ic95'][1]:.3f}) | {fmt(comp['regressao_logistica']['roc_auc'])} | {fmt(comp['regressao_logistica']['precisao'])} | {fmt(comp['regressao_logistica']['recall'])} | {fmt(comp['regressao_logistica']['f1'])} |

Modelo final: **{melhor.replace('_', ' ')}** (maior PR-AUC OOF), reajustado com
todos os dados após a validação. Nota: precisão/recall/F1 na tabela usam o
limiar de referência 0,5 — a regressão logística marca 0,000 ali porque a
calibração comprime as probabilidades (prevalência de 3%): quase nenhum ponto
passa de 0,5 depois de calibrado. Isso não significa que o modelo não separa
as classes (PR-AUC {fmt(comp['regressao_logistica']['pr_auc'])}); só mostra que
0,5 não é o ponto de operação de um modelo calibrado com tão poucos positivos
— por isso os cortes vêm da curva PR, abaixo.

**Cortes de risco (curva precisão-recall do OOF calibrado — nada de 0,33/0,66
fixos):** alto ≥ **{cortes['corte_alto']}** (limiar de F1 máximo:
precisão {cortes['precisao_no_corte_alto']}, recall {cortes['recall_no_corte_alto']},
F1 {cortes['f1_max_oof']}); médio ≥ **{cortes['corte_medio']}** (maior limiar com
recall ≥ 0,80 — a faixa de atenção captura pelo menos 80% dos positivos).
Distribuição (probabilidades out-of-fold): alto **{dist_risco['alto']}**, médio
**{dist_risco['medio']}**, baixo **{dist_risco['baixo']}** pontos. Os cortes são
baixos em valor absoluto (0,178 e 0,047) porque as probabilidades calibradas
são comprimidas pela prevalência de 3% — o que importa é a ordem, não o
número: "alto" são os 45 pontos com maior probabilidade calibrada.

**Mapa:** `prob_inundacao` na tabela agora é a probabilidade **out-of-fold**
(o ponto nunca estava no treino quando foi previsto) e `risco` usa os novos
cortes. O arquivo do modelo final (`modelo_random_forest.joblib`) é binário e
não vai para o GitHub; o mapa (`mapa_risco.png`) também não.
"""
    upsert_secao("ITEM5", "Pipeline, calibração e probabilidades out-of-fold (v2 — item 5)", corpo)
    print("resultados salvos; seção escrita no relatório.")


if __name__ == "__main__":
    main()
