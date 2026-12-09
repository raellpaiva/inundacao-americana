"""Monta dados-inundacao-americana.xlsx a partir dos dados coletados em
~/workspace/projetos/inundacao-americana/ (CHIRPS, relevo SRTM/Terrarium,
Nominatim/OSM, MapBiomas, noticias locais)."""
import csv, json, os
from datetime import date
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "dados-inundacao-americana.xlsx")
ACESSO = "08/12/2026"

HDR_FILL = PatternFill("solid", fgColor="1F4E78")
HDR_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=13)
WRAP = Alignment(wrap_text=True, vertical="top")

def sheet(wb, name, headers, rows, widths=None, title=None):
    ws = wb.create_sheet(name)
    r = 1
    if title:
        ws.cell(row=r, column=1, value=title).font = TITLE_FONT
        r += 2
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=r, column=c, value=h)
        cell.font = HDR_FONT
        cell.fill = HDR_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in rows:
        r += 1
        for c, v in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.alignment = WRAP
    if widths:
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=r if False else 1, column=1)  # placeholder, set below
    return ws

def freeze(ws, row):
    ws.freeze_panes = ws.cell(row=row, column=1)

wb = Workbook()
wb.remove(wb.active)

# ---------------- Chuva mensal (CHIRPS) ----------------
rows = []
with open(os.path.join(BASE, "chirps_mensal.csv")) as f:
    for rec in csv.DictReader(f):
        rows.append([
            rec["mes_ano"], int(rec["ano"]), int(rec["mes"]),
            round(float(rec["chuva_total_mensal_mm"]), 1),
            int(rec["dias_com_dados"]), int(rec["dias_com_chuva"]),
            round(float(rec["max_diaria_mm"]), 1),
            "Ponto de grade CHIRPS (0,1° x 0,1°) centrado em Americana-SP",
            -22.74, -47.33,
            "CHIRPS diário (ClimateSERV API)",
            "https://climateserv.servirglobal.net/api/",
            ACESSO, "",
        ])
# meses sem dado CHIRPS (série final termina em 30/09/2026)
for mes_ano, ano, mes in [("2026-10", 2026, 10), ("2026-11", 2026, 11), ("2026-12", 2026, 12)]:
    rows.append([mes_ano, ano, mes, "não disponível", "", "", "",
                 "Ponto de grade CHIRPS (0,1° x 0,1°) centrado em Americana-SP",
                 -22.74, -47.33,
                 "CHIRPS diário (ClimateSERV API)",
                 "https://climateserv.servirglobal.net/api/",
                 ACESSO,
                 "CHIRPS final no ClimateSERV termina em 30/09/2026; out-dez/2026 ainda não publicados."])
hdr_chuva = ["mes_ano", "ano", "mes", "chuva_total_mensal_mm", "dias_com_dados",
             "dias_com_chuva", "max_diaria_mm", "ponto", "latitude", "longitude",
             "fonte", "fonte_url", "data_acesso", "observacao"]
ws = sheet(wb, "Chuva_mensal", hdr_chuva, rows,
           widths=[10, 7, 6, 22, 15, 15, 15, 55, 10, 10, 32, 48, 12, 62],
           title="Chuva mensal em Americana-SP — CHIRPS (grade 0,1° x 0,1°, centro -22,74 / -47,33)")
freeze(ws, 4)

# ---------------- Relevo ----------------
with open(os.path.join(BASE, "relevo_stats.json")) as f:
    st = json.load(f)
rows = []
with open(os.path.join(BASE, "relevo_pontos.csv")) as f:
    for rec in csv.DictReader(f):
        rows.append([rec["ponto_id"], float(rec["latitude"]), float(rec["longitude"]),
                     float(rec["altitude_m"]), round(float(rec["declividade_pct"]), 2),
                     "AWS Terrain Tiles (Terrarium, base SRTM)",
                     "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
                     ACESSO])
hdr_rel = ["ponto_id", "latitude", "longitude", "altitude_m", "declividade_pct",
           "fonte", "fonte_url", "data_acesso"]
