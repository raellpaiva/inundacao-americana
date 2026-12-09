"""Item 1 (v2) — Validação espacial do modelo.

Substitui o split aleatório e o KFold com shuffle da v1 por:

1. GroupKFold espacial (StratifiedGroupKFold): a grade é dividida em 20
   blocos (4 faixas de latitude x 5 de longitude, ~60 pontos cada) e os
   folds mantêm blocos inteiros no treino ou no teste, distribuindo os
   positivos entre os folds. Pontos vizinhos nunca ficam dos dois
   lados do corte — a v1, com split aleatório, media em grande parte a
   capacidade de interpolar vizinhos próximos, não de generalizar para
   uma região nova da cidade.
2. Leave-one-âncora-out (LOAO): para cada uma das 14 âncoras, o teste são
   TODOS os pontos cuja âncora mais próxima é ela (a célula de Voronoi da
   âncora); o treino é o resto. Mede a generalização para um local de
   alagamento novo. (Só os pontos a até 800 m de uma âncora não serviriam:
   são exatamente os 61 positivos — o teste não teria negativos e
   precisão/recall seriam indefinidos.)
3. Leave-one-event-out (LOEO): para cada evento com âncoras mapeadas, o
   teste são os pontos cuja âncora mais próxima está entre as citadas
   naquele evento. Âncoras são compartilhadas entre eventos, então os
   folds se sobrepõem — documentado no relatório.

Métrica principal: PR-AUC (average precision), porque só ~5% dos pontos
são positivos — a ROC-AUC é otimista com classes tão desbalanceadas.
Intervalos de confiança por bootstrap (2.000 reamostragens do OOF).

Uso: .venv/bin/python modelo/validacao_espacial.py
Saída: modelo/resultados_v2.json (seção "validacao_espacial") + seção no
modelo_relatorio.md. Não altera a tabela nem o modelo treinado.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (LIMIAR_OPERACIONAL, N_BOOTSTRAP, N_SPLITS_ESPACIAL,
                    RAIO_ANCORA_M_V1, RF_PARAMS, TABELA_CSV)
from geo_utils import (bloco_espacial, carregar_ancoras, carregar_eventos,
                       distancia_rio_v1, mapear_ancoras_para_eventos)
from report_sections import (carregar_resultados, fmt, fmt_ic,
                             salvar_resultados, upsert_secao)

RNG = np.random.default_rng(42)


def metricas(y_true, y_proba, limiar=LIMIAR_OPERACIONAL):
    y_true = np.asarray(y_true)
    y_proba = np.asarray(y_proba)
    if len(y_true) == 0:
        return {"n": 0, "n_positivos": 0, "roc_auc": None, "pr_auc": None,
                "precisao": None, "recall": None, "f1": None, "limiar": limiar}
    y_pred = (y_proba >= limiar).astype(int)
    out = {
        "n": int(len(y_true)),
        "n_positivos": int(y_true.sum()),
        "roc_auc": None,
        "pr_auc": None,
        "precisao": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "limiar": limiar,
    }
    if len(np.unique(y_true)) == 2:
        out["roc_auc"] = float(roc_auc_score(y_true, y_proba))
        out["pr_auc"] = float(average_precision_score(y_true, y_proba))
    return out


def bootstrap_ic(y_true, y_proba, n_boot=N_BOOTSTRAP):
    """IC 95% por bootstrap (percentis 2,5/97,5) para ROC-AUC e PR-AUC."""
    y_true = np.asarray(y_true)
    y_proba = np.asarray(y_proba)
    n = len(y_true)
    rocs, prs = [], []
    for _ in range(n_boot):
        idx = RNG.integers(0, n, n)
        yt, yp = y_true[idx], y_proba[idx]
        if len(np.unique(yt)) < 2:
            continue
        rocs.append(roc_auc_score(yt, yp))
        prs.append(average_precision_score(yt, yp))
    def ic(v):
        v = np.asarray(v)
        return [round(float(np.percentile(v, 2.5)), 3),
                round(float(np.percentile(v, 97.5)), 3)]
    return {"roc_auc_ic95": ic(rocs), "pr_auc_ic95": ic(prs),
            "n_boot_efetivo": int(len(rocs))}


def features_v1(df):
    """Features da v1, sem a variável circular distancia_ancora_m.
    A distância ao rio é a da v1 (1 ponto por rio, coluna
    distancia_rio_v1_m, preservada pelo item 4); se ela não existir (tabela
    anterior ao item 4), usa distancia_rio_m."""
    tmp = df[["altitude_m", "declividade_pct", "solo_unidade"]].copy()
    tmp["distancia_rio_m"] = distancia_rio_v1(df).values
    return pd.get_dummies(
        tmp[["altitude_m", "declividade_pct", "distancia_rio_m", "solo_unidade"]],
        columns=["solo_unidade"], dtype=float)


def oof_groupkfold(X, y, groups):
    """Probabilidades out-of-fold com GroupKFold espacial."""
    oof = np.full(len(y), np.nan)
    por_fold = []
    # StratifiedGroupKFold: blocos inteiros nunca se dividem, E os positivos
    # são distribuídos entre os folds. O GroupKFold puro deixava 3 dos 5
    # folds sem nenhum positivo no teste (os alagamentos se concentram no
    # centro da cidade), o que inviabilizava as métricas por fold.
    gkf = StratifiedGroupKFold(n_splits=N_SPLITS_ESPACIAL, shuffle=True,
                               random_state=42)
    for k, (tr, te) in enumerate(gkf.split(X, y, groups)):
        clf = RandomForestClassifier(**RF_PARAMS)
        clf.fit(X.iloc[tr], y[tr])
        oof[te] = clf.predict_proba(X.iloc[te])[:, 1]
        por_fold.append({"fold": k, "n_teste": int(len(te)),
                         "n_positivos_teste": int(y[te].sum()),
                         **{kk: vv for kk, vv in metricas(y[te], oof[te]).items()
                            if kk in ("roc_auc", "pr_auc", "precisao", "recall", "f1")}})
    return oof, por_fold


def oof_leave_out(X, y, mascaras_teste):
    """OOF genérico: `mascaras_teste` é a lista de máscaras booleanas (teste)
    de cada fold. Pontos nunca testados ficam com NaN (cobertura parcial,
    documentada — é o caso do LOAO/LOEO)."""
    oof = np.full(len(y), np.nan)
    por_fold = []
    for k, mask in enumerate(mascaras_teste):
        te = np.where(mask)[0]
        tr = np.where(~mask)[0]
        if len(te) == 0 or len(np.unique(y[tr])) < 2 or len(np.unique(y[te])) < 2:
            por_fold.append({"fold": k, "n_teste": int(len(te)),
                             "n_positivos_teste": int(y[te].sum()) if len(te) else 0,
                             "observacao": "fold sem as duas classes no teste ou no treino; sem métricas"})
            continue
        clf = RandomForestClassifier(**RF_PARAMS)
        clf.fit(X.iloc[tr], y[tr])
        oof[te] = clf.predict_proba(X.iloc[te])[:, 1]
        por_fold.append({"fold": k, "n_teste": int(len(te)),
                         "n_positivos_teste": int(y[te].sum()),
                         **{kk: vv for kk, vv in metricas(y[te], oof[te]).items()
                            if kk in ("roc_auc", "pr_auc", "precisao", "recall", "f1")}})
    return oof, por_fold


def main():
    df = pd.read_csv(TABELA_CSV)
    y = df["alagou"].values
    X = features_v1(df)
    print(f"pontos: {len(df)} | positivos v1: {int(y.sum())} ({100*y.mean():.1f}%)")

    # --- 1. GroupKFold espacial por blocos ---
    blocos = bloco_espacial(df["latitude"].values, df["longitude"].values)
    print("pontos por bloco:", pd.Series(blocos).value_counts().sort_index().tolist())
    oof_esp, folds_esp = oof_groupkfold(X, y, blocos)
    m_esp = metricas(y, oof_esp)
    m_esp.update(bootstrap_ic(y, oof_esp))
    m_esp["por_fold"] = folds_esp
    m_esp["n_blocos"] = int(len(np.unique(blocos)))
    print("GroupKFold espacial OOF:", {k: round(v, 3) for k, v in m_esp.items()
                                        if isinstance(v, float)})

    # --- 2. Leave-one-âncora-out ---
    ancoras = carregar_ancoras()
    # ancora_mais_proxima guarda o nome curto (antes da primeira vírgula)
    nomes = [n.split(",")[0] for n in ancoras.keys()]
    mascaras = []
    for nome in nomes:
        m = (df["ancora_mais_proxima"] == nome)
        mascaras.append(m.values)
    oof_loao, folds_loao = oof_leave_out(X, y, mascaras)
    cob = ~np.isnan(oof_loao)
    m_loao = metricas(y[cob], oof_loao[cob])
    m_loao.update(bootstrap_ic(y[cob], oof_loao[cob]))
    m_loao["por_fold"] = [{**f, "ancora": nomes[f["fold"]]} for f in folds_loao]
    m_loao["cobertura_pontos"] = int(cob.sum())
    m_loao["cobertura_positivos"] = int(y[cob].sum())
    print(f"LOAO: cobertura {cob.sum()} pontos, {int(y[cob].sum())} positivos |",
          {k: round(v, 3) for k, v in m_loao.items() if isinstance(v, float)})

    # --- 3. Leave-one-event-out ---
    eventos = carregar_eventos()
    mapa = mapear_ancoras_para_eventos(ancoras, eventos)
    mascaras_ev, ids_ev = [], []
    sem_ancora = []
    for ev in eventos:
        ans = mapa.get(ev["evento_id"], [])
        if not ans:
            sem_ancora.append(ev["evento_id"])
            continue
        m = df["ancora_mais_proxima"].isin(ans)
        mascaras_ev.append(m.values)
        ids_ev.append(ev["evento_id"])
    oof_loeo, folds_loeo = oof_leave_out(X, y, mascaras_ev)
    cob_e = ~np.isnan(oof_loeo)
    m_loeo = metricas(y[cob_e], oof_loeo[cob_e]) if cob_e.sum() else {}
    if cob_e.sum():
        m_loeo.update(bootstrap_ic(y[cob_e], oof_loeo[cob_e]))
    m_loeo["por_fold"] = [{**f, "evento": ids_ev[f["fold"]]} for f in folds_loeo]
    m_loeo["cobertura_pontos"] = int(cob_e.sum())
    m_loeo["cobertura_positivos"] = int(y[cob_e].sum())
    m_loeo["eventos_sem_ancora_mapeada"] = sem_ancora
    m_loeo["eventos_avaliados"] = ids_ev
    print(f"LOEO: {len(ids_ev)} eventos avaliados, sem âncora: {sem_ancora} | cobertura {cob_e.sum()} pts")

    res = carregar_resultados()
    res["itens"]["1_validacao_espacial"] = {
        "descricao": "GroupKFold espacial (20 blocos), leave-one-âncora-out e leave-one-event-out; rótulo v1; features v1; limiar 0,5",
        "groupkfold_espacial": m_esp,
        "leave_one_ancora_out": m_loao,
        "leave_one_event_out": m_loeo,
        "comparacao_v1_teste_aleatorio": {
            "acuracia": 0.950, "precisao": 0.500, "recall": 0.733,
            "f1": 0.595, "roc_auc": 0.975,
            "nota": "valores da v1 (split aleatório 25%); não comparáveis diretamente com OOF espacial — o split aleatório infla as métricas porque pontos vizinhos ficam dos dois lados do corte",
        },
    }
    salvar_resultados(res)

    corpo = f"""**O que mudou:** o split aleatório (25%) e o KFold com shuffle da v1 foram
