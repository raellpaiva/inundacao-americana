"""Primeira versão do modelo de previsão de suscetibilidade a inundação em
Americana-SP (Random Forest, scikit-learn).

O que o script faz:
  1. Monta a tabela de modelagem (tabela_modelagem.csv): 1 linha por ponto da
     grade fina (1.200 pontos) com altitude, declividade, distância ao rio,
     classe de solo e métricas de chuva do CHIRPS.
  2. Aplica a regra de rótulo (documentada abaixo) e treina um Random Forest.
  3. Salva o modelo (modelo_random_forest.joblib), o relatório
     (modelo_relatorio.md) e o mapa de risco (mapa_risco.png).

REGRA DE RÓTULO (v1) — aproximação por proximidade, NÃO observação de campo:
  alagou = 1 se o ponto está a até 800 m de um dos 14 locais de alagamento
  conhecidos (âncoras geocodificadas via Nominatim a partir das ruas/bairros
  citados nos 10 eventos da aba Alagamentos) OU a até 500 m do ponto de
  referência do Ribeirão Quilombo (-22,7338350; -47,3297808).
  Caso contrário, alagou = 0.
  Por quê 800 m: as âncoras são pontos únicos sobre ruas que têm quilômetros
  de extensão, e a grade tem espaçamento de ~350 m; 800 m cobre cerca de 2
  células ao redor de cada âncora. O raio do Quilombo é menor (500 m) porque
  o rio é uma linha e seu ponto de referência é mais preciso.
  Consequência honesta: as métricas do modelo medem o quanto ele reproduz
  ESTA REGRA DE PROXIMIDADE, não uma validação contra inundações observadas
  ponto a ponto. Ver modelo_relatorio.md.

VARIÁVEIS DE CHUVA: o CHIRPS é uma série única para o município (média de
grade 0,1°), então as métricas de chuva são CONSTANTES para todos os pontos
e não entram no treino (variância zero). A estação INMET A726 fica a 30 km,
tem 560 dias sem leitura e registrou 0,0 mm em 26/10/2026, dia em que
Americana teve >100 mm e alagamentos — por isso não foi usada no modelo.

Uso: .venv/bin/python modelo/train_model.py
"""
import json
import math
import os

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (accuracy_score, classification_report,
                             confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(BASE, "expansao")
OUT = os.path.join(BASE, "modelo")
RAIO_ANCORA_M = 800
RAIO_QUILOMBO_M = 500
QUILOMBO = (-22.7338350, -47.3297808)  # ponto de referência (aba Rios)
RANDOM_STATE = 42


def haversine_m(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def chuva_metrics():
    """Métricas de chuva a partir da série diária CHIRPS (média sobre Americana)."""
    ch = pd.read_csv(os.path.join(EXP, "chuva_diaria.csv"), parse_dates=["data"])
    ch = ch.sort_values("data")
    s = ch["chuva_mm"]
    anos_completos = ch[(ch["data"].dt.year >= 2021) & (ch["data"].dt.year <= 2025)]
    totais_anuais = anos_completos.groupby(anos_completos["data"].dt.year)["chuva_mm"].sum()
    roll48 = s.rolling(2).sum()
    roll72 = s.rolling(3).sum()
    return {
        "chuva_max_diaria_mm": round(float(s.max()), 2),
        "chuva_media_anual_mm_2021_2025": round(float(totais_anuais.mean()), 1),
        "dias_chuva_gt50mm": int((s > 50).sum()),
        "dias_chuva_gt80mm": int((s > 80).sum()),
        "max_48h_mm": round(float(roll48.max()), 2),
        "max_72h_mm": round(float(roll72.max()), 2),
        "periodo": "01/01/2021–30/09/2026",
        "n_dias": int(len(ch)),
    }


def build_table():
    rel = pd.read_csv(os.path.join(EXP, "relevo_fino.csv"))
    dist = pd.read_csv(os.path.join(EXP, "distancia_rios.csv"))
    solos = pd.read_csv(os.path.join(EXP, "solos_amostra.csv"))
    # No BDIA, "Área Urbana" e "Corpo d'água" vêm com `unidade` vazia; mapear a
    # partir da legenda para não perder o sinal de impermeabilização (urbano).
    solos["solo_classe"] = solos["unidade"].fillna(
        solos["legenda"].map({"Área Urbana": "Area_Urbana",
                             "Corpo d'água continental": "Corpo_dagua"}))
    with open(os.path.join(EXP, "ancoras_alagamento.json")) as f:
        anchors = json.load(f)
    anchor_list = [(q.split(",")[0], lat, lon) for q, (lat, lon, _) in anchors.items()]

    df = rel.merge(dist, on="ponto_id", how="left")

    # --- solo: 400 pontos amostrados; demais recebem a classe do ponto amostrado mais próximo ---
    solo_map = solos.set_index("ponto_id")["solo_classe"].to_dict()
    solo_latlon = solos.set_index("ponto_id")[["latitude", "longitude"]].to_dict("index")
    sampled_ids = list(solo_map.keys())
    unidades, origens = [], []
    for _, r in df.iterrows():
        if r["ponto_id"] in solo_map:
            unidades.append(solo_map[r["ponto_id"]])
            origens.append("amostrado")
        else:
            best, best_d = None, float("inf")
            for sid in sampled_ids:
                d = haversine_m(r["latitude"], r["longitude"],
                                solo_latlon[sid]["latitude"], solo_latlon[sid]["longitude"])
                if d < best_d:
                    best, best_d = sid, d
            unidades.append(solo_map[best])
            origens.append("vizinho_mais_proximo")
    df["solo_unidade"] = unidades
    df["solo_origem"] = origens

    # --- distância à âncora de alagamento mais próxima ---
    d_anc, a_anc = [], []
    for _, r in df.iterrows():
        ds = [(haversine_m(r["latitude"], r["longitude"], lat, lon), nome)
              for nome, lat, lon in anchor_list]
        d, nome = min(ds, key=lambda x: x[0])
        d_anc.append(round(d, 1))
        a_anc.append(nome)
    df["distancia_ancora_m"] = d_anc
    df["ancora_mais_proxima"] = a_anc
    df["distancia_quilombo_m"] = [
        round(haversine_m(lat, lon, *QUILOMBO), 1)
        for lat, lon in zip(df["latitude"], df["longitude"])
    ]

    # --- rótulo v1 ---
    df["alagou"] = ((df["distancia_ancora_m"] <= RAIO_ANCORA_M) |
                    (df["distancia_quilombo_m"] <= RAIO_QUILOMBO_M)).astype(int)

    # --- métricas de chuva (constantes municipais — documentado) ---
    cm = chuva_metrics()
    for k, v in cm.items():
        if k not in ("periodo", "n_dias"):
            df[k] = v
    return df, cm


def main():
    os.makedirs(OUT, exist_ok=True)
    df, cm = build_table()
    n_pos = int(df["alagou"].sum())
    print(f"tabela: {len(df)} pontos | positivos (alagou=1): {n_pos} ({100 * n_pos / len(df):.1f}%)")
    df.to_csv(os.path.join(OUT, "tabela_modelagem.csv"), index=False, encoding="utf-8")

    # --- features de treino: apenas variáveis espaciais ---
    # distancia_ancora_m NÃO entra (circular: o rótulo foi definido por ela).
    # Métricas de chuva são constantes (variância zero) e não entram.
    X = pd.get_dummies(df[["altitude_m", "declividade_pct", "distancia_rio_m", "solo_unidade"]],
                       columns=["solo_unidade"], dtype=float)
    feature_names = list(X.columns)
    y = df["alagou"].values

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE)
    clf = RandomForestClassifier(
        n_estimators=300, class_weight="balanced_subsample",
        min_samples_leaf=2, random_state=RANDOM_STATE, n_jobs=-1)
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)[:, 1]
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    cv_f1 = cross_val_score(clf, X, y, cv=cv, scoring="f1")
    cv_auc = cross_val_score(clf, X, y, cv=cv, scoring="roc_auc")

    metrics = {
        "acuracia": accuracy_score(y_test, y_pred),
        "precisao": precision_score(y_test, y_pred, zero_division=0),
        "recall": recall_score(y_test, y_pred, zero_division=0),
        "f1": f1_score(y_test, y_pred, zero_division=0),
        "roc_auc": roc_auc_score(y_test, y_proba),
        "cv_f1_media": float(cv_f1.mean()), "cv_f1_std": float(cv_f1.std()),
        "cv_auc_media": float(cv_auc.mean()), "cv_auc_std": float(cv_auc.std()),
        "matriz_confusao": confusion_matrix(y_test, y_pred).tolist(),
        "n_teste": int(len(y_test)), "n_positivos_teste": int(y_test.sum()),
    }
    print("métricas (teste):", {k: round(v, 3) if isinstance(v, float) else v
                                for k, v in metrics.items() if k != "matriz_confusao"})
    print("matriz de confusão [[VN, FP],[FN, VP]]:", metrics["matriz_confusao"])

    importances = sorted(zip(feature_names, clf.feature_importances_),
                         key=lambda x: -x[1])
    print("importâncias:", [(n, round(v, 3)) for n, v in importances])

    joblib.dump(clf, os.path.join(OUT, "modelo_random_forest.joblib"))

    # --- previsão para todos os pontos + mapa ---
    proba_all = clf.predict_proba(X)[:, 1]
    df["prob_inundacao"] = np.round(proba_all, 3)
    df["risco"] = pd.cut(proba_all, bins=[-0.01, 0.33, 0.66, 1.01],
                         labels=["baixo", "medio", "alto"])
    df.to_csv(os.path.join(OUT, "tabela_modelagem.csv"), index=False, encoding="utf-8")
    print("risco — alto:", int((df["risco"] == "alto").sum()),
          "| medio:", int((df["risco"] == "medio").sum()),
          "| baixo:", int((df["risco"] == "baixo").sum()))

    with open(os.path.join(EXP, "ancoras_alagamento.json")) as f:
        anchors = json.load(f)
    cores = {"baixo": "#2ca02c", "medio": "#ffbf00", "alto": "#d62728"}
    fig, ax = plt.subplots(figsize=(11, 9))
    for classe in ["baixo", "medio", "alto"]:
        sub = df[df["risco"] == classe]
        ax.scatter(sub["longitude"], sub["latitude"], s=14, c=cores[classe],
                   label=f"risco {classe} (n={len(sub)})", alpha=0.85, edgecolors="none")
    ax.scatter([lon for _, (lat, lon, _) in anchors.items()],
               [lat for _, (lat, lon, _) in anchors.items()],
               marker="x", s=70, c="black", linewidths=1.4,
               label="Local de alagamento conhecido (âncora)")
    ax.scatter([QUILOMBO[1]], [QUILOMBO[0]], marker="*", s=220, c="#1f77b4",
               edgecolors="black", linewidths=0.8,
               label="Ribeirão Quilombo (ponto de referência)")
    ax.set_title("Mapa de suscetibilidade a inundação — Americana-SP (modelo v1, Random Forest)",
                 fontsize=13, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="box")
    ax.legend(loc="best", fontsize=9, framealpha=0.95)
    ax.grid(True, alpha=0.25)
    fig.text(0.01, 0.01,
             "Fonte dos dados: SRTM/Terrarium (relevo), OpenStreetMap/Nominatim (rios e âncoras), "
             "IBGE BDIA (solos), CHIRPS (chuva). Rótulo v1 por proximidade (800 m de locais de "
             "alagamento conhecidos / 500 m do Quilombo) — ver modelo_relatorio.md. Não usar para decisões.",
             fontsize=7.5, ha="left", va="bottom", wrap=True)
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    plt.savefig(os.path.join(OUT, "mapa_risco.png"), dpi=150)
    print("mapa salvo")

    # --- relatório ---
    cm_txt = metrics["matriz_confusao"]
    imp_txt = "\n".join(f"- {n}: {v:.3f}" for n, v in importances)
    relatorio = f"""# Modelo de previsão de suscetibilidade a inundação — Americana-SP (v1)

**Modelo:** Random Forest (scikit-learn), 300 árvores, `class_weight='balanced_subsample'`, `min_samples_leaf=2`, `random_state=42`.
**Data do treino:** 08/12/2026. **Base:** grade fina de 1.200 pontos (tabela_modelagem.csv).

## Regra de rótulo (v1) — leia antes de interpretar as métricas

`alagou = 1` se o ponto está a até **800 m** de um dos 14 locais de alagamento conhecidos
(ruas/bairros citados nos 10 eventos verificados, geocodificados via Nominatim) **ou** a até
**500 m** do ponto de referência do Ribeirão Quilombo. Caso contrário, `alagou = 0`.

- Positivos: **{n_pos} de 1.200 pontos ({100 * n_pos / len(df):.1f}%)**.
- O rótulo é uma **aproximação por proximidade**, não uma observação de campo ponto a ponto.
  As ruas são linhas e as âncoras são pontos únicos sobre elas.
- Consequência: as métricas abaixo medem **o quanto o modelo reproduz esta regra de
  proximidade**, e NÃO uma validação contra inundações observadas independentemente.
  O modelo não foi validado com dados de campo nem com eventos fora da amostra.

## Variáveis usadas no treino

- `altitude_m`, `declividade_pct`, `distancia_rio_m`, `solo_unidade` (one-hot).
- **Fora do treino, de propósito:**
  - `distancia_ancora_m` — circular: o rótulo foi definido a partir dela; incluí-la faria o
    modelo "decorar" a regra em vez de aprender com o terreno.
  - Métricas de chuva do CHIRPS (máx. diária {cm['chuva_max_diaria_mm']} mm; média anual
    {cm['chuva_media_anual_mm_2021_2025']} mm; {cm['dias_chuva_gt50mm']} dias > 50 mm;
    máx. 48h {cm['max_48h_mm']} mm; máx. 72h {cm['max_72h_mm']} mm) — são **constantes
    para todos os pontos** (série única municipal), variância zero, sem poder de separação
    espacial. A estação INMET A726 não foi usada: fica a 30,2 km, tem 560 dias sem leitura
    e marcou 0,0 mm em 26/10/2026, quando Americana teve >100 mm e alagamentos.

## Métricas (teste estratificado, 25% = {metrics['n_teste']} pontos, {metrics['n_positivos_teste']} positivos)

| Métrica | Valor |
|---|---|
| Acurácia | {metrics['acuracia']:.3f} |
| Precisão | {metrics['precisao']:.3f} |
| Recall | {metrics['recall']:.3f} |
| F1 | {metrics['f1']:.3f} |
| ROC-AUC | {metrics['roc_auc']:.3f} |
| F1 validação cruzada (5-fold) | {metrics['cv_f1_media']:.3f} ± {metrics['cv_f1_std']:.3f} |
| ROC-AUC validação cruzada (5-fold) | {metrics['cv_auc_media']:.3f} ± {metrics['cv_auc_std']:.3f} |

Matriz de confusão no teste [[VN, FP], [FN, VP]]: `{cm_txt}`

## Importância das variáveis

{imp_txt}

## Distribuição do risco previsto (1.200 pontos)

- Alto (prob. ≥ 0,66): **{int((df['risco'] == 'alto').sum())} pontos**
- Médio (0,33–0,66): **{int((df['risco'] == 'medio').sum())} pontos**
- Baixo (< 0,33): **{int((df['risco'] == 'baixo').sum())} pontos**

Ver `mapa_risco.png`.

## Limitações mais importantes

1. **Rótulos aproximados:** só 10 eventos de alagamento verificados e rótulo por proximidade
   (800 m / 500 m). O modelo aprende "perto de onde já alagou", não a física da inundação.
2. **Poucos positivos:** 60 de 1.200 pontos (5%). O teste tem só 15 positivos — as métricas
   são instáveis e podem mudar muito com poucos eventos a mais.
3. **Distância ao rio é aproximação:** cada rio é um único ponto de referência, não o traçado
   completo; a distância real até o leito é menor.
4. **Solos em 2/3 dos pontos são do vizinho amostrado mais próximo** (só 400 de 1.200 pontos
   foram amostrados no BDIA 1:250.000). Pontos de área urbana e corpo d'água (com `unidade`
   vazia no BDIA) foram mapeados para as classes `Area_Urbana` e `Corpo_dagua` a partir da
   legenda, para não perder o sinal de impermeabilização.
5. **Sem chuva espacial:** não há dado de chuva por ponto — o modelo não distingue um dia de
   chuva fraca de um de chuva extrema; ele estima suscetibilidade do terreno, não risco em
   tempo real.
6. **Sem validação externa:** nenhum evento fora da amostra e nenhuma checagem de campo.
   **Não usar este mapa para decisões de moradia, obras ou evacuação.**

## O que melhoraria o modelo (por ordem de impacto)

1. Mais rótulos reais: registros de ocorrência da Defesa Civil de Americana (pontos exatos
   por evento) e/ou levantamento de campo nos 10 eventos conhecidos.
2. Traçado vetorial dos rios (OpenStreetMap/Overpass) para calcular a distância real até o
   leito e a cota do terreno em relação ao rio.
3. Chuva local: pluviômetro do CEMADEN em Americana (acesso manual em
   mapainterativo.cemaden.gov.br) para substituir a média de grade CHIRPS.
4. MDE completo de 30 m (SRTM/TOPODATA) em vez da grade amostral de 1.200 pontos, com
   acúmulo de fluxo e índice topográfico de umidade (TWI) como variáveis.
5. Uso do solo por ponto (MapBiomas raster) como indicador de impermeabilização.
6. Validar com um evento futuro ou com parte dos eventos separada no tempo.

## Arquivos

- `train_model.py` — script reutilizável (este modelo).
- `tabela_modelagem.csv` — 1.200 pontos com features, rótulo, probabilidade e classe de risco.
- `modelo_random_forest.joblib` — modelo treinado (scikit-learn {__import__('sklearn').__version__}).
- `mapa_risco.png` — mapa de suscetibilidade (alto/médio/baixo).
"""
    with open(os.path.join(OUT, "modelo_relatorio.md"), "w", encoding="utf-8") as f:
        f.write(relatorio)
    print("relatório salvo")
    print(classification_report(y_test, y_pred, zero_division=0))


if __name__ == "__main__":
    main()