ws = sheet(wb, "Relevo_pontos", hdr_rel, rows,
           widths=[10, 12, 12, 12, 16, 45, 68, 12],
           title="Relevo de Americana-SP — grade amostral 22 x 18 (396 pontos), SRTM via AWS Terrain Tiles (zoom 13, ~17,6 m/px)")
freeze(ws, 4)
# bloco de estatísticas logo abaixo dos dados
r = ws.max_row + 2
ws.cell(row=r, column=1, value="ESTATÍSTICAS DA GRADE (396 pontos)").font = Font(bold=True, size=12)
for label, val in [
    ("Altitude mínima (m)", st["altitude_min_m"]),
    ("Altitude máxima (m)", st["altitude_max_m"]),
    ("Altitude média (m)", st["altitude_media_m"]),
    ("Altitude mediana (m)", st["altitude_mediana_m"]),
    ("Declividade média (%)", st["declividade_media_pct"]),
    ("Declividade máxima (%)", st["declividade_max_pct"]),
    ("Resolução do tile (m/px)", st["resolucao_m_por_pixel"]),
    ("Extensão da grade (lon)", "-47,42 a -47,19"),
    ("Extensão da grade (lat)", "-22,81 a -22,68"),
]:
    r += 1
    ws.cell(row=r, column=1, value=label).font = Font(bold=True)
    ws.cell(row=r, column=2, value=val)

# ---------------- Rios ----------------
# nominatim_rios.json: {query: [resultados Nominatim]}; piracicaba_nominatim.json: lista de resultados
with open(os.path.join(BASE, "nominatim_rios.json")) as f:
    nom = json.load(f)

def pick(results, name):
    for r in results:
        if r.get("class") == "waterway" and r.get("name") == name:
            return r
    return None

def pick_first_waterway(results):
    for r in results:
        if r.get("class") == "waterway":
            return r
    return None

rios_rows = []
# Ribeirão do Quilombo — primeiro resultado em Americana
r = pick_first_waterway(nom["Ribeirão Quilombo, Americana, SP, Brasil"])
rios_rows.append(("Ribeirão do Quilombo", "ribeirão", r,
    "Americana-SP (ponto do rio no município)",
    "Principal curso d'água de Americana; transborda nas enchentes de 2026. Bacia inclui Campinas, Paulínia, Hortolândia, Sumaré, Nova Odessa e Americana.",
    "https://nominatim.openstreetmap.org/search?q=Ribeir%C3%A3o+Quilombo,+Americana,+SP,+Brasil&format=json"))
# Córregos urbanos — primeiro segmento de cada nome
corregos = nom["Córrego, Americana, SP, Brasil"]
for nome, regiao, obs in [
    ("Córrego do Parque", "Vila Medon, Centro, Americana-SP", "Córrego urbano de Americana."),
    ("Córrego Pylles", "Jardim Bela Vista, Centro, Americana-SP", "Córrego urbano de Americana."),
    ("Córrego Fazenda Angélica", "Jardim Nossa Senhora de Fátima, Americana-SP", "Córrego urbano de Americana."),
    ("Córrego Recanto das Águas", "Recanto das Águas, leste de Americana-SP", "Córrego urbano de Americana, próximo ao limite leste do município."),
    ("Córrego da Fazenda Santo Ângelo", "Nova Odessa-SP, próximo ao limite leste de Americana",
     "Curso d'água em Nova Odessa, vizinho ao limite leste de Americana; incluído como referência de drenagem regional."),
]:
    r = pick(corregos, nome)
    rios_rows.append((nome, "córrego", r, regiao, obs,
        "https://nominatim.openstreetmap.org/search?q=C%C3%B3rrego,+Americana,+SP,+Brasil&format=json"))
# Rio Piracicaba — busca própria (a busca em Americana só retornou a rua 'Rua Rio Piracicaba')
with open(os.path.join(BASE, "piracicaba_nominatim.json")) as f:
    pira = json.load(f)
