#!/usr/bin/env python3
"""Gera site/assets/data.js para o site estático do projeto de inundação
de Americana-SP, a partir dos dados locais (modelo retreinado pós-correção
do Centro Cívico). Uso: python3 build_site_data.py"""
import csv
import json
import os

BASE = "/home/hatch/workspace/projetos/inundacao-americana"
OUT = "/home/hatch/workspace/projetos/inundacao-americana-repo/site/assets/data.js"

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
assert len(anchors) == 14, len(anchors)

# --- pontos do modelo ---
points = []
with open(os.path.join(BASE, "modelo", "tabela_modelagem.csv"), encoding="utf-8") as f:
    for row in csv.DictReader(f):
        ancora = row["ancora_mais_proxima"].strip()
        if ancora not in anchor_idx:
            raise SystemExit(f"âncora desconhecida no CSV: {ancora!r}")
        points.append([
            round(float(row["latitude"]), 5),
            round(float(row["longitude"]), 5),
            RISK[row["risco"].strip()],
            round(float(row["prob_inundacao"]), 3),
            row["ponto_id"].strip(),
            round(float(row["altitude_m"]), 1),
            round(float(row["declividade_pct"]), 2),
            int(round(float(row["distancia_rio_m"]))),
            int(round(float(row["distancia_ancora_m"]))),
            anchor_idx[ancora],
        ])
assert len(points) == 1200, len(points)
counts = {r: sum(1 for p in points if p[2] == RISK[r]) for r in RISK}
assert counts == {"baixo": 1087, "medio": 53, "alto": 60}, counts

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
assert len(events) == 10, len(events)

data = {
    "meta": {
        "points": 1200,
        "alto": counts["alto"],
        "medio": counts["medio"],
        "baixo": counts["baixo"],
        "eventos": 10,
        "quilombo": [-22.7338350, -47.3297808],
        "centroCivico": [-22.7444125, -47.3320317],
    },
    "anchors": anchors,
    "points": points,
    "events": events,
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("/* Dados do modelo v1 (Random Forest) — gerado de modelo/tabela_modelagem.csv,\n")
    f.write("   expansao/ancoras_alagamento.json e alagamentos.json.\n")
    f.write("   Ponto: [lat, lon, risco(0=baixo,1=medio,2=alto), prob, id, altitude_m,\n")
    f.write("           declividade_pct, distancia_rio_m, distancia_ancora_m, indice_ancora] */\n")
    f.write("window.SITE_DATA = ")
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

size = os.path.getsize(OUT)
print(f"OK: {OUT} | {size} bytes ({size/1024:.1f} KB) | pontos: {len(points)} "
      f"| alto {counts['alto']} / medio {counts['medio']} / baixo {counts['baixo']} "
      f"| ancoras: {len(anchors)} | eventos: {len(events)}")
