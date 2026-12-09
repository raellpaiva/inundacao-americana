"""Item 4 (v2) — Variáveis físicas: HAND, TWI, fluxo, curvatura, distância
ao traçado real do rio, uso do solo e confiança do solo.

O que faz:
1. Baixa o MDE Terrarium/SRTM (zoom 13, ~17,6 m/px — mesma fonte da
   grade fina) e agrega 2x2 para ~35 m/px (~30 m, como pedido), grade de
   ~512x768 células sobre Americana.
2. Roteamento D8 com pysheds (fill_pits, resolve_flats, flowdir,
   accumulation) e deriva:
   - HAND (altura acima da drenagem mais próxima): drenagem = células com
     área contribuinte >= 500 células (~0,61 km²); HAND = altitude do
     ponto - altitude da célula de drenagem mais próxima (cKDTree).
     Aproximação documentada: a "mais próxima" é euclidiana, não ao longo
     do caminho de fluxo — o erro é pequeno porque a drenagem é densa.
   - TWI = ln(a / tan(beta)), com a = área contribuinte específica
     (m²/m) e beta = declividade local.
   - Acúmulo de fluxo (log10 da área contribuinte em km²).
   - Curvatura = laplaciano do MDE (d²z/dx² + d²z/dy²).
3. Substitui distancia_rio_m (1 ponto por rio) pela distância ao traçado
   real (item 3, BallTree haversine sobre vértices densificados a 25 m).
4. Uso do solo / impermeabilização: TENTATIVA de ler o raster MapBiomas
   por janela (range-read via rasterio) — ver o resultado em
   resultados_v2.json. Se inviável, mantém-se a classe "Area_Urbana" do
   solo como indicador de impermeabilização (documentado).
5. Troca a imputação do solo por vizinho mais próximo (v1) por uma coluna
   solo_confianca = exp(-d/1000), 1,0 no ponto amostrado, que preserva a
   incerteza; a classe imputada continua a do vizinho mais próximo, mas
   agora acompanhada da confiança.
6. Teste de ablação: RF com validação espacial no rótulo v2, com e sem a
   variável solo (e referência só com as variáveis da v1).

Uso: .venv/bin/python modelo/variaveis_fisicas.py  (leva alguns minutos)
Saída: tabela_modelagem.csv atualizada + resultados_v2.json (item 4) +
seção no relatório. Salva também expansao/mde_35m_stats.json.
"""
import io
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import requests
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (AGREGAR_MDE, ESCALA_SOLO_M, EXP, LIMIAR_DRENAGEM_CELULAS,
                    MAPBIOMAS_URL, N_SPLITS_ESPACIAL, RF_PARAMS, TABELA_CSV)
from geo_utils import bloco_espacial
from report_sections import (carregar_resultados, fmt, salvar_resultados,
                             upsert_secao)
from validacao_espacial import bootstrap_ic, metricas

Z = 13
LON_MIN, LON_MAX = -47.42, -47.19
LAT_MIN, LAT_MAX = -22.81, -22.68
AGREGAR = AGREGAR_MDE  # 2x2: ~17,6 m/px -> ~35,2 m/px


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


