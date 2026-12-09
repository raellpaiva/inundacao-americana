"""Parâmetros centralizados do modelo v2 — Mapa de Risco de Inundação, Americana-SP.

Toda constante de modelagem vive aqui. Nenhum outro script do modelo deve
ter número "mágico" de treino/validação duplicado: importe de config.py.
Valores com justificativa estão comentados; os que vieram de decisão de
modelagem da v2 citam o item correspondente.
"""

import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(BASE, "expansao")
OUT = os.path.join(BASE, "modelo")
RESULTADOS_JSON = os.path.join(OUT, "resultados_v2.json")
RELATORIO_MD = os.path.join(OUT, "modelo_relatorio.md")
TABELA_CSV = os.path.join(OUT, "tabela_modelagem.csv")

RANDOM_STATE = 42

# --- grade ---
NCOLS, NROWS = 40, 30
LAT_MIN, LAT_MAX = -22.81, -22.68
LON_MIN, LON_MAX = -47.42, -47.19

# --- rótulo v1 (mantido como coluna "alagou" para comparação) ---
RAIO_ANCORA_M_V1 = 800
RAIO_QUILOMBO_M_V1 = 500
QUILOMBO_REF = (-22.7338350, -47.3297808)  # ponto de referência, aba Rios

# --- rótulo v2 (item 3): buffer sobre a LINHA real (rua ou rio) ---
# O raio de 800 m da v1 existia porque a âncora era um ponto único sobre uma
# rua longa; com a linha real, 250 m cobre ~1 célula da grade (~350 m de
# espaçamento) ao redor do eixo e é mais honesto. Mesma lógica para o rio.
BUFFER_RUA_M = 250
BUFFER_RIO_M = 250
# Fallback: se o traçado do Quilombo não existir no OSM, mantém-se o buffer
# de 500 m do ponto de referência (item 3) e documenta-se a lacuna.
BUFFER_QUILOMBO_FALLBACK_M = 500

# --- validação espacial (item 1) ---
# Blocos: 4 faixas de latitude x 5 faixas de longitude = 20 blocos (~60
# pontos cada). StratifiedGroupKFold com 4 folds agrupa blocos inteiros, de
# modo que pontos vizinhos nunca ficam dos dois lados do corte treino/teste,
# e distribui os positivos entre os folds (GroupKFold puro deixava folds
# sem nenhum positivo no teste).
N_BLOCK_LAT, N_BLOCK_LON = 4, 5
# 4 folds (não 5): só 4 dos 20 blocos contêm positivos — com 5 folds, um
# fold ficaria sem nenhum positivo no teste. Com 4, cada fold testa um
# bloco positivo (17, 2, 20 e 22 positivos).
N_SPLITS_ESPACIAL = 4
N_BOOTSTRAP = 2000
LIMIAR_OPERACIONAL = 0.5  # limiar de referência p/ precisão/recall (item 1/2)

# --- Random Forest (mesmos hiperparâmetros da v1, para comparar) ---
RF_PARAMS = dict(
    n_estimators=300,
    class_weight="balanced_subsample",
    min_samples_leaf=2,
    random_state=RANDOM_STATE,
    n_jobs=-1,
)

# --- calibração (item 5) ---
# Poucos positivos (~5%): sigmoid (Platt) é preferível a isotônica, que
# precisa de muito mais dados para estimar a curva sem sobreajustar.
CALIBRACAO_METODO = "sigmoid"
CALIBRACAO_CV = 3  # folds internos da calibração (GroupKFold espacial)

# --- solo (item 4): confiança decai com a distância ao ponto amostrado ---
# solo_confianca = exp(-d / ESCALA_SOLO_M); 1,0 no ponto amostrado.
ESCALA_SOLO_M = 1000.0

# --- MDE / variáveis físicas (item 4) ---
# Mosaico Terrarium zoom 13 (~17,6 m/px) agregado AGREGAR_MDE x AGREGAR_MDE.
AGREGAR_MDE = 2  # -> ~35 m/px
# Drenagem = células com área contribuinte >= este limiar (~0,61 km²).
LIMIAR_DRENAGEM_CELULAS = 500
# Raster MapBiomas (tentativa de leitura por janela, item 4).
MAPBIOMAS_URL = ("https://storage.googleapis.com/mapbiomas-public/initiatives/"
                 "brasil/collection_10/lulc/coverage/brazil_coverage_2024.tif")

# --- Defesa Civil: rótulos reais (item 3) ---
# Formato esperado de expansao/rotulos_defesa_civil.csv (se existir):
#   lat, lon, data [, evento_id, local]
# Exemplo: -22.7341067,-47.3293182,2026-10-26,ALG-2026-10-26,Av. Bandeirantes
# O arquivo NÃO existe hoje; o código não falha sem ele.
ROTULOS_DEFESA_CIVIL_CSV = os.path.join(EXP, "rotulos_defesa_civil.csv")

# --- arquivos de geometria OSM (item 3/4) ---
GEOMETRIAS_OSM_JSON = os.path.join(EXP, "geometrias_osm.json")