r = pick_first_waterway(pira)
rios_rows.append(("Rio Piracicaba", "rio", r,
    "Ponto de referência do rio no OSM (trecho próximo a Piracicaba-SP)",
    "O ponto de referência retornado pelo OSM fica a oeste, fora de Americana. O traçado exato do rio junto ao limite norte de Americana NÃO foi verificado neste levantamento — não usar esta coordenada como 'ponto do rio em Americana'.",
    "https://nominatim.openstreetmap.org/search?q=Rio+Piracicaba,+S%C3%A3o+Paulo,+Brasil&format=json"))

NOM_URL = "https://nominatim.openstreetmap.org/search"
rows = []
for nome, tipo, rec, regiao, obs, url in rios_rows:
    rows.append([nome, tipo, float(rec["lat"]), float(rec["lon"]), regiao, obs,
                 "OpenStreetMap / Nominatim", url, ACESSO])
hdr_rios = ["nome", "tipo", "latitude", "longitude", "bairro_regiao", "observacao",
            "fonte", "fonte_url", "data_acesso"]
ws = sheet(wb, "Rios", hdr_rios, rows,
           widths=[32, 12, 14, 14, 48, 80, 28, 85, 12],
           title="Rios e córregos de Americana-SP — ponto de referência de cada curso d'água (OpenStreetMap / Nominatim)")
freeze(ws, 4)

# ---------------- Uso do solo (MapBiomas) ----------------
mb_csv = os.path.join(BASE, "mapbiomas_americana.csv")
mb_meta = os.path.join(BASE, "mapbiomas_meta.json")
mb_url = "https://mapbiomas.org/"
if os.path.exists(mb_meta):
    with open(mb_meta) as f:
        mb_url = json.load(f).get("source_url", mb_url)
hdr_uso = ["classe_id", "classe", "categoria", "ano", "area_ha", "percentual", "fonte", "fonte_url", "data_acesso"]
rows = []
if os.path.exists(mb_csv):
    with open(mb_csv) as f:
        recs = list(csv.DictReader(f))
    # identifica colunas (nomes exatos do agrobr)
    cols = recs[0].keys()
    ano_col = "ano" if "ano" in cols else next((c for c in cols if "ano" in c.lower()), None)
    area_col = "area_ha" if "area_ha" in cols else next((c for c in cols if "area" in c.lower()), None)
    classe_col = "classe" if "classe" in cols else next((c for c in cols if "classe" in c.lower() or "class" in c.lower()), None)
    classe_id_col = "classe_id" if "classe_id" in cols else None
    nivel_col = "nivel_0" if "nivel_0" in cols else None
    anos = sorted({int(r[ano_col]) for r in recs})
    ano_ref = anos[-1]
    tot = sum(float(r[area_col]) for r in recs if int(r[ano_col]) == ano_ref)
    for r in recs:
        if int(r[ano_col]) == ano_ref:
            area = float(r[area_col])
            rows.append([r.get(classe_id_col, "") if classe_id_col else "", r.get(classe_col, ""),
                         r.get(nivel_col, "") if nivel_col else "",
                         ano_ref, round(area, 2), round(100 * area / tot, 2) if tot else "",
                         "MapBiomas Coleção 11 (agrobr)",
                         mb_url, ACESSO])
    rows.sort(key=lambda x: -x[3] if isinstance(x[3], (int, float)) else 0)
    uso_titulo = (f"Uso do solo em Americana-SP — MapBiomas Coleção 11, ano de referência {ano_ref} "
                  f"(área total {tot:,.0f} ha; classes ordenadas por área)")
else:
    rows = [["não encontrado", "não encontrado", "não encontrado", "não encontrado", "não encontrado", "não encontrado",
             "MapBiomas Coleção 11",
             "https://mapbiomas.org/",
             ACESSO]]
    uso_titulo = ("Uso do solo em Americana-SP — MapBiomas (NÃO OBTIDO: ver Fontes e README)")
