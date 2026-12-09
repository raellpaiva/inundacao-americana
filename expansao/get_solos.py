"""Amostragem de solos de Americana-SP via IBGE BDIA (WMS GetFeatureInfo).

Camada: BDIA:pedo_area (Base Continua de Pedologia do Brasil, escala 1:250.000,
Banco de Dados e Informacoes Ambientais - BDIA/IBGE).
Servico: https://geoservicos.ibge.gov.br/geoserver/BDIA/wms
Metodo: para cada ponto amostrado da grade fina de relevo, consulta
GetFeatureInfo num bbox pequeno centrado no ponto e registra a unidade de
mapeamento (simbolo e classe) retornada. Amostra: 1 em cada 3 pontos da grade
fina (400 pontos) — suficiente para identificar as unidades presentes e sua
participacao aproximada.
Saidas: expansao/solos_amostra.csv (ponto_id, latitude, longitude,
unidade_simbolo, classe_solo, fonte) e expansao/solos.csv (resumo por unidade).
Acesso: 08/12/2026
"""
import csv
import json
import time
from collections import Counter

import requests

WMS = "https://geoservicos.ibge.gov.br/geoserver/BDIA/wms"
LAYER = "BDIA:pedo_area"


def query_point(session, lat, lon, tries=3):
    # bbox de ~200 m ao redor do ponto; pixel central (50,50) de 100x100
    d = 0.001  # ~110 m
    params = {
        "service": "WMS", "version": "1.1.1", "request": "GetFeatureInfo",
        "layers": LAYER, "query_layers": LAYER,
        "info_format": "application/json",
        "bbox": f"{lon-d},{lat-d},{lon+d},{lat+d}",
        "width": "100", "height": "100", "x": "50", "y": "50",
        "srs": "EPSG:4326",
    }
    for t in range(tries):
        try:
            r = session.get(WMS, params=params, timeout=45)
            if r.status_code != 200:
                time.sleep(1)
                continue
            d_json = r.json()
            feats = d_json.get("features", [])
            if not feats:
                return None, None, "sem feicao"
            props = feats[0].get("properties", {})
            return props, feats[0].get("id"), None
        except Exception as e:
            time.sleep(1)
            last = e
    return None, None, f"erro apos {tries} tentativas: {type(last).__name__}"


def main():
    pts = []
    with open("expansao/relevo_fino.csv") as f:
        for row in csv.DictReader(f):
            pts.append(row)
    sample = pts[::3]  # 400 pontos
    print(f"amostra: {len(sample)} de {len(pts)} pontos")
    session = requests.Session()
    session.headers.update({"User-Agent": "MuseResearch/1.0 (flood research)"})
    out_rows = []
    first_props = None
    for i, p in enumerate(sample):
        props, fid, err = query_point(session, float(p["latitude"]), float(p["longitude"]))
        if first_props is None and props:
            first_props = props
            print("EXEMPLO DE PROPRIEDADES:")
            for k, v in props.items():
                print(f"  {k} = {str(v)[:150]}")
        simbolo = ""
        classe = ""
        if props:
            # tenta chaves provaveis; registra todas as chaves no resumo
            simbolo = props.get("simbolo") or props.get("SIMBOLO") or props.get("letra_simbolo") or props.get("unidade") or ""
            classe = props.get("classe") or props.get("CLASSE") or props.get("nome") or props.get("descricao") or ""
            if not simbolo and not classe:
                # fallback: concatena valores nao geometricos
                classe = " | ".join(f"{k}={v}" for k, v in props.items())[:300]
        out_rows.append({
            "ponto_id": p["ponto_id"],
            "latitude": p["latitude"],
            "longitude": p["longitude"],
            "unidade_simbolo": simbolo,
            "classe_solo": classe,
            "feature_id": fid or "",
            "erro": err or "",
            "fonte": "IBGE BDIA pedo_area",
        })
        if (i + 1) % 50 == 0:
            print(f"  {i+1}/{len(sample)} consultados")
    with open("expansao/solos_amostra.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ponto_id", "latitude", "longitude",
                                          "unidade_simbolo", "classe_solo",
                                          "feature_id", "erro", "fonte"])
        w.writeheader()
        w.writerows(out_rows)
    ok = [r for r in out_rows if r["classe_solo"]]
    print(f"com classe: {len(ok)} / {len(out_rows)}")
    cnt = Counter((r["unidade_simbolo"], r["classe_solo"]) for r in ok)
    print("unidades encontradas:")
    for (s, c), n in cnt.most_common():
        print(f"  {n:4d} pts | {s} | {str(c)[:120]}")
    with open("expansao/solos_amostra_resumo.json", "w") as f:
        json.dump({
            "n_amostrados": len(out_rows),
            "n_com_classe": len(ok),
            "unidades": [{"simbolo": s, "classe": c, "n_pontos": n}
                         for (s, c), n in cnt.most_common()],
            "primeiro_exemplo_propriedades": first_props,
        }, f, indent=1, ensure_ascii=False)
    print("salvo: expansao/solos_amostra.csv")


if __name__ == "__main__":
    main()
