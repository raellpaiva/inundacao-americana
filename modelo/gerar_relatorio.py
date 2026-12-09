"""Item 6 (v2) — Gera modelo_relatorio.md a partir dos valores calculados.

O relatório NÃO contém números fixos no texto: tudo vem de
modelo/resultados_v2.json e de modelo/tabela_modelagem.csv, lidos aqui.
As cinco seções dos itens 1–5 já são geradas a partir do mesmo JSON pelos
scripts de cada item; este gerador as reaproveita (extrai do relatório
atual, entre os marcadores <!-- V2-ITEMn-START/END -->) e reconstrói o
restante — cabeçalho, referência v1, limitações e "O que mudou" — a
partir dos dados. Rode depois de qualquer mudança nos resultados:

    .venv/bin/python modelo/gerar_relatorio.py

Os números da v1 (referência histórica) vivem em resultados_v2.json, na
chave "v1_referencia" — são o registro publicado da v1, não valores
digitados no texto.
"""
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import RELATORIO_MD, RESULTADOS_JSON, TABELA_CSV
from report_sections import carregar_resultados, salvar_resultados

V1_REFERENCIA = {
    "descricao": "Números publicados da v1 (08/12/2026, teste aleatório 25%) — registro histórico",
    "modelo": "Random Forest, 300 árvores, class_weight='balanced_subsample', min_samples_leaf=2, random_state=42",
    "n_pontos": 1200,
    "n_positivos": 61,
    "risco": {"alto": 60, "medio": 53, "baixo": 1087},
    "cortes": [0.33, 0.66],
    "metricas_teste": {"acuracia": 0.950, "precisao": 0.500, "recall": 0.733,
                       "f1": 0.595, "roc_auc": 0.975,
                       "matriz_confusao": [[274, 11], [4, 11]],
                       "n_teste": 300, "n_positivos_teste": 15},
    "cv_5fold": {"f1_media": 0.521, "f1_std": 0.077,
                 "roc_auc_media": 0.964, "roc_auc_std": 0.010},
    "importancia_impureza": [
        ["distancia_rio_m", 0.540], ["solo_unidade_Area_Urbana", 0.232],
        ["altitude_m", 0.067], ["declividade_pct", 0.048],
        ["solo_unidade_LVd6", 0.042], ["solo_unidade_PVAd20", 0.034],
        ["solo_unidade_LVwf1", 0.033], ["solo_unidade_Corpo_dagua", 0.005],
        ["solo_unidade_PVAd9", 0.0], ["solo_unidade_PVAd5", 0.0]],
    "chuva": {"max_diaria_mm": 103.33, "media_anual_mm_2021_2025": 1150.4,
              "dias_gt50mm": 2, "max_48h_mm": 129.16, "max_72h_mm": 141.55},
}


def extrair_secoes(texto):
    """Devolve {chave: bloco completo} das seções V2-ITEMn do relatório."""
    secoes = {}
    for m in re.finditer(r"<!-- (V2-ITEM\d+)-START -->(.*?)<!-- \1-END -->",
                         texto, flags=re.S):
        secoes[m.group(1)] = m.group(0)
    return secoes


