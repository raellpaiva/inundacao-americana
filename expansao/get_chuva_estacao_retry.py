"""Re-tentativa dos anos 2021 e 2024 da estacao INMET A726 (Piracicaba).

A primeira execucao falhou nesses dois anos por quebra de conexao no download
(ChunkedEncodingError / IncompleteRead). Este script baixa apenas esses anos,
com ate 4 tentativas e verificacao do tamanho, extrai o membro A726, agrega a
chuva diaria (hora local UTC-3) e MESCLA com o CSV ja existente
(expansao/chuva_diaria_estacao.csv), somando os valores dos dias de fronteira
(31/12) que aparecem parcialmente em dois arquivos anuais.
"""
import csv
import io
import os
import time
import zipfile
from datetime import datetime, timedelta

import requests

OUT = "expansao/chuva_diaria_estacao.csv"
YEARS = [2021, 2024]
BASE = "https://portal.inmet.gov.br/uploads/dadoshistoricos"


def download_zip(ano, path, tentativas=4):
    url = f"{BASE}/{ano}.zip"
    for t in range(1, tentativas + 1):
        try:
            print(f"[{ano}] tentativa {t}: {url}", flush=True)
            with requests.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length", 0))
                print(f"  tamanho esperado: {total/1e6:.1f} MB", flush=True)
                with open(path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            got = os.path.getsize(path)
            print(f"  baixado: {got/1e6:.1f} MB", flush=True)
            if total and got != total:
                raise IOError(f"tamanho divergente: esperado {total}, obtido {got}")
            return True
        except Exception as e:
            print(f"  !! tentativa {t} falhou: {type(e).__name__}: {e}", flush=True)
            if os.path.exists(path):
                os.remove(path)
            time.sleep(5)
    return False


def parse_daily(content_bytes):
    text = content_bytes.decode("latin-1", errors="replace")
    lines = text.splitlines()
    hdr_idx = next(i for i, ln in enumerate(lines) if ln.startswith("Data;"))
    header = [h.strip() for h in lines[hdr_idx].split(";")]
    prec_col = next(j for j, h in enumerate(header) if "PRECIPITA" in h.upper())
    daily, hours = {}, {}
    for ln in lines[hdr_idx + 1:]:
        if not ln.strip():
            continue
        parts = ln.split(";")
        if len(parts) < 3:
            continue
        try:
            dt_utc = datetime.strptime(
                f"{parts[0].strip()} {parts[1].strip().replace(' UTC', '')}",
                "%Y/%m/%d %H%M")
        except ValueError:
            continue
        dia = (dt_utc - timedelta(hours=3)).date().isoformat()
        v = parts[prec_col].strip().replace(",", ".") if prec_col < len(parts) else ""
        daily.setdefault(dia, 0.0)
        hours.setdefault(dia, 0)
        if v:
            try:
                daily[dia] += float(v)
                hours[dia] += 1
            except ValueError:
                pass
    return daily, hours


def main():
    existing = {}
    if os.path.exists(OUT):
        with open(OUT) as f:
            for r in csv.DictReader(f):
                existing[r["data"]] = (float(r["chuva_mm"]), int(r["horas_com_dados"]))
    print(f"dias ja existentes no CSV: {len(existing)}")
    for ano in YEARS:
        zip_path = f"/tmp/inmet_retry_{ano}.zip"
        ok = download_zip(ano, zip_path)
        if not ok:
            print(f"[{ano}] FALHOU apos todas as tentativas — registrado como ausente", flush=True)
            continue
        with zipfile.ZipFile(zip_path) as z:
            names = [n for n in z.namelist() if "A726" in n.upper() and n.lower().endswith(".csv")]
            print(f"[{ano}] membro: {names}", flush=True)
            content = z.read(names[0])
        daily, hours = parse_daily(content)
        print(f"[{ano}] dias parseados: {len(daily)}", flush=True)
        for d, v in daily.items():
            if d in existing:
                old_v, old_h = existing[d]
                existing[d] = (round(old_v + v, 1), old_h + hours[d])
            else:
                existing[d] = (round(v, 1), hours[d])
        os.remove(zip_path)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["data", "chuva_mm", "horas_com_dados", "estacao", "fonte"])
        for d in sorted(existing):
            v, h = existing[d]
            w.writerow([d, v, h, "A726-PIRACICABA", "INMET dadoshistoricos"])
    dias = sorted(existing)
    print(f"TOTAL: {len(dias)} dias, {dias[0]} a {dias[-1]}")
    # checagem de cobertura por ano
    from collections import Counter
    por_ano = Counter(d[:4] for d in dias)
    print("dias por ano:", dict(sorted(por_ano.items())))


if __name__ == "__main__":
    main()
