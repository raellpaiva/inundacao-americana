# Fontes da expansão da base de dados — Inundações em Americana-SP

Data de acesso de todas as fontes: **08/12/2026** (salvo indicação contrária).
Pasta: `workspace/projetos/inundacao-americana/expansao/`

## 1. Relevo fino — `relevo_fino.csv`

- **Fonte:** AWS Terrain Tiles, camada Terrarium (base SRTM), zoom 13 (~17,6 m/pixel)
- **URL base:** https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
- **Linhagem SRTM:** confirmada no repositório Tilezen/Joerd (documentado na base original)
- **Método:** mosaico de 28 tiles sobre o município; declividade por gradiente do mosaico
- **Script:** `get_relevo_fino.py` (adaptação de `../get_relevo.py`, mesma fonte e método da base original)

## 2. Chuva diária de estação — `chuva_diaria_estacao.csv`

- **Fonte:** INMET — Instituto Nacional de Meteorologia, ZIPs anuais públicos de dados históricos
- **URL base:** https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip
- **Catálogo de estações (para localizar a estação mais próxima):** https://apitempo.inmet.gov.br/estacoes/T
- **Estação usada:** A726 — PIRACICABA (automática, operante desde 25/09/2006), lat -22,70305555, lon -47,62333332, altitude 566,46 m — **30,2 km do centro de Americana** (-22,7392; -47,3316)
- **Por que Piracicaba:** é a estação automática do INMET mais próxima de Americana; a estação manual mais próxima fica a 239,7 km (Franca). Não existe estação do INMET em Americana.
- **Método:** extraído o membro `INMET_SE_SP_A726_PIRACICABA_*.CSV` de cada ZIP anual; agregação diária em hora local (UTC-3) somando as 24 leituras horárias de precipitação
- **Scripts:** `get_chuva_estacao.py`, `get_chuva_estacao_retry.py`
- **Metadados e lacunas:** `chuva_diaria_estacao_meta.json`

## 3. Chuva diária CHIRPS (alternativa) — `chuva_diaria.csv`

- **Fonte:** CHIRPS v2.0 via ClimateSERV / SERVIR (média espacial sobre polígono de 0,1° × 0,1° centrado em Americana)
- **API:** https://climateserv.servirglobal.net/api/ (docs: https://raw.githubusercontent.com/SERVIR/ClimateSERV/master/docs/api.rst)
- **Período:** 01/01/2021 a 30/09/2026 (CHIRPS final termina em 30/09/2026; out–dez/2026 ainda não publicados)
- **Arquivo original reutilizado:** `../chirps_daily.json` (baixado na construção da base original)
- **Observação:** média de grade (~11 km), não medição pontual; serve como alternativa/complemento à estação

## 4. Distância até o rio — `distancia_rios.csv`

- **Fonte das coordenadas dos rios:** aba `Rios` da planilha principal (`../dados-inundacao-americana.xlsx`), por sua vez de OpenStreetMap / Nominatim
  - Ribeirão do Quilombo: https://nominatim.openstreetmap.org/search?q=Ribeir%C3%A3o+Quilombo,+Americana,+SP,+Brasil&format=json
  - Córregos urbanos: https://nominatim.openstreetmap.org/search?q=C%C3%B3rrego,+Americana,+SP,+Brasil&format=json
  - Rio Piracicaba: https://nominatim.openstreetmap.org/search?q=Rio+Piracicaba,+S%C3%A3o+Paulo,+Brasil&format=json
- **Método:** distância haversine (fórmula do grande círculo, raio terrestre 6.371 km) de cada ponto da grade fina até o ponto de referência mais próximo, entre os 6 cursos d'água dentro/próximos de Americana. O Rio Piracicaba foi **excluído** do cálculo porque seu ponto de referência fica a oeste, fora de Americana (conforme observação da própria aba Rios).
- **Limitação:** cada rio é representado por UM único ponto de referência; a distância é uma aproximação (ver `expansao_resumo.md`)

## 5. Solos — `solos.csv` e `solos_amostra.csv`

- **Fonte:** IBGE — Banco de Dados e Informações Ambientais (BDIA), Base Contínua de Pedologia do Brasil, escala 1:250.000, camada `pedo_area`
- **Serviço WMS (GetFeatureInfo):** https://geoservicos.ibge.gov.br/geoserver/BDIA/wms
- **Metadados da camada:** https://metadadosgeo.ibge.gov.br/geonetwork_ibge/srv/api/records/5b2f8554-adfc-44f2-b323-9e0475174a51/formatters/xml
- **Método:** consulta GetFeatureInfo para 1 em cada 3 pontos da grade fina (400 pontos); unidade de mapeamento, símbolo, ordem, subordem, grande grupo e textura extraídos das propriedades retornadas
- **Referência regional de apoio (não usada como fonte primária):** mapa pedológico 1:500.000 compilado de Oliveira et al. (1999), citado em relatório da UGRHI-5 — https://smastr16.blob.core.windows.net/portalnovomedia/2012/01/modulo_solo.pdf
- **Script:** `get_solos.py`

## Fontes tentadas e NÃO utilizadas

- **CEMADEN (Mapa Interativo — https://mapainterativo.cemaden.gov.br/):** o download de dados pluviométricos exige preenchimento de confirmação de segurança (captcha) e, para PCDs, nome e e-mail com envio de link — não é acessível por script sem interação no navegador. Não foi possível obter série de pluviômetro do CEMADEN em Americana por esta via. Requer acesso manual ou via navegador.
- **ANA HidroWeb:** não foi tentada nesta expansão porque a estação INMET A726 foi obtida com sucesso; pode ser uma fonte complementar futura para estações fluviométricas/pluviométricas da bacia do Piracicaba.
- **API observacional do INMET (`apitempo.inmet.gov.br/estacao/...`):** a rota de dados diários sem token retornou 404 e a documentação indica necessidade de token — por isso foi usada a rota pública dos ZIPs anuais, que funcionou.