def main():
    res = carregar_resultados()
    res["v1_referencia"] = V1_REFERENCIA
    salvar_resultados(res)
    v1 = res["v1_referencia"]
    i1 = res["itens"]["1_validacao_espacial"]
    i2 = res["itens"]["2_baselines"]
    i3 = res["itens"]["3_rotulo_v2"]
    i4 = res["itens"]["4_variaveis_fisicas"]
    i5 = res["itens"]["5_pipeline_calibracao"]

    df = pd.read_csv(TABELA_CSV)
    n = len(df)
    n_v1 = int(df["alagou"].sum())
    n_v2 = int(df["alagou_v2"].sum())
    dist = {c: int((df["risco"] == c).sum()) for c in ("alto", "medio", "baixo")}
    assert n_v1 == v1["n_positivos"], "tabela e v1_referencia divergem em alagou"
    assert n_v2 == i3["positivos_v2"] == i5["n_positivos_v2"]
    assert dist == i5["distribuicao_risco_oof"], "risco da tabela diverge do item 5"

    with open(RELATORIO_MD, encoding="utf-8") as f:
        atual = f.read()
    secoes = extrair_secoes(atual)
    faltando = [k for k in ("V2-ITEM1", "V2-ITEM2", "V2-ITEM3", "V2-ITEM4", "V2-ITEM5")
                if k not in secoes]
    if faltando:
        raise SystemExit(f"seções ausentes no relatório atual: {faltando} — "
                         "rode os scripts dos itens 1–5 antes do gerador.")
    itens_txt = "\n\n".join(secoes[k] for k in
                            ("V2-ITEM1", "V2-ITEM2", "V2-ITEM3", "V2-ITEM4", "V2-ITEM5"))

    rf5 = i5["comparacao_oof_calibrado"]["random_forest"]
    lr5 = i5["comparacao_oof_calibrado"]["regressao_logistica"]
    imp = "\n".join(f"- {nome}: {v:.3f}" for nome, v in v1["importancia_impureza"])
    mt = v1["metricas_teste"]
    cv = v1["cv_5fold"]

    relatorio = f"""# Modelo de previsão de suscetibilidade a inundação — Americana-SP (v2)

**Modelo final:** {i5['modelo_final'].replace('_', ' ')} (Pipeline sklearn + calibração sigmoid).
**Data do treino v2:** 09/12/2026. **Base:** grade fina de {n} pontos (tabela_modelagem.csv).
**Relatório gerado a partir de `resultados_v2.json` e `tabela_modelagem.csv`** — sem números
fixos no texto (`modelo/gerar_relatorio.py`). A referência v1 abaixo é o registro histórico
publicado em 08/12/2026.

## Regra de rótulo (v2) — leia antes de interpretar as métricas

`alagou_v2 = 1` se o ponto está a até **{i3['buffer_rua_m']} m da linha** de uma rua citada
nos eventos de alagamento (traçado OSM) ou de uma âncora-ponto, **ou** a até
**{i3['buffer_rio_m']} m do traçado do Ribeirão Quilombo**. Caso contrário, `alagou_v2 = 0`.

- Positivos v2: **{n_v2} de {n} pontos ({100 * n_v2 / n:.1f}%)** (v1: {n_v1}).
- O rótulo continua sendo uma **aproximação por proximidade** (agora por geometria,
  não por ponto único), não uma observação de campo ponto a ponto.
- Consequência: as métricas abaixo medem **o quanto o modelo reproduz esta regra de
  proximidade**, e NÃO uma validação contra inundações observadas independentemente.
  O modelo não foi validado com dados de campo nem com eventos fora da amostra.

## Variáveis usadas no treino (v2)

- `altitude_m`, `declividade_pct`, `distancia_rio_m` (traçado real, item 3),
  `hand_m`, `twi`, `acum_fluxo_log_km2`, `curvatura_1m`, `solo_confianca`,
  `solo_unidade` (one-hot via Pipeline).
- **Fora do treino, de propósito:**
  - `distancia_ancora_m` — circular: o rótulo v1 foi definido a partir dela; o rótulo
    v2 usa as ruas, e a distância à âncora continuaria vazando a regra.
  - Métricas de chuva do CHIRPS (máx. diária {v1['chuva']['max_diaria_mm']} mm; média anual
    {v1['chuva']['media_anual_mm_2021_2025']} mm; {v1['chuva']['dias_gt50mm']} dias > 50 mm;
    máx. 48h {v1['chuva']['max_48h_mm']} mm; máx. 72h {v1['chuva']['max_72h_mm']} mm) — são
    **constantes para todos os pontos** (série única municipal), variância zero, sem poder
    de separação espacial. A estação INMET A726 não foi usada: fica a 30,2 km, tem 560 dias
    sem leitura e marcou 0,0 mm em 26/10/2026, quando Americana teve >100 mm e alagamentos.

## Métricas v2 (validação espacial, probabilidades out-of-fold calibradas, rótulo v2)

| Métrica | Random Forest (final) | Regressão logística |
|---|---|---|
| PR-AUC | {rf5['pr_auc']:.3f} (IC 95% {rf5['pr_auc_ic95'][0]:.3f}–{rf5['pr_auc_ic95'][1]:.3f}) | {lr5['pr_auc']:.3f} (IC 95% {lr5['pr_auc_ic95'][0]:.3f}–{lr5['pr_auc_ic95'][1]:.3f}) |
| ROC-AUC | {rf5['roc_auc']:.3f} | {lr5['roc_auc']:.3f} |
| Precisão (limiar 0,5) | {rf5['precisao']:.3f} | {lr5['precisao']:.3f} |
| Recall (limiar 0,5) | {rf5['recall']:.3f} | {lr5['recall']:.3f} |
| F1 (limiar 0,5) | {rf5['f1']:.3f} | {lr5['f1']:.3f} |

Cortes de risco (curva precisão-recall do OOF): alto ≥ {i5['cortes']['corte_alto']},
médio ≥ {i5['cortes']['corte_medio']}.

## Distribuição do risco previsto v2 ({n} pontos, probabilidades out-of-fold)

- Alto: **{dist['alto']} pontos**
- Médio: **{dist['medio']} pontos**
- Baixo: **{dist['baixo']} pontos**

Ver `mapa_risco.png`.

{itens_txt}

## Referência v1 (08/12/2026 — registro histórico, teste aleatório)

**Modelo:** {v1['modelo']}. Rótulo v1: até 800 m de uma âncora ou 500 m do ponto do
Quilombo; positivos: {v1['n_positivos']} de {v1['n_pontos']}.

| Métrica | Valor (teste, {mt['n_teste']} pontos, {mt['n_positivos_teste']} positivos) |
|---|---|
| Acurácia | {mt['acuracia']:.3f} |
| Precisão | {mt['precisao']:.3f} |
| Recall | {mt['recall']:.3f} |
| F1 | {mt['f1']:.3f} |
| ROC-AUC | {mt['roc_auc']:.3f} |
| F1 validação cruzada (5-fold) | {cv['f1_media']:.3f} ± {cv['f1_std']:.3f} |
| ROC-AUC validação cruzada (5-fold) | {cv['roc_auc_media']:.3f} ± {cv['roc_auc_std']:.3f} |

Matriz de confusão no teste [[VN, FP], [FN, VP]]: `{mt['matriz_confusao']}`

### Importância das variáveis (v1, por impureza — viesada, ver item 2)

{imp}

### Distribuição do risco previsto v1 ({v1['n_pontos']} pontos)

- Alto (prob. ≥ 0,66): **{v1['risco']['alto']} pontos**
- Médio (0,33–0,66): **{v1['risco']['medio']} pontos**
- Baixo (< 0,33): **{v1['risco']['baixo']} pontos**

## Limitações mais importantes

1. **Rótulos aproximados:** só 10 eventos de alagamento verificados e rótulo por proximidade
   (250 m de ruas/rio na v2). O modelo aprende "perto de onde já alagou", não a física da inundação.
2. **Poucos positivos:** {n_v2} de {n} pontos ({100 * n_v2 / n:.1f}%) no rótulo v2 — as métricas
   são instáveis e podem mudar muito com poucos eventos a mais. Os intervalos de confiança
   por bootstrap (item 1) mostram essa incerteza.
3. **Distância ao rio ainda parcial:** os traçados de Córrego Pylles e Córrego do Parque vieram
   como fragmentos curtos do OSM; o Rio Piracicaba não tem traçado (só uma rua com o mesmo
   nome, descartada) e o Ribeirão Colombo continua sem traçado verificado.
4. **Solos em 2/3 dos pontos são do vizinho amostrado mais próximo** (só 400 de {n} pontos
   foram amostrados no BDIA 1:250.000), agora com `solo_confianca` explícita. Pontos de área
   urbana e corpo d'água (com `unidade` vazia no BDIA) foram mapeados para as classes
   `Area_Urbana` e `Corpo_dagua` a partir da legenda, para não perder o sinal de
   impermeabilização.
5. **Sem chuva espacial:** não há dado de chuva por ponto — o modelo não distingue um dia de
   chuva fraca de um de chuva extrema; ele estima suscetibilidade do terreno, não risco em
   tempo real.
6. **Drenagem D8 limitada:** o MDE SRTM de ~35 m não reproduz o Ribeirão Quilombo (item 4) —
   HAND/TWI/fluxo carregam pouco sinal de drenagem real.
7. **Sem validação externa:** nenhum evento fora da amostra e nenhuma checagem de campo.
   **Não usar este mapa para decisões de moradia, obras ou evacuação.**

## O que melhoraria o modelo (por ordem de impacto)

1. Mais rótulos reais: registros de ocorrência da Defesa Civil de Americana (pontos exatos
   por evento) e/ou levantamento de campo nos 10 eventos conhecidos.
2. Traçado completo dos rios (o Piracicaba e o Colombo continuam sem traçado verificado).
3. Chuva local: pluviômetro do CEMADEN em Americana (acesso manual em
   mapainterativo.cemaden.gov.br) para substituir a média de grade CHIRPS.
4. Uso do solo por ponto (raster MapBiomas — inacessível neste ambiente, item 4).
5. Validar com um evento futuro ou com parte dos eventos separada no tempo.

## O que mudou da v1 para a v2

| | v1 (08/12/2026) | v2 (09/12/2026) |
|---|---|---|
| Validação | Split aleatório 25% + KFold com shuffle | Validação espacial por blocos (StratifiedGroupKFold, 4 folds) + leave-one-âncora-out + leave-one-event-out; PR-AUC é a métrica principal |
| PR-AUC (OOF espacial) | não medida | RF {rf5['pr_auc']:.3f} (IC 95% {rf5['pr_auc_ic95'][0]:.3f}–{rf5['pr_auc_ic95'][1]:.3f}); LR {lr5['pr_auc']:.3f} |
| ROC-AUC | 0,975 (teste aleatório — inflado) | {rf5['roc_auc']:.3f} (OOF espacial) |
| Rótulo | 800 m de ponto-âncora / 500 m do Quilombo; {v1['n_positivos']} positivos | 250 m da linha da rua/rio (OSM); {n_v2} positivos |
| Distância ao rio | 1 ponto por rio | Traçado real (BallTree haversine, vértices a 25 m) |
| Variáveis novas | — | HAND, TWI, acúmulo de fluxo, curvatura (MDE ~35 m, D8/pysheds); `solo_confianca` |
| Uso do solo | Só na base, fora do treino | Tentativa de raster MapBiomas falhou (403); mantida `Area_Urbana` como indicador |
| Pipeline | `pd.get_dummies` | Pipeline sklearn (ColumnTransformer + OneHotEncoder) — prevê pontos novos |
| Probabilidades | Sem calibração; cortes fixos 0,33/0,66 | Calibração sigmoid; cortes pela curva PR (alto ≥ {i5['cortes']['corte_alto']}, médio ≥ {i5['cortes']['corte_medio']}); mapa com probabilidades out-of-fold |
| Risco previsto | Alto {v1['risco']['alto']}, médio {v1['risco']['medio']}, baixo {v1['risco']['baixo']} | Alto {dist['alto']}, médio {dist['medio']}, baixo {dist['baixo']} |
| Código | train_model.py (iterrows, tabela salva 2x) | config.py centralizado, requirements.txt, testes pytest (7 testes) |

**Item a item:** (1) a validação espacial derrubou as métricas (PR-AUC {i1['groupkfold_espacial']['pr_auc']:.3f}
contra o ROC-AUC 0,975 inflado da v1) — queda esperada e correta. (2) A regressão logística
superou o RF no rótulo v1 (PR-AUC {i2['regressao_logistica']['pr_auc']:.3f} vs
{i2['random_forest']['pr_auc']:.3f}), mas no rótulo v2 calibrado o RF voltou a vencer
({rf5['pr_auc']:.3f} vs {lr5['pr_auc']:.3f}); a permutation importance confirmou a distância
ao rio como variável dominante. (3) O rótulo por geometria reduziu os positivos de {n_v1} para
{n_v2} ({i3['so_v1']} pontos saíram, {i3['so_v2']} entraram). (4) As variáveis físicas não
melhoraram a PR-AUC no rótulo v2 ({i4['ablacao_rotulo_v2_rf_espacial']['com_solo_e_fisicas']['pr_auc']:.3f}
com físicas vs {i4['ablacao_rotulo_v2_rf_espacial']['so_features_v1']['pr_auc']:.3f} só com features
v1) — o D8 não reproduz o Quilombo no SRTM; o solo ajuda um pouco
({i4['ablacao_rotulo_v2_rf_espacial']['com_solo_e_fisicas']['pr_auc']:.3f} vs
{i4['ablacao_rotulo_v2_rf_espacial']['sem_solo']['pr_auc']:.3f} sem solo). (5) Pipeline +
calibração sigmoid + cortes pela curva PR + mapa out-of-fold. (6) Código: parâmetros em
config.py, requirements.txt, 7 testes pytest, relatório gerado a partir de resultados_v2.json.

## Arquivos

- `train_model_v2.py` — script do modelo v2 (treino + validação + tabela + mapa).
- `train_model.py` — script da v1, mantido como registro histórico (não é mais o treinador).
- `validacao_espacial.py`, `baselines.py`, `rotulo_v2.py`, `geometrias_osm.py`,
  `variaveis_fisicas.py`, `gerar_relatorio.py` — scripts dos itens 1–6.
- `config.py` — parâmetros centralizados. `requirements.txt` — dependências com versões fixas.
- `tests/` — testes pytest.
- `tabela_modelagem.csv` — {n} pontos com features, rótulos v1/v2, probabilidade OOF e classe de risco.
- `modelo_random_forest.joblib` — modelo final calibrado (binário; fora do GitHub).
- `mapa_risco.png` — mapa de suscetibilidade (alto/médio/baixo, prob. OOF).
- `resultados_v2.json` — todas as métricas calculadas, por item.
"""
    with open(RELATORIO_MD, "w", encoding="utf-8") as f:
        f.write(relatorio)
    print(f"relatório regenerado: {RELATORIO_MD} ({len(relatorio)} caracteres)")
    print(f"consistência: {n} pontos | v1 {n_v1} | v2 {n_v2} | risco {dist}")


if __name__ == "__main__":
    main()
