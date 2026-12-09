"""Incorpora as camadas da expansão (pasta expansao/) à planilha principal
dados-inundacao-americana.xlsx como abas novas, atualiza Fontes e README,
e regenera os CSVs (um por aba) em csv/ + o zip.

Uso: .venv/bin/python modelo/merge_expansao.py
"""
import csv
import json
import os
import zipfile

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(BASE, "expansao")
XLSX = os.path.join(BASE, "dados-inundacao-americana.xlsx")
CSV_DIR = os.path.join(BASE, "csv")
ZIP = os.path.join(BASE, "dados-inundacao-americana-csv.zip")
ACESSO = "08/12/2026"

HDR_FILL = PatternFill("solid", fgColor="1F4E78")
HDR_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=13)
WRAP = Alignment(wrap_text=True, vertical="top")


def add_sheet(wb, name, headers, rows, widths=None, title=None, freeze_row=None):
    ws = wb.create_sheet(name)
    r = 1
    if title:
        ws.cell(row=r, column=1, value=title).font = TITLE_FONT
        r += 2
    hdr_row = r
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=r, column=c, value=h)
        cell.font = HDR_FONT
        cell.fill = HDR_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in rows:
        r += 1
        for c, v in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=v).alignment = WRAP
    if widths:
        from openpyxl.utils import get_column_letter
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=freeze_row or hdr_row, column=1)
    return ws


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    wb = load_workbook(XLSX)

    # ---------- Relevo fino (1.200 pontos) ----------
    rel = read_csv(os.path.join(EXP, "relevo_fino.csv"))
    with open(os.path.join(EXP, "relevo_fino_stats.json")) as f:
        st = json.load(f)
    rows = [[rec["ponto_id"], float(rec["latitude"]), float(rec["longitude"]),
             float(rec["altitude_m"]), round(float(rec["declividade_pct"]), 2),
             "AWS Terrain Tiles (Terrarium, base SRTM)",
             "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
             ACESSO] for rec in rel]
    ws = add_sheet(
        wb, "Relevo_fino",
        ["ponto_id", "latitude", "longitude", "altitude_m", "declividade_pct",
         "fonte", "fonte_url", "data_acesso"], rows,
        widths=[10, 12, 12, 12, 16, 45, 68, 12],
        title="Relevo de Americana-SP — grade amostral fina 40 x 30 (1.200 pontos), SRTM via AWS Terrain Tiles (zoom 13, ~17,6 m/px)")
    r = ws.max_row + 2
    ws.cell(row=r, column=1, value="ESTATÍSTICAS DA GRADE FINA (1.200 pontos)").font = Font(bold=True, size=12)
    for label, val in [
        ("Altitude mínima (m)", st["altitude_min_m"]),
        ("Altitude máxima (m)", st["altitude_max_m"]),
        ("Altitude média (m)", st["altitude_media_m"]),
        ("Altitude mediana (m)", st["altitude_mediana_m"]),
        ("Declividade média (%)", st["declividade_media_pct"]),
        ("Declividade máxima (%)", st["declividade_max_pct"]),
        ("Resolução do tile (m/px)", st["resolucao_m_por_pixel"]),
    ]:
        r += 1
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        ws.cell(row=r, column=2, value=val)

    # ---------- Chuva diária de estação (INMET A726) ----------
    est = read_csv(os.path.join(EXP, "chuva_diaria_estacao.csv"))
    rows = [[rec["data"],
             round(float(rec["chuva_mm"]), 1) if rec["chuva_mm"] not in ("", None) else "",
             int(rec["horas_com_dados"]) if rec["horas_com_dados"] not in ("", None) else "",
             rec["estacao"], rec["fonte"],
             "https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip", ACESSO,
             "Dia sem leitura (chuva_mm em branco) NÃO significa que não choveu."]
            for rec in est]
    add_sheet(
        wb, "Chuva_diaria_estacao",
        ["data", "chuva_mm", "horas_com_dados", "estacao", "fonte", "fonte_url",
         "data_acesso", "observacao"], rows,
        widths=[12, 12, 16, 18, 26, 60, 12, 62],
        title="Chuva diária — estação INMET A726 PIRACICABA (30,2 km de Americana), 31/12/2020–30/11/2026")

    # ---------- Chuva diária CHIRPS ----------
    ch = read_csv(os.path.join(EXP, "chuva_diaria.csv"))
    rows = [[rec["data"], round(float(rec["chuva_mm"]), 2), rec["fonte"],
             "https://climateserv.servirglobal.net/api/", ACESSO]
            for rec in ch]
    add_sheet(
        wb, "Chuva_diaria",
        ["data", "chuva_mm", "fonte", "fonte_url", "data_acesso"], rows,
        widths=[12, 12, 32, 48, 12],
        title="Chuva diária — CHIRPS (média sobre polígono 0,1° x 0,1° centrado em Americana), 01/01/2021–30/09/2026")

    # ---------- Distância até o rio ----------
    dr = read_csv(os.path.join(EXP, "distancia_rios.csv"))
    rows = [[rec["ponto_id"], int(float(rec["distancia_rio_m"])), rec["rio_mais_proximo"],
             "Coordenadas dos rios: OpenStreetMap / Nominatim (aba Rios); distância haversine",
             "https://nominatim.openstreetmap.org/search", ACESSO,
             "Aproximação: cada rio é representado por UM ponto de referência, não pelo traçado completo."]
            for rec in dr]
    add_sheet(
        wb, "Distancia_rios",
        ["ponto_id", "distancia_rio_m", "rio_mais_proximo", "fonte", "fonte_url",
         "data_acesso", "observacao"], rows,
        widths=[10, 17, 32, 62, 48, 12, 62],
        title="Distância de cada ponto da grade fina até o curso d'água mais próximo (aproximação — rios como pontos de referência)")

    # ---------- Solos (amostra de 400 pontos) ----------
    so = read_csv(os.path.join(EXP, "solos_amostra.csv"))
    rows = [[rec["ponto_id"], float(rec["latitude"]), float(rec["longitude"]),
             rec["unidade"], rec["simbolo"], rec["legenda"], rec["ordem"],
             rec["subordem"], rec["grande_grupo"], rec["textura"],
             "IBGE BDIA (pedo_area, 1:250.000)",
             "https://geoservicos.ibge.gov.br/geoserver/BDIA/wms", ACESSO]
            for rec in so]
    ws = add_sheet(
        wb, "Solos",
        ["ponto_id", "latitude", "longitude", "unidade", "simbolo", "legenda",
         "ordem", "subordem", "grande_grupo", "textura", "fonte", "fonte_url",
         "data_acesso"], rows,
        widths=[10, 12, 12, 12, 10, 48, 14, 18, 16, 18, 32, 52, 12],
        title="Solos — amostra de 400 pontos (1 em cada 3 da grade fina), IBGE BDIA pedo_area (1:250.000)")
    resumo = read_csv(os.path.join(EXP, "solos.csv"))
    r = ws.max_row + 2
    ws.cell(row=r, column=1, value="RESUMO DAS UNIDADES NA AMOSTRA (400 pontos)").font = Font(bold=True, size=12)
    r += 1
    for c, h in enumerate(["unidade", "n_pontos_amostra", "pct_amostra"], start=1):
        cell = ws.cell(row=r, column=c, value=h)
        cell.font = HDR_FONT
        cell.fill = HDR_FILL
    for rec in resumo:
        r += 1
        ws.cell(row=r, column=1, value=rec["unidade"] or "Área Urbana")
        ws.cell(row=r, column=2, value=int(rec["n_pontos_amostra"]))
        ws.cell(row=r, column=3, value=float(rec["pct_amostra"]))

    # ---------- Fontes: acrescentar fontes da expansão ----------
    ws = wb["Fontes"]
    novas = [
        ("INMET — dados históricos (estação A726 PIRACICABA)",
         "https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip",
         "Chuva diária 31/12/2020–30/11/2026, estação automática A726 Piracicaba (30,2 km de Americana). 560 de 2.161 dias sem nenhuma leitura; sem dados em todo 2021.",
         "Estação INMET mais próxima de Americana; não existe estação do INMET em Americana. Usar a coluna horas_com_dados para filtrar dias válidos (ideal: só 24h).",
         ACESSO),
        ("CHIRPS diário — série completa (ClimateSERV)",
         "https://climateserv.servirglobal.net/api/",
         "Chuva diária 01/01/2021–30/09/2026 (2.099 dias), média sobre polígono 0,1°x0,1° centrado em Americana. Total 6.762,5 mm; máxima diária 103,33 mm (28/12/2022).",
         "Média de grade (~11 km), não medição pontual. CHIRPS final termina em 30/09/2026.",
         ACESSO),
        ("IBGE BDIA — Base Contínua de Pedologia (1:250.000)",
         "https://geoservicos.ibge.gov.br/geoserver/BDIA/wms",
         "Classes de solo de 400 pontos amostrados da grade fina (camada pedo_area): Latossolo Vermelho Acriférrico, Argissolo Vermelho-Amarelo Distrófico, Latossolo Vermelho Distrófico, Área Urbana e Corpo d'água.",
         "Escala regional 1:250.000; 'Área Urbana' não é solo — funciona como indicador de impermeabilização.",
         ACESSO),
        ("OpenStreetMap / Nominatim — geocodificação das âncoras de alagamento",
         "https://nominatim.openstreetmap.org/search",
         "Coordenadas das 14 ruas/locais de referência dos 10 eventos de alagamento (Av. Bandeirantes, Rua Carioba, Av. da Saúde, Av. Brasil, Centro Cívico, Mercado Municipal, Rodoviária, Parque Ecológico, Rua Diogo de Faria, Av. Europa, Rua Igaratá, Cemitério da Saudade, Rua Bahia, Rua Anhanguera), usadas na regra de rótulo do modelo v1.",
         "Âncoras são pontos únicos; as ruas são linhas — o raio de 800 m usado no rótulo é uma aproximação.",
         ACESSO),
        ("CEMADEN — Mapa Interativo (tentada, NÃO utilizada)",
         "https://mapainterativo.cemaden.gov.br/",
         "—",
         "Download de dados pluviométricos exige captcha e cadastro com envio de link; não acessível por script. Requer acesso manual pelo navegador. Um pluviômetro do CEMADEN em Americana seria a melhor fonte de chuva local.",
         ACESSO),
    ]
    for row in novas:
        ws.append(list(row))

    # ---------- README: acrescentar seção da expansão ----------
    ws = wb["README"]
    r = ws.max_row + 2
    linhas = [
        "EXPANSÃO DA BASE (08/12/2026) — camadas novas",
        "Relevo_fino — grade fina 40 x 30 (1.200 pontos), mesma fonte e método do relevo original (SRTM via AWS Terrain Tiles, zoom 13).",
        "Chuva_diaria_estacao — série diária da estação INMET A726 Piracicaba, a 30,2 km de Americana (não existe estação INMET em Americana). ATENÇÃO: 560 dias sem leitura; totais anuais de 2021, 2022, 2024 e 2025 estão subestimados. Em 26/10/2026 a estação marcou 0,0 mm enquanto Americana teve >100 mm e alagamentos — chuvas convectivas são muito localizadas.",
        "Chuva_diaria — série diária CHIRPS 01/01/2021–30/09/2026 (2.099 dias), média sobre Americana. É a série de chuva usada como referência no modelo v1.",
        "Distancia_rios — distância (haversine) de cada ponto da grade fina até o curso d'água mais próximo. APROXIMAÇÃO: cada rio é um único ponto de referência, não o traçado completo; a distância real até o leito é menor.",
        "Solos — amostra de 400 pontos (1 em cada 3 da grade fina) com a unidade de solo do IBGE BDIA (1:250.000). 'Área Urbana' (33,5% da amostra) não é solo; no modelo funciona como indicador de impermeabilização.",
        "MODELO v1 (pasta modelo/) — Random Forest treinado sobre a tabela de modelagem (1.200 pontos). Rótulo 'alagou' = ponto a até 800 m de um local de alagamento conhecido (14 âncoras geocodificadas) ou a até 500 m do ponto de referência do Ribeirão Quilombo. O rótulo é uma APROXIMAÇÃO por proximidade, não uma observação de campo por ponto — ver modelo/modelo_relatorio.md antes de usar o modelo para qualquer decisão.",
        "Limitação nova: a chuva (CHIRPS e estação) é uma série única para o município — as métricas de chuva são constantes para todos os pontos e NÃO entram como variável espacial no modelo v1; o modelo usa altitude, declividade, distância ao rio e solo.",
    ]
    for texto in linhas:
        ws.cell(row=r, column=1, value=texto).font = Font(bold=(texto.startswith("EXPANSÃO")))
        r += 1

    wb.save(XLSX)
    print("planilha atualizada:", XLSX, "| abas:", wb.sheetnames)

    # ---------- Regenerar CSVs (um por aba) ----------
    os.makedirs(CSV_DIR, exist_ok=True)
    for name in wb.sheetnames:
        ws = wb[name]
        rows = list(ws.iter_rows(values_only=True))
        header_idx = None
        for i, row in enumerate(rows):
            cells = [c for c in row if c is not None and str(c).strip() != ""]
            if len(cells) >= 3 and all(isinstance(c, str) for c in cells):
                header_idx = i
                break
        if header_idx is None:
            header_idx = 0
        data = rows[header_idx:]
        while data and all(c is None or str(c).strip() == "" for c in data[-1]):
            data.pop()
        out = os.path.join(CSV_DIR, f"{name}.csv")
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for row in data:
                w.writerow(["" if c is None else c for c in row])
        print(f"  {name}.csv -> {len(data)} linhas")

    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for name in wb.sheetnames:
            z.write(os.path.join(CSV_DIR, f"{name}.csv"), arcname=f"{name}.csv")
    print("zip atualizado:", ZIP)


if __name__ == "__main__":
    main()
