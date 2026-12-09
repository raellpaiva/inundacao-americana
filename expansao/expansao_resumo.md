# Expansão da base de dados — Inundações em Americana-SP

Data: 08/12/2026 (acesso às fontes) — trabalho concluído na madrugada de 09/12/2026.
Pasta: `workspace/projetos/inundacao-americana/expansao/`
**A planilha principal (`../dados-inundacao-americana.xlsx`) NÃO foi alterada** — outra tarefa estava atualizando a aba de alagamentos nela. Todos os produtos desta expansão são arquivos separados (CSV/JSON/MD) nesta pasta, prontos para serem incorporados depois.

## O que foi gerado

### 1. Relevo fino — `relevo_fino.csv` (1.200 pontos)
Grade amostral ampliada de 396 para **1.200 pontos (40×30)** sobre o município, mesma fonte e método da base original (tiles Terrarium/SRTM, zoom 13, ~17,6 m/pixel).
- Colunas: `ponto_id, latitude, longitude, altitude_m, declividade_pct`
- Estatísticas (`relevo_fino_stats.json`): altitude 502–659 m (média 574,7 m; mediana 575,5 m); declividade média 8,01%, máxima 41,89%.
- Consistente com a grade original (média 574,8 m; declividade média 8,23%) — a grade fina apenas detalha mais.

### 2. Chuva diária de estação — `chuva_diaria_estacao.csv` (2.161 dias)
Série diária da estação automática do INMET **mais próxima de Americana: A726 PIRACICABA, a 30,2 km** (não existe estação do INMET em Americana; a estação manual mais próxima fica a 239,7 km).
- Colunas: `data, chuva_mm, horas_com_dados, estacao, fonte`
- Período: 31/12/2020 (parcial, 3h) a 30/11/2026. Dez/2026 não existe no arquivo anual do INMET (o ZIP de 2026 vai até 30/11/2026).
- Totais anuais: 2022: 651 mm; 2023: 1.334 mm; 2024: 840 mm; 2025: 652 mm; 2026 (jan–nov): 1.562 mm. Máxima diária: 96,4 mm em 09/12/2025.
- **Dias sem nenhuma leitura têm `chuva_mm` em branco** (não confundir com "não choveu"): são 560 de 2.161 dias.
- Detalhes e lacunas: `chuva_diaria_estacao_meta.json`.

### 3. Chuva diária CHIRPS (alternativa) — `chuva_diaria.csv` (2.099 dias)
Série diária reaproveitada do arquivo `../chirps_daily.json` (média de grade CHIRPS sobre Americana).
- Colunas: `data, chuva_mm, fonte`
- Período: 01/01/2021 a 30/09/2026. Total: 6.762,5 mm; 611 dias com chuva; máxima diária 103,33 mm em 28/12/2022.

### 4. Distância até o rio — `distancia_rios.csv` (1.200 linhas)
Para cada ponto da grade fina, a distância em metros até o curso d'água mais próximo (fórmula de haversine) e o nome dele.
- Colunas: `ponto_id, distancia_rio_m, rio_mais_proximo`
- Estatísticas: distância mínima 118 m; média 4.538 m; mediana 4.443 m; máxima 10.781 m. Apenas 17 pontos a menos de 500 m e 58 a menos de 1.000 m de um rio.
- Rio Piracicaba **excluído** do cálculo (ponto de referência fora de Americana).

### 5. Solos — `solos.csv` (resumo) e `solos_amostra.csv` (400 pontos)
Amostragem de solos via IBGE BDIA (camada `pedo_area`, 1:250.000): 1 em cada 3 pontos da grade fina.
- Unidades encontradas na amostra (400 pontos):
  - **Área Urbana: 134 pts (33,5%)** — sem classe de solo (área urbanizada)
  - **LVwf1 — Latossolo Vermelho Acriférrico: 103 pts (25,8%)**, textura argilosa e muito argilosa
  - **PVAd20 — Argissolo Vermelho-Amarelo Distrófico: 74 pts (18,5%)**, textura arenosa/média
  - **LVd6 — Latossolo Vermelho Distrófico: 72 pts (18,0%)**, textura média
  - **Corpo d'água continental: 11 pts (2,8%)**
  - PVAd9: 5 pts (1,2%); PVAd5: 1 pt (0,2%)
- `solos_amostra.csv` tem, por ponto: `ponto_id, latitude, longitude, unidade, simbolo, legenda, ordem, subordem, grande_grupo, textura, feature_id, fonte` — pode ser juntada à grade fina por `ponto_id`.
- Coerente com a literatura regional (Oliveira et al. 1999, mapa 1:500.000 da UGRHI-5): predominam Latossolos Vermelhos e Argissolos Vermelho-Amarelos, com Gleissolos nas várzeas.

## Limitações importantes

