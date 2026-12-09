"""Grade fina de relevo de Americana-SP (expansao) — 40x30 = 1200 pontos.

Mesma fonte e metodo de get_relevo.py: tiles Terrarium (AWS Terrain Tiles,
base SRTM), zoom 13 (~17,6 m/pixel). Apenas a grade amostral e mais densa.
Saida: expansao/relevo_fino.csv e expansao/relevo_fino_stats.json
Fonte dos tiles: https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
Acesso: 08/12/2026
"""
import io
import json
import math
import requests
import numpy as np
from PIL import Image

Z = 13
LON_MIN, LON_MAX = -47.42, -47.19
LAT_MIN, LAT_MAX = -22.81, -22.68
NCOLS, NROWS = 40, 30


def lon_to_x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat_to_y(lat, z):
    s = math.sin(math.radians(lat))
    return (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * (2 ** z)


def fetch_tile(x, y, session):
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png"
    r = session.get(url, timeout=90)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    arr = np.asarray(im).astype(np.float64)
    return (arr[:, :, 0] * 256 + arr[:, :, 1] + arr[:, :, 2] / 256) - 32768


def main():
    session = requests.Session()
    session.headers.update({"User-Agent": "MuseResearch/1.0 (flood research)"})
    x0 = math.floor(lon_to_x(LON_MIN, Z))
    x1 = math.floor(lon_to_x(LON_MAX, Z))
    y0 = math.floor(lat_to_y(LAT_MAX, Z))
    y1 = math.floor(lat_to_y(LAT_MIN, Z))
    print(f"tiles x {x0}..{x1}, y {y0}..{y1} -> {(x1-x0+1)*(y1-y0+1)} tiles")
    nx, ny = (x1 - x0 + 1), (y1 - y0 + 1)
    mosaic = np.full((ny * 256, nx * 256), np.nan)
    for iy, ty in enumerate(range(y0, y1 + 1)):
        for ix, tx in enumerate(range(x0, x1 + 1)):
            tile = fetch_tile(tx, ty, session)
            mosaic[iy * 256:(iy + 1) * 256, ix * 256:(ix + 1) * 256] = tile
    print("mosaic shape", mosaic.shape, "nan:", int(np.isnan(mosaic).sum()))

    lat_c = (LAT_MIN + LAT_MAX) / 2
    m_per_px = 156543.03392 * math.cos(math.radians(lat_c)) / (2 ** Z)
    print(f"m/px = {m_per_px:.2f}")
    gy, gx = np.gradient(mosaic, m_per_px, m_per_px)
    slope_pct = np.sqrt(gx ** 2 + gy ** 2) * 100

    def px_to_lon(px):
        return (x0 + px / 256.0) / (2 ** Z) * 360.0 - 180.0

    def px_to_lat(py):
        n = math.pi * (1 - 2 * (y0 + py / 256.0) / (2 ** Z))
        return math.degrees(math.atan(math.sinh(n)))

    rows = []
    for i in range(NROWS):
        lat = LAT_MAX - (LAT_MAX - LAT_MIN) * (i + 0.5) / NROWS
        for j in range(NCOLS):
            lon = LON_MIN + (LON_MAX - LON_MIN) * (j + 0.5) / NCOLS
            fx = (lon_to_x(lon, Z) - x0) * 256
            fy = (lat_to_y(lat, Z) - y0) * 256
            px, py = int(round(fx)), int(round(fy))
            elev = float(mosaic[py, px])
            sl = float(slope_pct[py, px])
            rows.append({
                "ponto_id": f"F{i * NCOLS + j + 1:04d}",
                "latitude": round(lat, 5),
                "longitude": round(lon, 5),
                "altitude_m": round(elev, 1),
                "declividade_pct": round(sl, 2),
            })
    import csv
    with open("expansao/relevo_fino.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ponto_id", "latitude", "longitude", "altitude_m", "declividade_pct"])
        w.writeheader()
        w.writerows(rows)
    alts = np.array([r["altitude_m"] for r in rows])
    sls = np.array([r["declividade_pct"] for r in rows])
    stats = {
        "n_pontos": len(rows),
        "altitude_min_m": float(alts.min()),
        "altitude_max_m": float(alts.max()),
        "altitude_media_m": round(float(alts.mean()), 1),
        "altitude_mediana_m": float(np.median(alts)),
        "declividade_media_pct": round(float(sls.mean()), 2),
        "declividade_max_pct": float(sls.max()),
        "resolucao_m_por_pixel": round(m_per_px, 2),
        "grade": f"{NCOLS}x{NROWS}",
        "fonte": "AWS Terrain Tiles Terrarium (base SRTM), zoom 13",
        "fonte_url": "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
        "data_acesso": "08/12/2026",
    }
    with open("expansao/relevo_fino_stats.json", "w") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
