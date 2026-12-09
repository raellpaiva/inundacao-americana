#!/usr/bin/env python3
"""Gera site/assets/data.js para o site estático do projeto de inundação
de Americana-SP, a partir dos dados locais (modelo/tabela_modelagem.csv,
expansao/ancoras_alagamento.json e alagamentos.json).

Tudo é calculado a partir dos arquivos — não há contagens fixas: se a
tabela mudar (modelo v2 em andamento), os números do app mudam junto.
Uso: python3 build_site_data.py

Campos de meta que o app (site/assets/app.js) espera:
  points, alto, medio, baixo, eventos, ancoras, quilombo, centroCivico,
  modelo, cortes {medio, alto}, poligonoAmericana (opcional), poligonoFonte.
Se poligonoAmericana estiver ausente, o app volta para o retângulo de
limites de Americana (BOUNDS em app.js)."""
import csv
import json
import math
import os

BASE = "/home/hatch/workspace/projetos/inundacao-americana"
REPO = "/home/hatch/workspace/projetos/inundacao-americana-repo"
OUT = os.path.join(REPO, "site", "assets", "data.js")
POLYGON_GEOJSON = os.path.join(REPO, "site-build", "americana_poligono.geojson")
MAX_POLYGON_VERTICES = 200

RISK = {"baixo": 0, "medio": 1, "alto": 2}

# --- âncoras ---
with open(os.path.join(BASE, "expansao", "ancoras_alagamento.json"), encoding="utf-8") as f:
    anchors_raw = json.load(f)
anchors = []
anchor_idx = {}
for key, v in anchors_raw.items():
    short = key.split(",")[0].strip()
    anchor_idx[short] = len(anchors)
    anchors.append([round(float(v[0]), 7), round(float(v[1]), 7), short])

# --- pontos do modelo ---
points = []
probs_by_risk = {r: [] for r in RISK}
with open(os.path.join(BASE, "modelo", "tabela_modelagem.csv"), encoding="utf-8") as f:
    for row in csv.DictReader(f):
        ancora = row["ancora_mais_proxima"].strip()
        if ancora not in anchor_idx:
            raise SystemExit(f"âncora desconhecida no CSV: {ancora!r}")
        risco = row["risco"].strip()
        prob = round(float(row["prob_inundacao"]), 3)
        probs_by_risk[risco].append(prob)
        points.append([
            round(float(row["latitude"]), 5),
            round(float(row["longitude"]), 5),
            RISK[risco],
            prob,
            row["ponto_id"].strip(),
            round(float(row["altitude_m"]), 1),
            round(float(row["declividade_pct"]), 2),
            int(round(float(row["distancia_rio_m"]))),
            int(round(float(row["distancia_ancora_m"]))),
            anchor_idx[ancora],
        ])
counts = {r: sum(1 for p in points if p[2] == RISK[r]) for r in RISK}

# --- cortes de risco observados na tabela ---
# Corte entre duas classes = ponto médio entre o maior prob. da classe
# inferior e o menor prob. da classe superior. Se uma classe estiver
# vazia na tabela, usa-se o corte padrão 0.33 / 0.66 e avisa.
def _cutoff(lower, upper, default):
    if probs_by_risk[lower] and probs_by_risk[upper]:
        return round((max(probs_by_risk[lower]) + min(probs_by_risk[upper])) / 2, 3)
    print(f"AVISO: classe {lower!r} ou {upper!r} vazia; corte {default} usado.")
    return default

cortes = {
    "medio": _cutoff("baixo", "medio", 0.33),
    "alto": _cutoff("medio", "alto", 0.66),
}

# Cortes do modelo final (curva precisão-recall, item 5): se o JSON de
# resultados existir, usam-se os cortes do modelo; senão, o ponto médio.
try:
    with open(os.path.join(BASE, "modelo", "resultados_v2.json"), encoding="utf-8") as f:
        res_v2 = json.load(f)
    c = res_v2["itens"]["5_pipeline_calibracao"]["cortes"]
    cortes = {"medio": float(c["corte_medio"]), "alto": float(c["corte_alto"])}
    print(f"cortes do modelo v2 (resultados_v2.json): medio>={cortes['medio']} alto>={cortes['alto']}")