ws = sheet(wb, "Uso_do_solo", hdr_uso, rows,
           widths=[12, 42, 18, 8, 14, 12, 32, 70, 12], title=uso_titulo)
freeze(ws, 4)
if not os.path.exists(mb_csv):
    r = ws.max_row + 2
    ws.cell(row=r, column=1, value="Motivo: o download dos dados municipais do MapBiomas Coleção 11 não foi concluído nesta sessão (ver aba Fontes e README).").font = Font(bold=True)

# ---------------- Alagamentos ----------------
with open(os.path.join(BASE, "alagamentos.json")) as f:
    alags = json.load(f)
hdr_alg = ["evento_id", "data", "periodo", "locais", "descricao",
           "chuva_24h_mm", "chuva_48h_mm", "fonte", "fonte_url", "data_acesso"]
rows = []
for a in alags:
    rows.append([a["evento_id"], a["data"], a.get("periodo", ""), a["locais"], a["descricao"],
                 a.get("chuva_24h_mm", ""), a.get("chuva_48h_mm", ""),
                 a["fonte"], a["fonte_url"], ACESSO])
ws = sheet(wb, "Alagamentos", hdr_alg, rows,
           widths=[16, 20, 42, 110, 110, 14, 14, 70, 85, 12],
           title="Histórico de alagamentos e enchentes em Americana-SP (eventos verificados em notícias e comunicados oficiais)")
freeze(ws, 4)

