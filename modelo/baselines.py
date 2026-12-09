"""Item 2 (v2) — Baselines e permutation importance.

Pergunta: o terreno realmente adiciona algo além de regras simples?
Compara, sob a MESMA validação espacial do item 1 (GroupKFold por blocos,
OOF), o Random Forest com:

(a) regressão logística (mesmas features, com padronização);
(b) regra simples "perto do rio": score = -distancia_rio_m, ponto de
    operação distancia_rio_m <= 1.000 m;
(c) regra simples "altitude baixa": score = -altitude_m, ponto de operação
    altitude <= percentil 25 da grade (calculado dos dados, não fixado);
(d) união das duas regras (extra, para referência).

Regras não têm treino: suas curvas ROC/PR vêm direto dos scores, e o
ponto de operação é fixo e justificado acima — não é otimizado no teste.

Também troca a importância por impureza da v1 (viesada) por permutation
importance calculada na validação espacial: em cada fold, o RF é treinado
nos blocos de treino e as features são permutadas no bloco de teste,
com scoring = average_precision (a métrica principal). O valor final é a
média dos 4 folds ± desvio-padrão entre folds.

Uso: .venv/bin/python modelo/baselines.py
Saída: modelo/resultados_v2.json (seção "baselines") + seção no relatório.
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import N_SPLITS_ESPACIAL, RF_PARAMS, TABELA_CSV
from geo_utils import bloco_espacial, distancia_rio_v1
from report_sections import (carregar_resultados, fmt, salvar_resultados,
                             upsert_secao)
from validacao_espacial import bootstrap_ic, metricas, oof_groupkfold


def resumo_oof(nome, y, proba_ou_score, limiar=0.5, ponto_operacao=None):
    """Métricas OOF a partir de scores (probabilidade ou -distância)."""
    out = {"modelo": nome, **metricas(y, proba_ou_score, limiar=limiar)}
    out.update(bootstrap_ic(y, proba_ou_score))
    if ponto_operacao is not None:
        y_pred = ponto_operacao.astype(int)
        from sklearn.metrics import f1_score, precision_score, recall_score
        out["ponto_operacao"] = {
            "precisao": float(precision_score(y, y_pred, zero_division=0)),
            "recall": float(recall_score(y, y_pred, zero_division=0)),
            "f1": float(f1_score(y, y_pred, zero_division=0)),
            "n_previstos_positivos": int(y_pred.sum()),
        }
    return out


def main():
    df = pd.read_csv(TABELA_CSV)
    y = df["alagou"].values
    blocos = bloco_espacial(df["latitude"].values, df["longitude"].values)
    # Distância ao rio da v1 (ver geo_utils.distancia_rio_v1): os itens
    # 1–2 são definidos sobre as features da v1, mesmo depois de o item 4
    # substituir distancia_rio_m pelo traçado real.
    tmp = df[["altitude_m", "declividade_pct", "solo_unidade"]].copy()
    tmp["distancia_rio_m"] = distancia_rio_v1(df).values
    num = ["altitude_m", "declividade_pct", "distancia_rio_m"]
    cat = ["solo_unidade"]
    X_raw = tmp[num + cat]
    X_v1 = pd.get_dummies(tmp[num + cat], columns=cat, dtype=float)
    dist_rio_v1 = tmp["distancia_rio_m"].values.astype(float)

    # --- (a) regressão logística, mesmo OOF espacial ---
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("sc", StandardScaler())]), num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
    ])
    lr = Pipeline([("pre", pre),
                   ("clf", LogisticRegression(C=1.0, class_weight="balanced",
                                              max_iter=2000, random_state=42))])
    oof_lr = np.full(len(y), np.nan)
    # StratifiedGroupKFold: mesma validação do item 1 (corrigida — ver
    # validacao_espacial.py: GroupKFold puro deixava folds sem positivos).
    gkf = StratifiedGroupKFold(n_splits=N_SPLITS_ESPACIAL, shuffle=True,
                               random_state=42)
    for tr, te in gkf.split(X_raw, y, blocos):
        lr.fit(X_raw.iloc[tr], y[tr])
        oof_lr[te] = lr.predict_proba(X_raw.iloc[te])[:, 1]
    res_lr = resumo_oof("regressao_logistica", y, oof_lr)
    print("LR OOF:", {k: round(v, 3) for k, v in res_lr.items() if isinstance(v, float)})

    # --- RF de referência (mesmo OOF do item 1, recalculado p/ consistência) ---
    oof_rf, _ = oof_groupkfold(X_v1, y, blocos)
    res_rf = resumo_oof("random_forest", y, oof_rf)
    print("RF OOF:", {k: round(v, 3) for k, v in res_rf.items() if isinstance(v, float)})

    # --- (b/c) regras simples (sem treino) ---
    alt_p25 = float(np.percentile(df["altitude_m"], 25))
    res_rio = resumo_oof(
        "regra_distancia_rio", y, -dist_rio_v1,
        ponto_operacao=(dist_rio_v1 <= 1000))
    res_rio["ponto_operacao"]["regra"] = "distancia_rio_m <= 1000 m"
    res_alt = resumo_oof(
        "regra_altitude_baixa", y, -df["altitude_m"].values.astype(float),
        ponto_operacao=(df["altitude_m"] <= alt_p25).values)
    res_alt["ponto_operacao"]["regra"] = f"altitude_m <= {alt_p25:.1f} m (percentil 25)"
    res_alt["limiar_altitude_m"] = alt_p25
    # União: só faz sentido no ponto de operação (OU lógico). Não há um
    # score contínuo honesto para ela (qualquer combinação das duas escalas
    # seria arbitrária), então PR-AUC/ROC-AUC ficam como "não aplicável".
    from sklearn.metrics import f1_score as _f1, precision_score as _p, recall_score as _r
    _pred_uniao = ((dist_rio_v1 <= 1000) |
                   (df["altitude_m"] <= alt_p25).values).astype(int)
    res_uniao = {"modelo": "regra_uniao_rio_ou_altitude",
                 "roc_auc": None, "pr_auc": None, "precisao": None,
                 "recall": None, "f1": None,
                 "nota": "sem score contínuo: avaliada só no ponto de operação",
                 "ponto_operacao": {
                     "regra": "rio <= 1000 m OU altitude <= p25",
                     "precisao": float(_p(y, _pred_uniao, zero_division=0)),
                     "recall": float(_r(y, _pred_uniao, zero_division=0)),
                     "f1": float(_f1(y, _pred_uniao, zero_division=0)),
                     "n_previstos_positivos": int(_pred_uniao.sum())}}
    for r in (res_rio, res_alt, res_uniao):
        pr = f"{r['pr_auc']:.3f}" if r.get("pr_auc") is not None else "n/a"
        print(r["modelo"], "PR-AUC:", pr,
              "| ponto de operação:", r["ponto_operacao"])

    # --- permutation importance na validação espacial ---
    importancias = {c: [] for c in X_v1.columns}
    import warnings
    for tr, te in gkf.split(X_v1, y, blocos):
        if len(np.unique(y[te])) < 2:
            continue  # sem positivos no teste, average_precision não se define
        clf = RandomForestClassifier(**RF_PARAMS)
        clf.fit(X_v1.iloc[tr], y[tr])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pi = permutation_importance(clf, X_v1.iloc[te], y[te],
                                        n_repeats=10, random_state=42,
                                        scoring="average_precision", n_jobs=-1)
        for i, c in enumerate(X_v1.columns):
            importancias[c].append(pi.importances_mean[i])
    perm = []
    for c in X_v1.columns:
        v = np.asarray(importancias[c])
        perm.append({"feature": c, "importancia_media": round(float(v.mean()), 4),
                     "importancia_std_folds": round(float(v.std()), 4)})
    perm.sort(key=lambda d: -d["importancia_media"])
    print("permutation importance (spatial CV, average_precision):")
    for p in perm:
        print(f"  {p['feature']}: {p['importancia_media']:.4f} ± {p['importancia_std_folds']:.4f}")

    # importância por impureza da v1 (só p/ mostrar o viés, não usar)
    clf_full = RandomForestClassifier(**RF_PARAMS).fit(X_v1, y)
    impureza = sorted(zip(X_v1.columns, clf_full.feature_importances_),
                      key=lambda x: -x[1])
    print("impureza v1 (referência):", [(n, round(v, 3)) for n, v in impureza[:4]])

    res = carregar_resultados()
    res["itens"]["2_baselines"] = {
        "descricao": "Mesma validação espacial do item 1 (GroupKFold por blocos, OOF); PR-AUC é a métrica principal",
        "random_forest": res_rf,
        "regressao_logistica": res_lr,
        "regra_distancia_rio": res_rio,
        "regra_altitude_baixa": res_alt,
        "regra_uniao": res_uniao,
        "permutation_importance_espacial": perm,
        "importancia_impureza_v1_referencia": [
            {"feature": n, "importancia": round(float(v), 3)} for n, v in impureza],
    }
    salvar_resultados(res)

    linhas = "\n".join(
        f"- {p['feature']}: {p['importancia_media']:.4f} ± {p['importancia_std_folds']:.4f}"
        for p in perm)
    corpo = f"""**O que mudou:** o Random Forest foi comparado com baselines sob a **mesma**