except Exception as e:
    print(f"AVISO: não foi possível ler os cortes de resultados_v2.json ({e}); usando ponto médio.")

# --- eventos ---
with open(os.path.join(BASE, "alagamentos.json"), encoding="utf-8") as f:
    events_raw = json.load(f)
events = []
for e in sorted(events_raw, key=lambda x: x["data"], reverse=True):
    events.append({
        "date": e["data"],
        "period": e.get("periodo", ""),
        "places": e.get("locais", ""),
        "rain24": e.get("chuva_24h_mm", ""),
        "rain48": e.get("chuva_48h_mm", ""),
        "desc": e.get("descricao", ""),
        "source": e.get("fonte", ""),
        "url": e.get("fonte_url", ""),
    })

# --- polígono do município (IBGE, malha 3501608) ---
def _douglas_peucker(pts, eps):
    """Simplificação de polígono (Douglas-Peucker), em graus."""
    if len(pts) <= 2:
        return pts
    def perp_dist(p, a, b):
        ax, ay = a
        bx, by = b
        px, py = p
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = perp_dist(pts[i], pts[0], pts[-1])
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        left = _douglas_peucker(pts[: idx + 1], eps)
        right = _douglas_peucker(pts[idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]

polygon = None
polygon_source = None
if os.path.exists(POLYGON_GEOJSON):
    with open(POLYGON_GEOJSON, encoding="utf-8") as f:
        geo = json.load(f)
    ring = geo["features"][0]["geometry"]["coordinates"][0]
    # [lat, lon], sem repetir o primeiro vértice no fim
    poly = [[round(lat, 6), round(lon, 6)] for lon, lat in ring]
    if poly[0] == poly[-1]:
        poly = poly[:-1]
    eps = 0.0005
    while len(poly) > MAX_POLYGON_VERTICES and eps < 0.05:
        poly = _douglas_peucker(poly, eps)
        eps *= 2
    polygon = poly
    polygon_source = ("IBGE malha municipal 3501608 "
                      "(servicodados.ibge.gov.br), baixado em 2026-12-09")
    print(f"polígono: {len(polygon)} vértices")
else:
    print("AVISO: polígono do IBGE não encontrado em "
          f"{POLYGON_GEOJSON}; data.js sai sem poligonoAmericana "
          "e o app usará o retângulo de limites.")

meta = {
    "points": len(points),
    "alto": counts["alto"],
    "medio": counts["medio"],
    "baixo": counts["baixo"],
    "eventos": len(events),
    "ancoras": len(anchors),
    "quilombo": [-22.7338350, -47.3297808],
    "centroCivico": [-22.7444125, -47.3320317],
    "modelo": "v2",
    "cortes": cortes,
}
if polygon is not None:
    meta["poligonoAmericana"] = polygon
    meta["poligonoFonte"] = polygon_source

data = {
    "meta": meta,
    "anchors": anchors,
    "points": points,
    "events": events,
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("/* Dados do modelo v2 — gerado de modelo/tabela_modelagem.csv,\n")
    f.write("   expansao/ancoras_alagamento.json e alagamentos.json.\n")
    f.write("   Ponto: [lat, lon, risco(0=baixo,1=medio,2=alto), prob, id, altitude_m,\n")
    f.write("           declividade_pct, distancia_rio_m, distancia_ancora_m, indice_ancora]\n")
    f.write("   Tabela v2: probabilidades out-of-fold, cortes pela curva precisão-recall. */\n")
    f.write("window.SITE_DATA = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

size = os.path.getsize(OUT)
print(f"OK: {OUT} | {size} bytes ({size/1024:.1f} KB) | pontos: {len(points)} "
      f"| alto {counts['alto']} / medio {counts['medio']} / baixo {counts['baixo']} "
      f"| ancoras: {len(anchors)} | eventos: {len(events)} "
      f"| cortes: medio>={cortes['medio']} alto>={cortes['alto']}")
