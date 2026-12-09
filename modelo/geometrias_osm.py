"""Busca os traçados (geometria de linhas) das ruas citadas nos eventos de
alagamento e dos rios de Americana-SP no OpenStreetMap — item 3 (v2).

Por que não a Overpass API: em 09/12/2026, a partir deste ambiente,
overpass-api.de responde que as consultas estão banidas permanentemente
("permanently banned"), overpass.kumi.systems dá 429/timeout e
overpass.private.coffee devolve erro de banco de dados
("open64: 2 No such file or directory /opt/osm/db//osm3s_osm_base").
Caminho alternativo, com os mesmos dados OSM: Nominatim (busca o way id de
cada rua/rio) + API principal do OSM (`/api/0.6/way/{id}/full.json`, que
devolve os nós ordenados do way). Respeita 1 req/s no Nominatim.

Limitação honesta: o Nominatim devolve no máximo 50 resultados por busca e
só os segmentos que ele indexa com aquele nome. Uma rua longa pode ter
segmentos não retornados; por isso o JSON guarda quantos ways vieram de
cada busca, e o rótulo v2 usa também o buffer de 250 m ao redor do ponto
da âncora quando a rua não foi encontrada (documentado em rotulo_v2.py).

Saída: expansao/geometrias_osm.json
  {"ruas": {nome_curto: [[[lat, lon], ...], ...]},   # um item por way
   "rios": {nome: [[[lat, lon], ...], ...]},
   "fontes": {...}, "data_acesso": "09/12/2026", "metodo": ...}

Uso: .venv/bin/python modelo/geometrias_osm.py
"""
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXP, GEOMETRIAS_OSM_JSON
from geo_utils import carregar_ancoras

UA = {"User-Agent": "MuseResearch/1.0 (flood research, contato contatoraellpaiva@gmail.com)"}
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSM_API = "https://api.openstreetmap.org/api/0.6/way/{wid}/full.json"

# Âncoras que SÃO ruas (têm linha): as demais são pontos (prédio, parque,
# cemitério) e continuam como ponto no rótulo v2.
RUAS = [
    "Avenida Bandeirantes",
    "Rua Carioba",
    "Avenida da Saúde",
    "Avenida Brasil",
    "Rua Diogo de Faria",
    "Avenida Europa",
    "Rua Igaratá",
    "Rua Bahia",
    "Rua Anhanguera",
]

RIOS = [
    "Ribeirão do Quilombo",
    "Córrego Pylles",
    "Córrego do Parque",
    "Córrego Fazenda Angélica",
    "Córrego Recanto das Águas",
    "Córrego da Fazenda Santo Ângelo",
    "Rio Piracicaba",
    "Ribeirão Colombo",
]

# Bbox expandido de Americana: só entram vértices dentro dele (o Rio
# Piracicaba, por exemplo, tem centenas de km; só interessa o trecho junto
# ao limite norte do município).
BBOX = (-22.85, -47.50, -22.60, -47.10)  # lat_min, lon_min, lat_max, lon_max


def dentro_bbox(lat, lon):
    return BBOX[0] <= lat <= BBOX[2] and BBOX[1] <= lon <= BBOX[3]


def buscar_ways(nome, session):
    """Way ids do OSM para `nome` em Americana, via Nominatim."""
    r = session.get(NOMINATIM, params={
        "q": f"{nome}, Americana, SP, Brasil", "format": "json", "limit": 50,
    }, headers=UA, timeout=60)
    r.raise_for_status()
    ids = []
    for e in r.json():
        if e.get("osm_type") != "way":
            continue
        if "Americana" not in e.get("display_name", ""):
            continue
        wid = int(e["osm_id"])
        if wid not in ids:
            ids.append(wid)
    return ids


def buscar_way_geometria(wid, session):
    """Nós ordenados [(lat, lon)] e tags de um way, via API principal do OSM."""
    r = session.get(OSM_API.format(wid=wid), headers=UA, timeout=60)
    r.raise_for_status()
    data = r.json()
    nos = {el["id"]: (el["lat"], el["lon"])
           for el in data["elements"] if el["type"] == "node"}
    for el in data["elements"]:
        if el["type"] == "way":
            coords = [nos[n] for n in el["nodes"] if n in nos]
            return [c for c in coords if dentro_bbox(*c)], el.get("tags", {})
    return [], {}


def buscar_linhas(nomes, session, rotulo, tag_obrigatoria):
    """tag_obrigatoria: 'highway' para ruas, 'waterway' para rios.
    O Nominatim casa por nome e pode devolver uma rua com o nome de um rio
    (ex.: "Rua Rio Piracicaba" para a busca do Rio Piracicaba); a tag do way
    é a checagem que evita essa contaminação."""
    out, fontes = {}, {}
    for nome in nomes:
        try:
            ids = buscar_ways(nome, session)
        except Exception as e:
            print(f"[{rotulo}] {nome}: ERRO Nominatim ({e}); sem geometria")
            fontes[nome] = {"ways_encontrados": 0, "erro": str(e)[:120]}
            out[nome] = []
            continue
        time.sleep(1.1)  # política de uso do Nominatim: 1 req/s
        linhas = []
        descartados = []
        for wid in ids:
            try:
                coords, tags = buscar_way_geometria(wid, session)
            except Exception as e:
                print(f"[{rotulo}] {nome} way {wid}: ERRO OSM API ({e})")
                continue
            if tag_obrigatoria not in tags:
                descartados.append((wid, tags.get("name"), list(tags)[:4]))
                continue
            if len(coords) >= 2:
                linhas.append(coords)
            time.sleep(0.3)
        out[nome] = linhas
        n_pts = sum(len(l) for l in linhas)
        print(f"[{rotulo}] {nome}: {len(ids)} ways, {len(linhas)} linhas, {n_pts} vértices"
              + (f"; descartados sem tag {tag_obrigatoria}: {descartados}" if descartados else ""))
        fontes[nome] = {"ways_encontrados": len(ids),
                        "linhas_com_geometria": len(linhas),
                        "n_vertices": n_pts,
                        "descartados_sem_tag": [str(d) for d in descartados]}
    return out, fontes


def main():
    session = requests.Session()
    ruas, fontes_ruas = buscar_linhas(RUAS, session, "rua", "highway")
    rios, fontes_rios = buscar_linhas(RIOS, session, "rio", "waterway")
    resultado = {
        "ruas": {k: [[[round(lat, 6), round(lon, 6)] for lat, lon in linha]
                     for linha in v] for k, v in ruas.items()},
        "rios": {k: [[[round(lat, 6), round(lon, 6)] for lat, lon in linha]
                    for linha in v] for k, v in rios.items()},
        "fontes": {"ruas": fontes_ruas, "rios": fontes_rios},
        "metodo": ("Nominatim (way ids) + API principal do OSM "
                   "(/api/0.6/way/{id}/full.json). Overpass API indisponível "
                   "neste ambiente em 09/12/2026 (banimento em overpass-api.de, "
                   "429/timeout em kumi, erro de BD em private.coffee)."),
        "bbox_expandida": list(BBOX),
        "data_acesso": "09/12/2026",
        "licenca": "OpenStreetMap, ODbL",
    }
    with open(GEOMETRIAS_OSM_JSON, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False)
    print("salvo:", GEOMETRIAS_OSM_JSON)


if __name__ == "__main__":
    main()
