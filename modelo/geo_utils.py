"""Utilitários geoespaciais compartilhados do modelo v2.

Tudo vetorizado com numpy (sem iterrows): as distâncias são calculadas em
lote com a fórmula de haversine ou com BallTree (haversine) do scikit-learn.
"""
import json
import math
import os

import numpy as np

from config import (
    EXP,
    LAT_MAX,
    LAT_MIN,
    LON_MAX,
    LON_MIN,
    N_BLOCK_LAT,
    N_BLOCK_LON,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIO_TERRA_M = 6_371_000.0


def haversine_m(lat1, lon1, lat2, lon2):
    """Distância haversine em metros. Aceita escalares ou arrays numpy.

    lat1/lon1 pode ser um ponto (escalar) e lat2/lon2 arrays, ou vice-versa;
    o broadcasting do numpy resolve os dois casos.
    """
    p1 = np.radians(np.asarray(lat1, dtype=float))
    p2 = np.radians(np.asarray(lat2, dtype=float))
    dp = np.radians(np.asarray(lat2, dtype=float) - np.asarray(lat1, dtype=float))
    dl = np.radians(np.asarray(lon2, dtype=float) - np.asarray(lon1, dtype=float))
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return 2 * RAIO_TERRA_M * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def bloco_espacial(lat, lon):
    """Id do bloco espacial (0..N_BLOCK_LAT*N_BLOCK_LON-1) de cada ponto.

    4 faixas de latitude x 5 faixas de longitude sobre o bbox da grade.
    Pontos vizinhos caem no mesmo bloco; o GroupKFold do item 1 mantém
    blocos inteiros no treino ou no teste.
    """
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    i = np.clip(((lat - LAT_MIN) / (LAT_MAX - LAT_MIN) * N_BLOCK_LAT).astype(int),
                0, N_BLOCK_LAT - 1)
    j = np.clip(((lon - LON_MIN) / (LON_MAX - LON_MIN) * N_BLOCK_LON).astype(int),
                0, N_BLOCK_LON - 1)
    return i * N_BLOCK_LON + j


def carregar_ancoras():
    """Âncoras de alagamento: {nome: (lat, lon)} — 14 locais (v1)."""
    with open(os.path.join(EXP, "ancoras_alagamento.json"), encoding="utf-8") as f:
        raw = json.load(f)
    return {nome: (v[0], v[1]) for nome, v in raw.items()}


def distancia_mais_proxima(lat, lon, pontos):
    """Para cada ponto (lat, lon), a distância ao ponto mais próximo de
    `pontos` (lista de (lat, lon)) e o índice desse ponto. Vetorizado."""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    pts = np.asarray(pontos, dtype=float)
    d = haversine_m(lat[:, None], lon[:, None], pts[None, :, 0], pts[None, :, 1])
    idx = d.argmin(axis=1)
    return d[np.arange(len(lat)), idx], idx


def distancia_a_linhas(lat, lon, linhas):
    """Distância mínima (m) de cada ponto até um conjunto de linhas.

    `linhas`: lista de arrays (n, 2) com (lat, lon) dos vértices de cada
    linha. A aproximação documentada: a distância é calculada até os
    vértices densificados da linha (não ao segmento), com BallTree
    haversine — ver variaveis_fisicas.py, que densifica os vértices para
    ~25 m antes de chamar esta função, de modo que o erro fica abaixo de
    ~12 m, desprezível frente ao espaçamento da grade (~350 m).
    """
    from sklearn.neighbors import BallTree

    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    verts = np.vstack([np.asarray(l, dtype=float) for l in linhas if len(l)])
    tree = BallTree(np.radians(verts), metric="haversine")
    dist, _ = tree.query(np.radians(np.column_stack([lat, lon])), k=1)
    return (dist[:, 0] * RAIO_TERRA_M).round(1)


def densificar_linha(linha, passo_m=25.0):
    """Interpola vértices ao longo de uma linha para que nenhum trecho entre
    vértices consecutivos passe de `passo_m` metros (haversine)."""
    linha = np.asarray(linha, dtype=float)
    if len(linha) < 2:
        return linha
    out = [linha[0]]
    for a, b in zip(linha[:-1], linha[1:]):
        d = float(haversine_m(a[0], a[1], b[0], b[1]))
        n = max(1, int(math.ceil(d / passo_m)))
        for k in range(1, n + 1):
            t = k / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return np.array(out, dtype=float)


def rotulo_por_buffer(dist_rua_m, dist_ponto_m, dist_quilombo_m,
                      buffer_rua_m=250, buffer_quilombo_m=250):
    """Rótulo v2 (item 3) como função pura, testável: 1 se o ponto está a
    até `buffer_rua_m` de uma rua de evento ou de uma âncora-ponto, ou a
    até `buffer_quilombo_m` do Ribeirão Quilombo; 0 caso contrário.
    Aceita escalares ou arrays numpy."""
    dist_rua_m = np.asarray(dist_rua_m, dtype=float)
    dist_ponto_m = np.asarray(dist_ponto_m, dtype=float)
    dist_quilombo_m = np.asarray(dist_quilombo_m, dtype=float)
    return ((dist_rua_m <= buffer_rua_m) |
            (dist_ponto_m <= buffer_rua_m) |
            (dist_quilombo_m <= buffer_quilombo_m)).astype(int)


def distancia_rio_v1(df):
    """Distância ao rio da v1 (1 ponto por rio), como Series alinhada a `df`.

    Fonte: expansao/distancia_rios.csv (a fonte original da v1). Usada
    pelos itens 1–2, que são definidos sobre as features da v1 — mesmo
    depois de o item 4 substituir distancia_rio_m pelo traçado real.
    Se a tabela já tiver a coluna distancia_rio_v1_m, usa ela.
    """
    import pandas as pd

    if "distancia_rio_v1_m" in df.columns:
        return df["distancia_rio_v1_m"]
    dist = pd.read_csv(os.path.join(EXP, "distancia_rios.csv"))
    m = dist.set_index("ponto_id")["distancia_rio_m"]
    return df["ponto_id"].map(m)


def carregar_rotulos_defesa_civil(path=None):
    """Lê rótulos reais da Defesa Civil, se o arquivo existir.

    Formato esperado de expansao/rotulos_defesa_civil.csv:
        lat, lon, data [, evento_id, local]
    Exemplo:
        -22.7341067,-47.3293182,2026-10-26,ALG-2026-10-26,Av. Bandeirantes
    Retorna um DataFrame ou None quando o arquivo não existe (o código
    NÃO falha sem ele — hoje o arquivo não existe). Linhas sem lat/lon
    válidos são descartadas e registradas no log.
    """
    import pandas as pd

    from config import ROTULOS_DEFESA_CIVIL_CSV

    path = path or ROTULOS_DEFESA_CIVIL_CSV
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    for col in ("lat", "lon", "data"):
        if col not in df.columns:
            raise ValueError(
                f"rotulos_defesa_civil.csv precisa das colunas lat, lon, data; "
                f"falta '{col}'")
    antes = len(df)
    df = df.dropna(subset=["lat", "lon"])
    df = df[(df["lat"].between(-90, 90)) & (df["lon"].between(-180, 180))]
    if len(df) < antes:
        print(f"rotulos_defesa_civil: {antes - len(df)} linhas sem lat/lon válido descartadas")
    return df


def carregar_eventos():
    """Os 10 eventos verificados de alagamentos.json."""
    with open(os.path.join(BASE_DIR, "alagamentos.json"), encoding="utf-8") as f:
        return json.load(f)


# Chave textual distintiva de cada âncora para casar com o texto livre de
# `locais` dos eventos. Regra: a chave precisa ser específica o bastante
# para não casar com qualquer texto — por isso "Terminal Rodoviário" usa
# "rodoviaria" (e não "americana", que aparece em todos os eventos) e
# "Avenida Brasil" usa "avenida brasil" (e não "brasil" sozinho).
CHAVES_ANCORA = {
    "Avenida Bandeirantes": "bandeirantes",
    "Rua Carioba": "carioba",
    "Avenida da Saúde": "saude",
    "Avenida Brasil": "avenida brasil",
    "Centro Cívico": "centro civico",
    "Mercado Municipal": "mercado municipal",
    "Terminal Rodoviário de Americana": "rodoviaria",
    "Parque Ecológico de Americana": "parque ecologico",
    "Rua Diogo de Faria": "diogo de faria",
    "Avenida Europa": "avenida europa",
    "Rua Igaratá": "igarata",
    "Cemitério da Saudade": "cemiterio da saudade",
    "Rua Bahia": "rua bahia",
    "Rua Anhanguera": "anhanguera",
}


def mapear_ancoras_para_eventos(ancoras, eventos):
    """Mapeia cada evento às âncoras citadas nos seus locais.

    Usa as chaves distintivas de CHAVES_ANCORA contra o texto normalizado
    de `locais`. Eventos sem local detalhado (ex.: ALG-2022-12-23,
    ALG-2012-01-09) ficam sem âncoras e são documentados como não
    utilizáveis no leave-one-event-out.
    Retorna {evento_id: [nomes curtos de âncoras]}.
    """
    import re
    import unicodedata

    def norm(s):
        s = unicodedata.normalize("NFKD", s.lower())
        s = "".join(c for c in s if not unicodedata.combining(c))
        return re.sub(r"[^a-z0-9 ]", " ", s)

    mapa = {}
    for ev in eventos:
        locais = norm(ev.get("locais") or "")
        lista = []
        for nome in ancoras:
            curto = nome.split(",")[0]
            chave = CHAVES_ANCORA.get(curto)
            if chave and chave in locais:
                lista.append(curto)
        mapa[ev["evento_id"]] = lista
    return mapa