# ---------------- Fontes ----------------
fontes = [
    ("CHIRPS (chuva por satélite)", "https://climateserv.servirglobal.net/api/",
     "Chuva diária 01/01/2021–30/09/2026, média sobre polígono 0,1°x0,1° centrado em Americana (-22,74; -47,33). Documentação da API: https://raw.githubusercontent.com/SERVIR/ClimateSERV/master/docs/api.rst",
     "CHIRPS final no ClimateSERV termina em 30/09/2026; out–dez/2026 ainda não publicados."),
    ("AWS Terrain Tiles — Terrarium (relevo)", "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
     "Altitude e declividade, grade 22x18 (396 pontos), zoom 13 (~17,6 m/px). Tiles gerados pelo projeto Tilezen/Joerd a partir de dados de elevação (SRTM para o Brasil).",
     "Ver https://github.com/tilezen/joerd"),
    ("OpenStreetMap / Nominatim (rios e córregos)", "https://nominatim.openstreetmap.org/search",
     "Coordenadas de referência de Ribeirão do Quilombo, Rio Piracicaba e córregos urbanos de Americana.",
     "Overpass API estava indisponível (IP bloqueado / instâncias com erro); usada busca por nome no Nominatim. O curso do Rio Piracicaba junto a Americana não foi pinpointado."),
    ("MapBiomas Coleção 11 (uso do solo)", mb_url,
     "Percentuais de uso e cobertura do solo de Americana-SP (ano de referência na aba Uso_do_solo).",
     "Dados obtidos via pacote agrobr (https://agrobr.dev/docs/api/mapbiomas/)." if os.path.exists(mb_csv) else "Download não concluído nesta sessão — ver README."),
    ("Prefeitura de Americana — comunicado 26/10/2026", "https://www.americana.sp.gov.br/americana-index.php?a=noticiac37415",
     "Alagamentos de 24–26/10/2026 (Ribeirão Quilombo); >100 mm em 24h; Sosu suspendeu atendimento.",
     "Comunicado oficial da Prefeitura."),
    ("Prefeitura de Americana — comunicado 25/11/2026", "https://www.americana.sp.gov.br/americana-index.php?a=noticiac37679",
     "Alagamentos de 24–26/11/2026; 9+ pontos de alagamento; 59,4 mm desde 24/11; Sosu suspendeu atendimento 25 e 26/11.",
     "Comunicado oficial da Prefeitura."),
    ("PodEmFocoNews — 07/12/2026", "https://podemfoconews.com.br/quilombo-alagamentos-americana/",
     "Alagamentos de 06–07/12/2026; 95,8 mm em 24h e 126,3 mm em 48h; lista detalhada de ruas; Centro Cívico; Sosu atingida pela 4ª vez em 2026.",
     "Matéria local verificada por abertura da página."),
    ("Correio Metropolitano (cm.com.br) — 07/12/2026", "https://www.cm.com.br/nacional/sao-paulo/campinas/regiao-de-campinas/2026/12/341357-chuvas-provocam-alagamentos-e-interdicoes-em-3-cidades-da-rmc.html",
     "Alagamentos de 06–07/12/2026; 95,8 mm em 24h; Quilombo transbordou; Sosu e Saúde suspenderam atendimento em 07/12.",
     "Matéria verificada por abertura da página."),
    ("Itatiba News — 08/12/2026", "https://itatibanews.com.br/regiao/rios-das-bacias-pcj-sobem-ate-379-metros-em-24-horas-e-transbordam-na-regiao",
     "Nível do Ribeirão Quilombo em Americana: 2,29 m → 5,33 m (15h de domingo a 16h de segunda); 95,8 mm em 24h; bairros Centro e Machadinho.",
     "Dados de monitoramento do Consórcio PCJ; matéria verificada por abertura da página."),
    ("Rede UTV — 26/11/2026 (reprodução EPTV/g1)", "https://redeutv.com.br/numero-de-desalojados-em-sumare-sobe-para-58-apos-enchentes-moradores-relatam-prejuizos-em-americana",
     "Alagamentos de 24–26/11/2026; 74 mm; 9 pontos; Rua Diogo de Faria (Vila Cordenonsi); base do Corpo de Bombeiros alagada; Defesa Civil: intensidade incomum em 6 anos.",
     "Reproduz material EPTV/g1; página aberta e verificada."),
    ("TV Canal Ricos — 07/12/2026 (reprodução do balanço do g1)", "https://www.canalricos.com.br/news/viewAuto/estragos-vias-interditadas-1-mil-desalojados-e-2-mil-casas-afetadas-veja-o-balanco-das-chuvas-nas-regioes-de-campinas-e-piracicaba",
     "Balanço regional das chuvas de dez/2026 (1.062 desalojados, 2 mil casas afetadas); referência à chuva de 23/12/2022; Defesa Civil estadual: temporal mais intenso desde 2022.",
     "Página aberta e verificada."),
    ("TVR Campinas — blog, jan/2012 (reprodução EPTV)", "https://tvrnoticias.blogspot.com/2012/01/chuva-derruba-arvore-em-campinas-e.html",
     "Temporal de 09/01/2012: carro arrastado pela enxurrada em Americana e caiu no Rio Piracicaba.",
     "Blog local reproduzindo EPTV; página aberta e verificada."),
    ("TVR Campinas — blog, nov/2013 (reprodução G1/O Liberal)", "https://tvrnoticias.blogspot.com/2013/11/temporal-causa-queda-de-arvores-e.html",
     "Temporal de 19/11/2013: Avenida Brasil alagada em Americana; casal ilhado com o carro e resgatado; 20+ quedas de árvore.",
     "Blog local reproduzindo G1 Campinas e O Liberal (foto de O Liberal); página aberta e verificada."),
    ("Wikinotícias — 01/11/2023", "https://pt.wikinews.org/wiki/Temporais_marcam_o_Halloween_no_interior_de_SP",
     "Temporal de 31/10/2023: 30 mm em 40 min (Defesa Civil); alagamento temporário na Avenida da Saúde; galho de árvore na rede elétrica na Rua das Magnólias (Cidade Jardim II).",
     "Cita EPTV/g1 e TodoDia (31/10/2023); página aberta e verificada."),
    ("Prefeitura de Americana — comunicado 29/01/2026", "https://www.americana.sp.gov.br/americana-index.php?a=noticia&id=35228",
     "Temporal de 28/01/2026: 62 mm em ~1h20 (Defesa Civil); Av. da Saúde nº 526 com asfalto desprendido; Cemitério da Saudade; quadras de tênis do Centro Cívico alagadas.",
     "Comunicado oficial da Prefeitura; página aberta e verificada."),
    ("Keller Stocco — 29/01/2026 (reprodução)", "https://kellerstocco.com.br/prefeito-chico-vistoria-locais-atingidos-pelo-temporal/",
     "Mesmo temporal de 28/01/2026 (62 mm em 1h20); confirma a data da publicação (29/01/2026).",
     "Reproduz o comunicado da Prefeitura; página aberta e verificada."),
    ("Prefeitura de Campinas (prefeituradecampinas.org) — 02/02/2026", "https://www.prefeituradecampinas.org/chuva-provoca-alagamentos-e-quedas-de-arvores-na-regiao-de-campinas/",
     "Temporal de 01/02/2026: 35,8 mm em menos de 1h (Defesa Civil); alagamentos na Av. da Saúde (rodoviária), Av. Brasil (Rua das Paineiras), Rua Igaratá e Parque Ecológico.",
     "Site prefeituradecampinas.org NÃO é o portal oficial da Prefeitura de Campinas; mesmo texto reproduzido pelo Encontra Campinas. Data confirmada pelo CHIRPS (39,8 mm em 01/02, 0,0 mm em 02/02). Página aberta e verificada."),
    ("Encontra Campinas — 02/02/2026", "https://www.encontracampinas.com/chuva-provoca-alagamentos-e-quedas-de-arvores-na-regiao-de-campinas/",
     "Mesmo temporal de 01/02/2026 (35,8 mm em menos de 1h); mesmos locais de alagamento em Americana.",
     "Reproduz a mesma matéria; conteúdo conferido via busca."),
    ("SM em Foco — 12/09/2026", "https://smemfoco.com/noticia/chuva-alerta-severo-temporais-campinas-piracicaba",
     "Alerta severo da Defesa Civil em 12/09/2026; temporal da madrugada de sábado (12) com alagamentos em Americana (54 mm em 7h, segundo O Jornal RMC).",
     "Página aberta e verificada (data de publicação 12/09/2026)."),
    ("O Jornal RMC — set/2026", "https://ojornalrmc.com.br/americana-registra-54mm-de-chuva-em-7h-e-sofre-alagamentos/",
     "Temporal de 12/09/2026: 54 mm em 7h; 115 mm nos 2 dias anteriores; alagamentos na Rodoviária (Av. da Saúde), Av. Bandeirantes (Ribeirão Quilombo), ruas Anhanguera, Diogo de Faria e Carioba.",
     "Conteúdo conferido via resultado de busca; a página não abriu diretamente no navegador nesta sessão."),
    ("Câmara Municipal de Americana — requerimento ver. Jean Mizzoni (dez/2026)", "https://www.camara-americana.sp.gov.br/Noticias/Details?id=14689",
     "Cita a Defesa Civil: ~54 mm em 7h e 179 mm em 72h nas chuvas recentes; lista áreas afetadas (Av. Bandeirantes, ruas Carioba, Anhanguera, Francisco Manoel, Diogo de Faria, Centro, Jardim Santana, Chácara Machadinho, Cordenonsi).",
     "Documento oficial da Câmara; página aberta e verificada."),
    ("Prefeitura de Americana — comunicado 26/11/2026 (monitoramento)", "https://www.americana.sp.gov.br/americana-index.php?a=noticiac37689",
     "Monitoramento dos alagamentos de 24–26/11/2026 em 26/11: 74,4 mm desde 24/11; lista de interdições (Av. Bandeirantes, Av. Europa, Rua Anhanguera, Viaduto João Batista de Oliveira Romano, Centro Cívico).",
     "Comunicado oficial da Prefeitura; conteúdo conferido via busca."),
]
hdr_fon = ["fonte", "url", "o_que_forneceu", "observacao", "data_acesso"]
rows = [[f[0], f[1], f[2], f[3], ACESSO] for f in fontes]
ws = sheet(wb, "Fontes", hdr_fon, rows,
           widths=[42, 95, 95, 75, 12],
           title="Fontes — URL exata e data de acesso (08/12/2026) de cada fonte usada")
