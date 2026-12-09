"""Chuva diaria da estacao INMET A726 (Piracicaba-SP), 2021-2026.

Estacao automatica INMET mais proxima de Americana-SP: A726 PIRACICABA,
lat -22.70305555, lon -47.62333332, a 30,2 km do centro de Americana
(-22.7392, -47.3316). Catalogo publico: https://apitempo.inmet.gov.br/estacoes/T
Fonte dos dados: ZIPs anuais publicos do INMET
https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip
(membro INMET_SP_A726_*.CSV, dados horarios, precipitacao em mm).
Agregacao diaria em hora local (UTC-3): soma das 24 leituras horarias do dia.
Acesso: 08/12/2026. Saida: expansao/chuva_diaria_estacao.csv
"""
import csv
import io
import json
import os
import re
import zipfile
from datetime import datetime, timedelta

import requests

OUT_DIR = "expansao"
YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
BASE = "https://portal.inmet.gov.br/uploads/dadoshistoricos"


def download_zip(ano, path):
    url = f"{BASE}/{ano}.zip"
    print(f"baixando {url} ...", flush=True)
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length", 0))
        print(f"  tamanho: {total/1e6:.1f} MB", flush=True)
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    print(f"  salvo em {path}", flush=True)


def extract_station_member(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if "A726" in n.upper() and n.lower().endswith(".csv")]
        print(f"  membros A726 no ZIP: {names}", flush=True)
        if not names:
            return None
        return z.read(names[0])


def parse_daily(content_bytes):
    """Retorna dict data_local -> chuva_mm (soma horaria), e n. de horas com dado."""
    text = content_bytes.decode("latin-1", errors="replace")
    lines = text.splitlines()
    # localiza o cabecalho de dados (linha que comeca com 'Data;')
    hdr_idx = None
    for i, ln in enumerate(lines):
        if ln.startswith("Data;"):
            hdr_idx = i
            break
    if hdr_idx is None:
        raise ValueError("cabecalho 'Data;' nao encontrado")
    header = [h.strip() for h in lines[hdr_idx].split(";")]
    # coluna de precipitacao horaria (cabecalho com acentos: PRECIPITAÇÃO TOTAL...)
    prec_col = None
    for j, h in enumerate(header):
        if "PRECIPITA" in h.upper():
            prec_col = j
            break
    print(f"  colunas: {header}", flush=True)
    print(f"  coluna precipitacao: {prec_col} ({header[prec_col] if prec_col is not None else 'N/A'})", flush=True)
    daily = {}
    hours = {}
    for ln in lines[hdr_idx + 1:]:
        if not ln.strip():
            continue
        parts = ln.split(";")
        if len(parts) < 3:
            continue
        data_str = parts[0].strip()
        hora_str = parts[1].strip().replace(" UTC", "")
        try:
            # formato real do CSV: data AAAA/MM/DD, hora HHMM (ex.: 2024/01/01; 0000 UTC)
            dt_utc = datetime.strptime(f"{data_str} {hora_str}", "%Y/%m/%d %H%M")
        except ValueError:
            continue
        dt_local = dt_utc - timedelta(hours=3)
        dia = dt_local.date().isoformat()
        val = None
        if prec_col is not None and prec_col < len(parts):
            v = parts[prec_col].strip().replace(",", ".")
            if v:
                try:
                    val = float(v)
                except ValueError:
                    val = None
        daily.setdefault(dia, 0.0)
        hours.setdefault(dia, 0)
        if val is not None:
            daily[dia] += val
            hours[dia] += 1
    return daily, hours


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    all_daily = {}
    all_hours = {}
    meta = {"estacao": "A726 - PIRACICABA", "latitude": -22.70305555,
            "longitude": -47.62333332, "distancia_km_americana": 30.2,
            "anos": {}}
    for ano in YEARS:
        zip_path = f"/tmp/inmet_{ano}.zip"
        try:
            download_zip(ano, zip_path)
            content = extract_station_member(zip_path)
            if content is None:
                print(f"  !! membro A726 nao encontrado no ZIP {ano}", flush=True)
                meta["anos"][ano] = "membro A726 ausente no ZIP"
                continue
            daily, hours = parse_daily(content)
            meta["anos"][ano] = {"dias_com_dados": len(daily),
                                 "primeiro_dia": min(daily) if daily else None,
                                 "ultimo_dia": max(daily) if daily else None}
            for d, v in daily.items():
                all_daily[d] = all_daily.get(d, 0.0) + v
                all_hours[d] = all_hours.get(d, 0) + hours[d]
            print(f"  {ano}: {len(daily)} dias", flush=True)
        except Exception as e:
            print(f"  !! ERRO {ano}: {type(e).__name__}: {e}", flush=True)
            meta["anos"][ano] = f"ERRO: {type(e).__name__}: {e}"
        finally:
            if os.path.exists(zip_path):
                os.remove(zip_path)
    out = os.path.join(OUT_DIR, "chuva_diaria_estacao.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["data", "chuva_mm", "horas_com_dados", "estacao", "fonte"])
        for d in sorted(all_daily):
            w.writerow([d, round(all_daily[d], 1), all_hours[d], "A726-PIRACICABA",
                        "INMET dadoshistoricos"])
    meta["n_dias"] = len(all_daily)
    meta["primeiro_dia"] = min(all_daily) if all_daily else None
    meta["ultimo_dia"] = max(all_daily) if all_daily else None
    with open(os.path.join(OUT_DIR, "chuva_diaria_estacao_meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print(json.dumps(meta, indent=1))
    print("salvo:", out)


if __name__ == "__main__":
    main()