substituídos por validação espacial. A grade foi dividida em **{m_esp['n_blocos']} blocos**
(4 faixas de latitude × 5 de longitude, ~60 pontos cada) e o StratifiedGroupKFold
(4 folds) mantém blocos inteiros no treino ou no teste — pontos vizinhos nunca ficam
dos dois lados do corte — e distribui os positivos entre os folds (o GroupKFold
puro deixava 3 dos 5 folds sem nenhum positivo no teste, porque os alagamentos se
concentram no centro da cidade). A métrica principal passa a ser a **PR-AUC**, porque só
{100*y.mean():.1f}% dos pontos são positivos e a ROC-AUC é otimista nesse caso.
Intervalos de confiança por bootstrap (2.000 reamostragens das previsões
out-of-fold). Rótulo e features ainda são os da v1; o limiar de referência é 0,5.

**GroupKFold espacial estratificado, 4 folds (OOF, {m_esp['n']} pontos, {m_esp['n_positivos']} positivos):**
PR-AUC {fmt_ic(m_esp['pr_auc'], m_esp['pr_auc_ic95'])}; ROC-AUC
{fmt_ic(m_esp['roc_auc'], m_esp['roc_auc_ic95'])}; precisão {fmt(m_esp['precisao'])};
recall {fmt(m_esp['recall'])}; F1 {fmt(m_esp['f1'])}.
Na v1, o teste aleatório dava ROC-AUC 0,975 e F1 0,595 — esses números estavam
inflados pelo vazamento espacial (vizinhos no treino e no teste) e **não** são
comparáveis com o OOF espacial. A queda é esperada e correta: o modelo
generaliza pior para regiões novas da cidade do que para vizinhos de pontos
já vistos.