freeze(ws, 4)

# ---------------- README ----------------
ws = wb.create_sheet("README")
ws.column_dimensions["A"].width = 130
lines = [
    ("BASE DE DADOS — PREVISÃO DE INUNDAÇÕES EM AMERICANA-SP", TITLE_FONT),
    ("", None),
    ("Objetivo: base inicial para um modelo de Machine Learning que prevê áreas suscetíveis a inundação em Americana-SP. "
     "Gerada em 08/12/2026. Todas as abas trazem coluna de fonte (URL exata) e data de acesso.", None),
    ("", None),
    ("ABA POR ABA", Font(bold=True, size=12)),
    ("Chuva_mensal — totais mensais de chuva (mm) de 01/2021 a 09/2026, CHIRPS por satélite, média sobre polígono de 0,1°x0,1° centrado em Americana (-22,74; -47,33). "
     "Colunas: mês/ano, total mensal, dias com dados, dias com chuva (>0 mm), máxima diária. Out–dez/2026 estão marcados como 'não disponível' porque o CHIRPS final no ClimateSERV termina em 30/09/2026.", None),
    ("Relevo_pontos — grade amostral de 396 pontos (22x18) sobre o município, com altitude (m) e declividade (%), a partir de tiles Terrarium (base SRTM), zoom 13 (~17,6 m/px). "
     "Estatísticas da grade estão no fim da aba: altitude 503–658 m (média 574,8 m); declividade média 8,23%, máxima 30,16%.", None),
    ("Rios — Ribeirão do Quilombo, Rio Piracicaba e 5 córregos urbanos, com coordenadas de um ponto de referência cada (OpenStreetMap/Nominatim). "
     "ATENÇÃO: o ponto do Rio Piracicaba é o ponto de referência do OSM, distante de Americana; o traçado exato do rio junto ao limite norte de Americana não foi verificado.", None),
    ("Uso_do_solo — percentuais das classes de uso e cobertura do solo de Americana-SP, MapBiomas Coleção 11, ano de referência indicado na aba. "
     "Se a aba estiver marcada como NÃO OBTIDO, o download não foi concluído nesta sessão — ver 'O que ficou faltando' abaixo.", None),
    ("Alagamentos — 10 eventos verificados: 09/01/2012, 19/11/2013, 23/12/2022 (referência citada pela Defesa Civil estadual), 31/10/2023, 28/01/2026, 01/02/2026, 12/09/2026, 26/10/2026, 24–26/11/2026 e 06–07/12/2026 (chuvas mais recentes, incluindo a região do Centro Cívico). "
     "Cada evento traz data, locais (bairros/ruas), descrição, chuva acumulada quando informada e URL exata da fonte. Locais sem fonte confiável estão marcados como 'não confirmado'.", None),
    ("Fontes — URL exata e data de acesso de cada fonte usada, com o que cada uma forneceu.", None),
    ("", None),
    ("COMO O DADO FOI OBTIDO", Font(bold=True, size=12)),
    ("Chuva: API ClimateSERV (CHIRPS diário, datatype 0, operação 5 = média sobre polígono). 2.099 valores diários baixados e agregados por mês. "
     "Anuais: 2021: 918 mm; 2022: 1.120 mm; 2023: 1.452 mm; 2024: 1.151 mm; 2025: 1.111 mm; 2026 (jan–set): 1.011 mm. Média 2021–2025: 1.150 mm. Dezembro de 2022 foi o mês mais chuvoso (297,6 mm; máxima diária de 103,3 mm).", None),
    ("Relevo: mosaico de tiles Terrarium (AWS, formato PNG com elevação codificada em RGB), amostrado em grade regular; declividade calculada pelo gradiente do mosaico (diferenças centrais).", None),
    ("Rios: busca por nome na API Nominatim do OpenStreetMap. A API Overpass estava indisponível neste ambiente (IP bloqueado na instância principal; espelhos com erro de banco de dados).", None),
    ("Uso do solo: pacote Python agrobr, função mapbiomas.cobertura (nível município, UF SP, Americana, coleção 11).", None),
    ("Alagamentos: comunicados oficiais da Prefeitura de Americana e matérias locais (PodEmFocoNews, Correio Metropolitano, Itatiba News, Rede UTV, TV Canal Ricos, Wikinotícias, SM em Foco, O Jornal RMC, Câmara Municipal) e blogs locais reproduzindo EPTV/g1 (TVR Campinas) — páginas abertas e conferidas em 08/12/2026. As datas dos eventos de 01/02/2026 e 12/09/2026 foram cruzadas com a série diária CHIRPS da própria base.", None),
    ("", None),
    ("O QUE FICOU FALTANDO / LIMITAÇÕES IMPORTANTES", Font(bold=True, size=12)),
    ("1. Chuva de out–dez/2026 (CHIRPS): o CHIRPS final no ClimateSERV termina em 30/09/2026. Para os meses mais recentes, usar dados da estação INMET/CEMADEN mais próxima ou o CHIRPS preliminar (não incluído).", None),
    ("2. Chuva é média de grade (0,1° ≈ 11 km), não de estação pluviométrica dentro da cidade. A estação INMET/CEMADEN mais próxima não foi incluída — pode ser acrescentada depois (BDMEP/INMET).", None),
    ("3. Relevo: grade amostral de ~17,6 m/px (zoom 13). Para modelar ruas específicas, o ideal é o MDE SRTM/TOPODATA de 30 m (ou o MDE do IBGE) com o traçado viário — a grade atual serve como variável de altitude/declividade por ponto, não como mapa de rua.", None),
    ("4. Rio Piracicaba: traçado exato junto a Americana não verificado; não usar a coordenada da aba Rios como 'ponto do rio em Americana'.", None),
    ("5. Alagamentos: histórico ampliado para 10 eventos verificados (2012, 2013, 2022, 2023 e 6 em 2026), mas ainda sem série completa de ocorrências — nem todo alagamento vira notícia. A Defesa Civil municipal pode ter registros adicionais. Não foi encontrado evento de 2024 com fonte verificável, e o 'Ano Novo de 2023' citado pela Defesa Civil estadual não foi confirmado para Americana (CHIRPS registra 0,0 mm em 01/01/2023).", None),
    ("6. Uso do solo: ver a aba Uso_do_solo; se não obtido, baixar manualmente em https://mapbiomas.org/ (Coleção 11, município de Americana-SP).", None),
    ("7. O rótulo 'alagou / não alagou' por ponto só existe para os eventos listados; o modelo precisará de mais rótulos (ou de dados de ocorrência da Defesa Civil) para treinar bem.", None),
    ("", None),
    ("SUGESTÃO DE USO NO MODELO", Font(bold=True, size=12)),
    ("Variáveis por ponto (features): altitude, declividade, distância ao Ribeirão Quilombo (ou ao córrego mais próximo), classe de uso do solo (urbano/impermeável), chuva acumulada 24h/48h/30 dias antes do evento. "
     "Rótulo (target): 1 se o ponto/bairro consta na aba Alagamentos para aquele evento, 0 caso contrário. Começar com um classificador simples (ex.: Random Forest) e validar com os 6 eventos de 2026.", None),
    ("", None),
    ("REGRAS DESTA BASE", Font(bold=True, size=12)),
    ("Nenhum dado foi inventado: onde não havia dado, está escrito 'não encontrado' / 'não disponível' / 'não confirmado'. "
     "Valores de chuva e relevo são os valores reais baixados das fontes, com no máximo arredondamento de exibição (1 casa decimal na chuva, 2 na declividade).", None),
]
r = 1
for text, font in lines:
    c = ws.cell(row=r, column=1, value=text)
    c.alignment = WRAP
    if font:
        c.font = font
    r += 1

wb.save(OUT)
print("OK:", OUT)
print("abas:", wb.sheetnames)
