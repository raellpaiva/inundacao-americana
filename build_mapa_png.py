#!/usr/bin/env python3
"""Gera mapa estático (PNG) de Americana-SP com as áreas de risco coloridas
sobre o mapa real do OpenStreetMap (tiles costurados manualmente)."""
import io
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from PIL import Image

BASE = "/home/hatch/workspace/projetos/inundacao-americana"
ZOOM = 13
UA = {"User-Agent": "MusoFloodMap/1.0 (projeto educacional, contato: contatoraellpaiva@gmail.com)"}

def deg2num(lat, lon, z):
    lat_r = math.radians(lat)
    n = 2.0 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n)
    return x, y

def num2deg(x, y, z):
    n = 2.0 ** z
    lon = x / n * 360.0 - 180.0
    lat_r = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
    return math.degrees(lat_r), lon

df = pd.read_csv(f"{BASE}/modelo/tabela_modelagem.csv")
anchors = json.load(open(f"{BASE}/expansao/ancoras_alagamento.json"))

lat_min, lat_max = df["latitude"].min() - 0.01, df["latitude"].max() + 0.01
lon_min, lon_max = df["longitude"].min() - 0.01, df["longitude"].max() + 0.01

x0, y0 = deg2num(lat_max, lon_min, ZOOM)
x1, y1 = deg2num(lat_min, lon_max, ZOOM)
nx, ny = x1 - x0 + 1, y1 - y0 + 1
print(f"tiles: {nx}x{ny} = {nx*ny} (zoom {ZOOM})")

canvas = Image.new("RGB", (nx * 256, ny * 256))
for ix in range(nx):
    for iy in range(ny):
        url = f"https://tile.openstreetmap.org/{ZOOM}/{x0+ix}/{y0+iy}.png"
        r = requests.get(url, headers=UA, timeout=20)
        r.raise_for_status()
        tile = Image.open(io.BytesIO(r.content)).convert("RGB")
        canvas.paste(tile, (ix * 256, iy * 256))

# extent: lon/lat dos cantos do mosaico
lat_top, lon_left = num2deg(x0, y0, ZOOM)
lat_bot, lon_right = num2deg(x1 + 1, y1 + 1, ZOOM)

COLORS = {"baixo": "#2ca25f", "medio": "#e6b800", "alto": "#d73027"}
NAMES = {"baixo": "Risco baixo (1.090)", "medio": "Risco médio (49)", "alto": "Risco alto (61)"}

fig = plt.figure(figsize=(12, 10))
ax = fig.add_axes([0.07, 0.13, 0.90, 0.78])
ax.imshow(canvas, extent=[lon_left, lon_right, lat_bot, lat_top], aspect="auto", zorder=0)
for risk in ["baixo", "medio", "alto"]:
    sub = df[df["risco"] == risk]
    ax.scatter(sub["longitude"], sub["latitude"], s=16, c=COLORS[risk],
               edgecolors="white", linewidths=0.4, zorder=3, label=NAMES[risk])
ax.scatter([v[1] for v in anchors.values()], [v[0] for v in anchors.values()],
           marker="x", s=90, c="black", linewidths=1.6, zorder=4,
           label="Local de alagamento conhecido")
ax.scatter([-47.3297808], [-22.7338350], marker="*", s=320, c="#1f78d1",
           edgecolors="white", linewidths=0.8, zorder=5, label="Ribeirão Quilombo")
ax.set_xlim(lon_min, lon_max)
ax.set_ylim(lat_min, lat_max)
ax.set_xlabel("Longitude")
ax.set_ylabel("Latitude")
fig.suptitle("Mapa de suscetibilidade a inundação — Americana-SP\nModelo v1 (Random Forest) · 1.200 pontos",
             fontsize=14, fontweight="bold", y=0.97)
ax.legend(loc="upper right", fontsize=10, framealpha=0.95)
fig.text(0.07, 0.02,
        "Fontes: SRTM/Terrarium (relevo), OpenStreetMap/Nominatim (rios e locais de alagamento), IBGE BDIA (solos), CHIRPS (chuva).\n"
        "Rótulo v1 por proximidade (800 m de locais de alagamento conhecidos / 500 m do Ribeirão Quilombo). "
        "Não usar para decisões de moradia, obras ou evacuação.",
        fontsize=8, color="#333", va="bottom", ha="left")
out = f"{BASE}/mapa-risco-americana.png"
plt.savefig(out, dpi=200)
print("OK:", out)