1. **Chuva de estação com lacunas grandes.** A estação A726 ficou sem nenhum dado em **todo o ano de 2021** (o arquivo anual do INMET tem todas as linhas em branco), sem dados em jan–fev/2022, jan–mar/2025 e com 35 dias sem leitura em 2024. Os totais anuais de 2021, 2022, 2024 e 2025 estão **subestimados e não são comparáveis** entre anos. Usar sempre a coluna `horas_com_dados` para filtrar dias válidos (ideal: só dias com 24h).
2. **A estação fica a 30 km e nem sempre representa Americana.** Em 26/10/2026 a estação registrou **0,0 mm** (com 24h de leitura) enquanto Americana teve **>100 mm/24h** e alagamentos; em 24–26/11/2026 registrou 0,0 / 6,4 / 4,0 mm contra 74 mm noticiados em Americana. Chuvas convectivas são muito localizadas. Para o modelo, a chuva CHIRPS (média sobre Americana) pode ser mais representativa que a estação de Piracicaba — ou o ideal seria um pluviômetro do CEMADEN dentro de Americana (ver abaixo).
3. **Distância até o rio é uma aproximação.** Cada rio é representado por **um único ponto de referência** (não pelo traçado completo). A distância real até o leito do rio é menor que a calculada para a maioria dos pontos. Para uma variável mais fiel, seria preciso o traçado vetorial dos rios (ex.: OpenStreetMap via Overpass API, que estava indisponível neste ambiente) e calcular a distância até a linha.
4. **Solos em escala 1:250.000.** As unidades são de um mapa regional; dentro de uma unidade pode haver variação local. Os percentuais são da **amostra de 400 pontos**, não da área exata do município. "Área Urbana" (33,5%) não é solo — no modelo, funciona como indicador de impermeabilização.
5. **Relevo fino ainda é grade amostral.** 1.200 pontos (~350 m de espaçamento) detalham mais que os 396 originais, mas não substituem o MDE completo de 30 m para análise por rua.
6. **Dez/2026 sem chuva de estação nem CHIRPS.** O evento de 06–07/12/2026 (o mais recente, com 95,8 mm/24h e 126,3 mm/48h segundo as notícias) não tem série diária nestas fontes — só o valor noticiado. O arquivo do INMET de 2026 vai até 30/11 e o CHIRPS final até 30/09/2026.

## O que NÃO foi encontrado e por quê

- **Série de pluviômetro do CEMADEN em Americana:** o Mapa Interativo do CEMADEN exige captcha e, para alguns produtos, nome/e-mail com envio de link — não é acessível por script. Requer acesso manual pelo navegador em https://mapainterativo.cemaden.gov.br/ . Se houver pluviômetro do CEMADEN em Americana, essa seria a melhor fonte de chuva local.
- **Série diária da estação para dez/2026:** o ZIP anual de 2026 do INMET cobre até 30/11/2026; o mês de dezembro ainda não foi publicado no arquivo anual.
- **Traçado vetorial completo dos rios:** a Overpass API (OpenStreetMap) estava indisponível neste ambiente (IP bloqueado / erro de banco de dados nos espelhos), por isso os rios continuam representados por pontos de referência.
- **Mapa de solos em escala maior que 1:250.000 para Americana:** não foi localizado levantamento pedológico semidetalhado específico do município em formato utilizável (shapefile/CSV). O BDIA 1:250.000 é a melhor fonte pública disponível por script.

## Arquivos nesta pasta

| Arquivo | Conteúdo |
|---|---|
| `relevo_fino.csv` | 1.200 pontos de relevo (grade 40×30) |
| `relevo_fino_stats.json` | Estatísticas da grade fina |
| `get_relevo_fino.py` | Script do relevo fino |
| `chuva_diaria_estacao.csv` | 2.161 dias de chuva da estação A726 (Piracicaba) |
| `chuva_diaria_estacao_meta.json` | Metadados, totais anuais e lacunas da estação |
| `get_chuva_estacao.py`, `get_chuva_estacao_retry.py` | Scripts da chuva de estação |
| `chuva_estacao_run2.log`, `chuva_estacao_retry.log` | Logs das execuções |
| `chuva_diaria.csv` | 2.099 dias de chuva CHIRPS (alternativa) |
| `distancia_rios.csv` | Distância de cada ponto da grade fina até o rio mais próximo |
| `solos.csv` | Resumo das unidades de solo na amostra |
| `solos_amostra.csv` | Classe de solo de 400 pontos amostrados |
| `solos_amostra_resumo.json` | Resumo da amostragem de solos |
| `get_solos.py` | Script da amostragem de solos |
| `expansao_fontes.md` | Este arquivo de fontes (detalhado) |
| `expansao_resumo.md` | Este resumo |

## Sugestão de uso no modelo

- Juntar `relevo_fino.csv` + `distancia_rios.csv` + `solos_amostra.csv` por `ponto_id` (a amostra de solos cobre 1 em cada 3 pontos; os demais ficam sem classe de solo ou podem receber a classe do ponto amostrado mais próximo).
- Chuva: usar `chuva_diaria.csv` (CHIRPS, sobre Americana) como série principal e `chuva_diaria_estacao.csv` (A726) como comparação — lembrando das lacunas e da distância de 30 km. Filtrar dias com `horas_com_dados = 24` na estação.
- Para os eventos de alagamento, associar a chuva acumulada de 24h/48h/72h antes de cada evento (da série CHIRPS) como variável do modelo.