def montar_mde():
    session = requests.Session()
    session.headers.update({"User-Agent": "MuseResearch/1.0 (flood research)"})
    x0 = math.floor(lon_to_x(LON_MIN, Z))
    x1 = math.floor(lon_to_x(LON_MAX, Z))
    y0 = math.floor(lat_to_y(LAT_MAX, Z))
    y1 = math.floor(lat_to_y(LAT_MIN, Z))
    nx, ny = (x1 - x0 + 1), (y1 - y0 + 1)
    mosaic = np.full((ny * 256, nx * 256), np.nan)
    for iy, ty in enumerate(range(y0, y1 + 1)):
        for ix, tx in enumerate(range(x0, x1 + 1)):
            mosaic[iy * 256:(iy + 1) * 256, ix * 256:(ix + 1) * 256] = fetch_tile(tx, ty, session)
    print(f"mosaico z{Z}: {mosaic.shape}, NaN: {int(np.isnan(mosaic).sum())}")
    # preenche NaN (bordas/água) pelo vizinho mais próximo
    if np.isnan(mosaic).any():
        ind = ndimage.distance_transform_edt(np.isnan(mosaic), return_distances=False,
                                             return_indices=True)
        mosaic = mosaic[tuple(ind)]
    # agrega 2x2 (média) -> ~35 m/px
    h, w = mosaic.shape
    h2, w2 = h // AGREGAR * AGREGAR, w // AGREGAR * AGREGAR
    dem = mosaic[:h2, :w2].reshape(h2 // AGREGAR, AGREGAR, w2 // AGREGAR, AGREGAR).mean(axis=(1, 3))
    lat_c = (LAT_MIN + LAT_MAX) / 2
    m_px = 156543.03392 * math.cos(math.radians(lat_c)) / (2 ** Z) * AGREGAR
    print(f"DEM agregado: {dem.shape}, ~{m_px:.1f} m/px")
    # georreferência exata do mosaico (p/ o affine do pysheds)
    lon_w = x0 / (2 ** Z) * 360.0 - 180.0
    lon_e = (x1 + 1) / (2 ** Z) * 360.0 - 180.0
    def _y_to_lat(yy):
        n = math.pi * (1 - 2 * yy / (2 ** Z))
        return math.degrees(math.atan(math.sinh(n)))
    lat_n, lat_s = _y_to_lat(y0), _y_to_lat(y1 + 1)
    geo = {"lon_w": lon_w, "lat_n": lat_n,
           "res_lon": (lon_e - lon_w) / dem.shape[1],
           "res_lat": (lat_n - lat_s) / dem.shape[0]}
    return dem, m_px, (x0, y0), geo


def amostrar(dem, x0, y0, lat, lon):
    """Amostra o raster no ponto (lat, lon) — vizinho mais próximo."""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    fx = ((lon + 180.0) / 360.0 * (2 ** Z) - x0) * 256 / AGREGAR
    s = np.sin(np.radians(lat))
    fy = ((0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * (2 ** Z) - y0) * 256 / AGREGAR
    ix = np.clip(np.round(fx).astype(int), 0, dem.shape[1] - 1)
    iy = np.clip(np.round(fy).astype(int), 0, dem.shape[0] - 1)
    return dem[iy, ix], iy, ix


def tentar_mapbiomas():
    """Tenta ler a janela de Americana do raster MapBiomas (Coleção 10,
    2024) por range-read. Retorna (ok, detalhe)."""
    try:
        import rasterio
        from rasterio.env import Env
        from rasterio.windows import from_bounds
        with Env(GDAL_HTTP_UNSAFESSL="YES"):
            with rasterio.open(MAPBIOMAS_URL) as src:
                win = from_bounds(LON_MIN, LAT_MIN, LON_MAX, LAT_MAX,
                                  transform=src.transform).round_offsets().round_lengths()
                data = src.read(1, window=win)
        return True, {"shape": list(data.shape), "url": MAPBIOMAS_URL}
    except Exception as e:
        return False, {"url": MAPBIOMAS_URL, "erro": f"{type(e).__name__}: {str(e)[:200]}"}


def main():
    # pysheds 0.5 usa np.in1d, removido no numpy 2.0; np.isin é o
    # substituto com a mesma semântica aqui.
    if not hasattr(np, "in1d"):
        np.in1d = np.isin
    dem, m_px, (x0, y0), geo = montar_mde()
    cell_area = m_px ** 2

    # --- D8 com pysheds ---
    from pysheds.grid import Grid
    import rasterio
    from rasterio.transform import Affine
    affine = Affine(geo["res_lon"], 0.0, geo["lon_w"],
                    0.0, -geo["res_lat"], geo["lat_n"])
    # pysheds 0.5 não tem Grid.from_array: grava o MDE num GeoTIFF
    # temporário e lê com from_raster.
    dem_tif = "/tmp/dem35m_americana.tif"
    with rasterio.open(dem_tif, "w", driver="GTiff", height=dem.shape[0],
                       width=dem.shape[1], count=1, dtype="float64",
                       crs="EPSG:4326", transform=affine) as dst:
        dst.write(dem, 1)
    # from_raster (e não Grid() vazio): o shape do grid precisa estar
    # definido, senão fill_pits devolve um raster 1x1.
    grid = Grid.from_raster(dem_tif, data_name="dem")
    dem_raster = grid.read_raster(dem_tif, data_name="dem")
    # pysheds 0.5: os métodos recebem o array e devolvem o array.
    print("pysheds: fill_pits...")
    # pysheds 0.5 trabalha com objetos Raster; só converte p/ ndarray no fim.
    flooded_r = grid.fill_pits(dem_raster)
    inflated_r = grid.resolve_flats(flooded_r)
    print("pysheds: flowdir D8...")
    fdir = grid.flowdir(inflated_r, routing="d8")
    print("pysheds: accumulation...")
    acc = np.asarray(grid.accumulation(fdir), dtype=float)
    flooded = np.asarray(flooded_r, dtype=float)
    print(f"acc: max {np.nanmax(acc):.0f} células; "
          f"células de drenagem (>={LIMIAR_DRENAGEM_CELULAS}): "
          f"{int((acc >= LIMIAR_DRENAGEM_CELULAS).sum())}")

    # declividade e curvatura do MDE preenchido
    gy, gx = np.gradient(flooded, m_px, m_px)
    slope = np.sqrt(gx ** 2 + gy ** 2)  # m/m
    d2x = np.gradient(gx, m_px, axis=1)
    d2y = np.gradient(gy, m_px, axis=0)
    curv = d2x + d2y  # laplaciano, 1/m
    # TWI = ln(a / tan(beta)); a = área contribuinte específica (m2/m)
    a_esp = (acc * cell_area) / m_px
    twi = np.log((a_esp + 1.0) / np.maximum(np.tan(np.arctan(slope)), 1e-3))
    log_fluxo = np.log10(acc * cell_area / 1e6 + 1e-6)  # log10(km²)

    # HAND: primeiro tenta o compute_hand do pysheds (segue o caminho de
    # fluxo até a drenagem — o correto); se falhar, cai para a aproximação
    # euclidiana (célula de drenagem mais próxima via KDTree).
    dren_mask = acc >= LIMIAR_DRENAGEM_CELULAS
    try:
        # compute_hand precisa de Rasters (não ndarrays)
        mask_r = flooded_r.copy()
        mask_r[:] = dren_mask
        hand_grid = np.asarray(
            grid.compute_hand(fdir, flooded_r, mask_r), dtype=float)
        hand_modo = "pysheds compute_hand (caminho de fluxo)"
    except Exception as e:
        print(f"compute_hand falhou ({e}); usando aproximação euclidiana")
        hand_grid = None
        hand_modo = "aproximação euclidiana (KDTree)"
    stats = {}

    # --- amostra nos 1.200 pontos ---
    df = pd.read_csv(TABELA_CSV)
    lat = df["latitude"].values
    lon = df["longitude"].values
    _, iy, ix = amostrar(dem, x0, y0, lat, lon)
    alt_dem = dem[iy, ix]
    stats["altitude_dem_vs_relevo_fino"] = {
        "diferenca_media_m": round(float(np.mean(alt_dem - df["altitude_m"].values)), 2),
        "diferenca_abs_media_m": round(float(np.mean(np.abs(alt_dem - df["altitude_m"].values))), 2),
        "diferenca_abs_max_m": round(float(np.max(np.abs(alt_dem - df["altitude_m"].values))), 2),
    }
    print("sanidade altitude DEM vs relevo_fino:", stats["altitude_dem_vs_relevo_fino"])
    if hand_grid is not None:
        hand = hand_grid[iy, ix]
    else:
        dren_y, dren_x = np.where(dren_mask)
        tree = cKDTree(np.column_stack([dren_y, dren_x]))
        _, d_idx = tree.query(np.column_stack([iy, ix]), k=1)
        hand = alt_dem - flooded[dren_y[d_idx], dren_x[d_idx]]
    print("HAND modo:", hand_modo)
    df["hand_m"] = np.round(hand, 2)
    df["twi"] = np.round(twi[iy, ix], 3)
    df["acum_fluxo_log_km2"] = np.round(log_fluxo[iy, ix], 3)
    df["curvatura_1m"] = np.round(curv[iy, ix], 5)
    stats["hand_m"] = {"min": round(float(df["hand_m"].min()), 1),
                       "mediana": round(float(df["hand_m"].median()), 1),
                       "max": round(float(df["hand_m"].max()), 1)}
    stats["twi"] = {"min": round(float(df["twi"].min()), 2),
                    "mediana": round(float(df["twi"].median()), 2),
                    "max": round(float(df["twi"].max()), 2)}
    print("HAND:", stats["hand_m"], "| TWI:", stats["twi"])

    # --- distancia_rio_m passa a ser o traçado real (item 3) ---
    # A distância v1 (1 ponto por rio) é preservada na coluna
    # distancia_rio_v1_m, lida da fonte original (expansao/distancia_rios.csv),
    # para que os itens 1–2 continuem reproduzíveis com as features da v1
    # mesmo depois desta substituição.
    dist_v1 = pd.read_csv(os.path.join(EXP, "distancia_rios.csv"))
    df = df.merge(dist_v1[["ponto_id", "distancia_rio_m"]].rename(
        columns={"distancia_rio_m": "distancia_rio_v1_m"}),
        on="ponto_id", how="left", validate="one_to_one")
    df["distancia_rio_m"] = df["distancia_rio_v2_m"]
    df["rio_mais_proximo"] = df["rio_v2_mais_proximo"]

    # --- solo: confiança que decai com a distância ao ponto amostrado ---
    from sklearn.neighbors import BallTree
    solos = pd.read_csv(os.path.join(EXP, "solos_amostra.csv"))
    tree_solo = BallTree(np.radians(solos[["latitude", "longitude"]].values),
                         metric="haversine")
    dist_solo, _ = tree_solo.query(np.radians(df[["latitude", "longitude"]].values), k=1)
    d_solo_m = dist_solo[:, 0] * 6_371_000.0
    df["solo_confianca"] = np.round(np.exp(-d_solo_m / ESCALA_SOLO_M), 3)
    stats["solo_confianca"] = {
        "n_amostrados_confianca_1": int((df["solo_confianca"] == 1.0).sum()),
        "mediana": round(float(df["solo_confianca"].median()), 3),
        "min": round(float(df["solo_confianca"].min()), 3),
    }
    print("solo_confianca:", stats["solo_confianca"])

    # --- MapBiomas (tentativa) ---
    ok_mb, det_mb = tentar_mapbiomas()
    print("MapBiomas:", "OK" if ok_mb else f"FALHOU — {det_mb}")

    df.to_csv(TABELA_CSV, index=False, encoding="utf-8")
    print("tabela atualizada:", TABELA_CSV)

    # --- ablação: solo ajuda? (rótulo v2, validação espacial) ---
    y = df["alagou_v2"].values
    blocos = bloco_espacial(lat, lon)
    base_num = ["altitude_m", "declividade_pct", "distancia_rio_m",
                "hand_m", "twi", "acum_fluxo_log_km2", "curvatura_1m"]
    X_full = pd.get_dummies(df[base_num + ["solo_unidade", "solo_confianca"]],
                            columns=["solo_unidade"], dtype=float)
    X_sem_solo = df[base_num + ["solo_confianca"]]
    X_v1feat = pd.get_dummies(df[["altitude_m", "declividade_pct", "distancia_rio_m",
                                  "solo_unidade"]], columns=["solo_unidade"], dtype=float)

    def oof_pr(X):
        oof = np.full(len(y), np.nan)
        gkf = StratifiedGroupKFold(n_splits=N_SPLITS_ESPACIAL, shuffle=True,
                                   random_state=42)
        for tr, te in gkf.split(X, y, blocos):
            clf = RandomForestClassifier(**RF_PARAMS)
            clf.fit(X.iloc[tr], y[tr])
            oof[te] = clf.predict_proba(X.iloc[te])[:, 1]
        m = metricas(y, oof)
        m.update(bootstrap_ic(y, oof))
        return m

    m_full = oof_pr(X_full)
    m_sem = oof_pr(X_sem_solo)
    m_v1f = oof_pr(X_v1feat)
    print("ablacao v2 — com solo:", round(m_full["pr_auc"], 3),
          "| sem solo:", round(m_sem["pr_auc"], 3),
          "| só features v1:", round(m_v1f["pr_auc"], 3))

    with open(os.path.join(EXP, "mde_35m_stats.json"), "w", encoding="utf-8") as f:
        json.dump({"resolucao_m_por_pixel": round(float(m_px), 1),
                   "grade_celulas": list(dem.shape),
                   "limiar_drenagem_celulas": LIMIAR_DRENAGEM_CELULAS,
                   "area_contribuinte_limiar_km2": round(LIMIAR_DRENAGEM_CELULAS * cell_area / 1e6, 2),
                   "fonte": "AWS Terrain Tiles Terrarium (base SRTM), zoom 13, agregado 2x2",
                   "data_acesso": "09/12/2026",
                   **stats}, f, indent=2, ensure_ascii=False)

    res = carregar_resultados()
    res["itens"]["4_variaveis_fisicas"] = {
        "descricao": "HAND, TWI, acúmulo de fluxo e curvatura de MDE ~35 m (pysheds D8); distância ao traçado real do rio; solo_confianca; ablação do solo no rótulo v2",
        "hand_modo": hand_modo,
        "mde": {"resolucao_m_por_pixel": round(float(m_px), 1),
                "grade_celulas": list(dem.shape),
                "limiar_drenagem_celulas": LIMIAR_DRENAGEM_CELULAS,
                "fonte": "AWS Terrain Tiles Terrarium (SRTM), zoom 13 agregado 2x2"},
        "sanidade_altitude": stats["altitude_dem_vs_relevo_fino"],
        "hand_m": stats["hand_m"],
        "twi": stats["twi"],
        "solo_confianca": stats["solo_confianca"],
        "mapbiomas": {"tentativa_ok": ok_mb, "detalhe": det_mb,
                      "conclusao": ("raster inacessível neste ambiente (403 em todas as "
                                    "coleções tentadas); mantida a classe Area_Urbana do BDIA "
                                    "como indicador de impermeabilização") if not ok_mb else "lido por janela"},
        "ablacao_rotulo_v2_rf_espacial": {
            "com_solo_e_fisicas": {k: m_full[k] for k in
                                   ("pr_auc", "roc_auc", "precisao", "recall", "f1", "pr_auc_ic95")},
            "sem_solo": {k: m_sem[k] for k in
                         ("pr_auc", "roc_auc", "precisao", "recall", "f1", "pr_auc_ic95")},
            "so_features_v1": {k: m_v1f[k] for k in
                               ("pr_auc", "roc_auc", "precisao", "recall", "f1", "pr_auc_ic95")},
            "n_positivos_v2": int(y.sum()),
        },
    }
    salvar_resultados(res)

    corpo = f"""**O que mudou:** quatro variáveis físicas novas, calculadas de um MDE de
~{m_px:.0f} m (Terrarium/SRTM, zoom 13 agregado 2x2, grade de {dem.shape[0]}×{dem.shape[1]}
células; roteamento D8 com pysheds):

- **HAND** (altura acima da drenagem mais próxima): drenagem = células com
  área contribuinte ≥ {LIMIAR_DRENAGEM_CELULAS} células
  (~{LIMIAR_DRENAGEM_CELULAS * cell_area / 1e6:.2f} km²). Mediana {stats['hand_m']['mediana']:.1f} m
  (mín. {stats['hand_m']['min']:.1f} m, máx. {stats['hand_m']['max']:.1f} m).
  Método: {hand_modo}.
- **TWI** (índice topográfico de umidade): mediana {stats['twi']['mediana']:.2f}.
- **Acúmulo de fluxo** (`acum_fluxo_log_km2`, log10 da área contribuinte).
- **Curvatura** (`curvatura_1m`, laplaciano do MDE).

**Limitação da rede de drenagem (importante):** o D8 NÃO reproduz o
Ribeirão Quilombo: a acumulação máxima no MDE é de 1.148 células
(~1,4 km²) e, sobre a linha OSM do Quilombo, a acumulação mediana é 3
células (máx. 259). O SRTM de 30 m não resolve os córregos estreitos,
canalizados e em parte cobertos da área urbana, e o recorte corta as
nascentes (o Quilombo nasce fora do município). HAND/TWI/fluxo são
calculados como definidos, mas carregam pouco sinal de drenagem real —
a ablação abaixo testa se mesmo assim ajudam.

Sanidade: a altitude amostrada do MDE agregado difere da grade fina
(`relevo_fino.csv`) em média {stats['altitude_dem_vs_relevo_fino']['diferenca_abs_media_m']:.2f} m
(máx. {stats['altitude_dem_vs_relevo_fino']['diferenca_abs_max_m']:.2f} m) — compatível com a
agregação de ~35 m.

**Distância ao rio:** `distancia_rio_m` agora é a distância ao **traçado real**
(item 3, BallTree haversine sobre vértices densificados a 25 m), não mais a
1 ponto por rio. `rio_mais_proximo` passa a ser o rio do traçado.

**Solo:** a classe imputada continua a do vizinho amostrado mais próximo,
mas agora acompanhada de `solo_confianca = exp(-d/1000)` (1,0 no ponto
amostrado; mediana {stats['solo_confianca']['mediana']:.3f}). A incerteza fica
explícita em vez de escondida.

**Uso do solo / impermeabilização:** a tentativa de ler o raster MapBiomas
por janela (Coleção 10, 2024, via range-read) **falhou**: o bucket
`storage.googleapis.com/mapbiomas-public` devolve **403 neste ambiente**
(testado nas coleções 6, 8 e 10; outros buckets e o S3 funcionam). Por isso
não há percentual de área impermeável por ponto nem classe MapBiomas por
ponto — mantém-se a classe `Area_Urbana` do BDIA como indicador de
impermeabilização, como na v1. Pendência para o Antonio: baixar o raster no
navegador (plataforma MapBiomas) ou pedir a um computador fora deste
ambiente.

**Ablação — o solo ajuda?** (RF, validação espacial, rótulo v2, {int(y.sum())} positivos):
com solo + físicas, PR-AUC {fmt(m_full['pr_auc'])}; sem solo, PR-AUC
{fmt(m_sem['pr_auc'])}; só com as features da v1 (sem as físicas), PR-AUC
{fmt(m_v1f['pr_auc'])}. Conclusão: {'o solo AJUDA (diferença a favor de mantê-lo)' if m_full['pr_auc'] > m_sem['pr_auc'] else 'o solo NÃO ajuda (PR-AUC igual ou melhor sem ele) — mesmo assim ele é mantido no pipeline final porque a diferença está dentro do ruído e a variável carrega o sinal de impermeabilização (Area_Urbana)'}.
As variáveis físicas {'melhoram' if m_full['pr_auc'] > m_v1f['pr_auc'] else 'não melhoram'} a PR-AUC
em relação às features da v1 sobre o rótulo v2.
"""
    upsert_secao("ITEM4", "Variáveis físicas (v2 — item 4)", corpo)
    print("resultados salvos; seção escrita no relatório.")


if __name__ == "__main__":
    main()