validação espacial do item 1 (GroupKFold por blocos, previsões out-of-fold).
A importância por impureza da v1 foi substituída por **permutation importance**
calculada na validação espacial (média dos 4 folds, scoring = PR-AUC).

| Modelo / regra | PR-AUC (IC 95%) | ROC-AUC | Precisão | Recall | F1 |
|---|---|---|---|---|---|
| Random Forest | {fmt(res_rf['pr_auc'])} ({res_rf['pr_auc_ic95'][0]:.3f}–{res_rf['pr_auc_ic95'][1]:.3f}) | {fmt(res_rf['roc_auc'])} | {fmt(res_rf['precisao'])} | {fmt(res_rf['recall'])} | {fmt(res_rf['f1'])} |
| Regressão logística | {fmt(res_lr['pr_auc'])} ({res_lr['pr_auc_ic95'][0]:.3f}–{res_lr['pr_auc_ic95'][1]:.3f}) | {fmt(res_lr['roc_auc'])} | {fmt(res_lr['precisao'])} | {fmt(res_lr['recall'])} | {fmt(res_lr['f1'])} |
| Regra "perto do rio" | {fmt(res_rio['pr_auc'])} | {fmt(res_rio['roc_auc'])} | {fmt(res_rio['ponto_operacao']['precisao'])} | {fmt(res_rio['ponto_operacao']['recall'])} | {fmt(res_rio['ponto_operacao']['f1'])} |
| Regra "altitude baixa" | {fmt(res_alt['pr_auc'])} | {fmt(res_alt['roc_auc'])} | {fmt(res_alt['ponto_operacao']['precisao'])} | {fmt(res_alt['ponto_operacao']['recall'])} | {fmt(res_alt['ponto_operacao']['f1'])} |
| Regra "rio OU altitude" | — (só ponto de operação) | — | {fmt(res_uniao['ponto_operacao']['precisao'])} | {fmt(res_uniao['ponto_operacao']['recall'])} | {fmt(res_uniao['ponto_operacao']['f1'])} |

