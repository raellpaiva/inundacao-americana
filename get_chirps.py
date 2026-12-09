"""Baixa chuva diária CHIRPS (via ClimateSERV API) para um polígono sobre Americana-SP.

Fonte: ClimateSERV / SERVIR (CHIRPS v2.0, datatype 0, diário desde 1981).
API docs: https://raw.githubusercontent.com/SERVIR/ClimateSERV/master/docs/api.rst
Base URL: https://climateserv.servirglobal.net/api/
Polígono: quadrado de 0.1° x 0.1° centrado em Americana-SP (lon -47.33, lat -22.74).
Período: 01/01/2021 a 30/11/2026 (CHIRPS final tem ~1 mês de defasagem; dez/2026 ainda
não disponível na versão final).
Operação: 5 = média espacial sobre o polígono; intervaltype 0 = diário.
"""
import json
import time
import requests

BASE = "https://climateserv.servirglobal.net/api/"
# Quadrado centrado em Americana-SP (centro ~ -47.3316, -22.7392)
GEOM = {
    "type": "Polygon",
    "coordinates": [[
        [-47.38, -22.69],
        [-47.28, -22.69],
        [-47.28, -22.79],
        [-47.38, -22.79],
        [-47.38, -22.69],
    ]],
}
PARAMS = {
    "datatype": 0,  # Global CHIRPS
    "begintime": "01/01/2021",
    "endtime": "11/30/2026",
    "intervaltype": 0,  # diário
    "operationtype": 5,  # média
    "geometry": json.dumps(GEOM).replace(" ", ""),
}

print("Submitting CHIRPS request...")
r = requests.post(BASE + "submitDataRequest/", params=PARAMS, timeout=120)
r.raise_for_status()
job_id = json.loads(r.text)[0]
print("Job ID:", job_id)

for i in range(60):
    time.sleep(10)
    p = requests.get(BASE + "getDataRequestProgress/", params={"id": job_id}, timeout=60)
    try:
        prog = float(p.text)
    except ValueError:
        prog = -1
    print(f"[{i}] progress: {prog}")
    if prog >= 100:
        break
    if prog < 0:
        print("Progress error, response:", p.text[:500])
        break

d = requests.get(BASE + "getDataFromRequest/", params={"id": job_id}, timeout=120)
d.raise_for_status()
data = d.json()
n = len(data.get("data", []))
print("Granules returned:", n)
with open("chirps_daily.json", "w") as f:
    json.dump(data, f)
if n:
    print("First:", data["data"][0])
    print("Last:", data["data"][-1])