**Leave-one-âncora-out ({len(nomes)} âncoras; cobertura de {m_loao['cobertura_pontos']} pontos,
{m_loao['cobertura_positivos']} positivos):** PR-AUC {fmt(m_loao['pr_auc'])};
ROC-AUC {fmt(m_loao['roc_auc'])}; precisão {fmt(m_loao['precisao'])}; recall
{fmt(m_loao['recall'])}; F1 {fmt(m_loao['f1'])}. Cada fold testa a célula de Voronoi
de uma âncora (todos os pontos cuja âncora mais próxima é ela) — é o teste mais
duro: o modelo precisa prever alagamento num local que nunca viu, sem nenhum
vizinho positivo no treino próximo dali. Seis pontos positivos não entram na
avaliação LOAO: são as células inteiras de Rua Anhanguera (1 ponto), Mercado
Municipal (2) e Rua Diogo de Faria (3), que só têm positivos no teste — sem
negativos, precisão/recall não se definem nesses folds.

**Leave-one-event-out ({len(ids_ev)} eventos avaliados):** PR-AUC {fmt(m_loeo.get('pr_auc'))};
ROC-AUC {fmt(m_loeo.get('roc_auc'))}; precisão {fmt(m_loeo.get('precisao'))}; recall
{fmt(m_loeo.get('recall'))}; F1 {fmt(m_loeo.get('f1'))}. Cobertura de
{m_loeo['cobertura_pontos']} pontos ({m_loeo['cobertura_positivos']} positivos).
Eventos sem âncora mapeada (sem local detalhado nas fontes) e fora da avaliação:
{', '.join(sem_ancora) if sem_ancora else 'nenhum'}.
"""
    upsert_secao("ITEM1", "Validação espacial (v2 — item 1)", corpo)
    print("resultados salvos em modelo/resultados_v2.json; seção escrita no relatório.")


if __name__ == "__main__":
    main()