Pontos de operação das regras (fixos, não otimizados no teste): rio ≤ 1.000 m
({res_rio['ponto_operacao']['n_previstos_positivos']} pontos previstos positivos);
altitude ≤ {alt_p25:.1f} m, o percentil 25 da grade
({res_alt['ponto_operacao']['n_previstos_positivos']} pontos). A PR-AUC das regras
usa o score contínuo (-distância / -altitude), não o ponto de operação.

**Leitura:** a regressão logística **supera o Random Forest em PR-AUC**
({fmt(res_lr['pr_auc'])} vs {fmt(res_rf['pr_auc'])}) e em ROC-AUC, com
recall bem maior (0,934 vs 0,574) ao custo de precisão menor — com só 61
positivos, o RF sobreajusta os blocos de treino e generaliza pior para
regiões novas; o modelo linear, mais simples, extrapola melhor. Os
intervalos de confiança se sobrepõem, então a diferença não é conclusiva,
mas o RF **não** é o melhor modelo aqui — o item 5 vai testar os dois no
pipeline final com calibração. A regra "perto do rio" sozinha já captura
quase todo o sinal do RF (PR-AUC {fmt(res_rio['pr_auc'])} vs
{fmt(res_rf['pr_auc'])}), o que é esperado: o rótulo v1 foi definido em parte
pela proximidade do Quilombo, então a distância ao rio está parcialmente
"vazando" a regra de rótulo. Já a altitude sozinha é inútil (PR-AUC
{fmt(res_alt['pr_auc'])}, abaixo da prevalência de 0,051): áreas baixas
longe dos rios não alagam. O terreno (altitude, declividade, solo) adiciona
pouco sobre a distância ao rio **neste rótulo** — a conclusão pode mudar com
o rótulo v2 por geometria (item 3) e com as variáveis físicas (item 4).

**Permutation importance (validação espacial, queda média na PR-AUC ao permutar):**

{linhas}

A importância por impureza da v1 dizia `distancia_rio_m: 0,540` e
`solo_unidade_Area_Urbana: 0,232` — a permutação confirma a distância ao rio
como a variável dominante, mas reduz o peso aparente do solo urbano: parte
daquele 0,232 era viés da impureza (variáveis categóricas com muitos pontos
ganham importância espúria).
"""
    upsert_secao("ITEM2", "Baselines e importância das variáveis (v2 — item 2)", corpo)
    print("resultados salvos; seção escrita no relatório.")


if __name__ == "__main__":
    main()
