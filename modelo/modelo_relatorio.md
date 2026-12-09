# Modelo de previsão de suscetibilidade a inundação — Americana-SP (v1)

**Modelo:** Random Forest (scikit-learn), 300 árvores, `class_weight='balanced_subsample'`, `min_samples_leaf=2`, `random_state=42`.
**Data do treino:** 08/12/2026. **Base:** grade fina de 1.200 pontos (tabela_modelagem.csv).

## Regra de rótulo (v1) — leia antes de interpretar as métricas

`alagou = 1` se o ponto está a até **800 m** de um dos 14 locais de alagamento conhecidos
(ruas/bairros citados nos 10 eventos verificados, geocodificados via Nominatim) **ou** a até
**500 m** do ponto de referência do Ribeirão Quilombo. Caso contrário, `alagou = 0`.

- Positivos: **61 de 1.200 pontos (5.1%)**.
- O rótulo é uma **aproximação por proximidade**, não uma observação de campo ponto a ponto.
  As ruas são linhas e as âncoras são pontos únicos sobre elas.
- Consequência: as métricas abaixo medem **o quanto o modelo reproduz esta regra de
  proximidade**, e NÃO uma validação contra inundações observadas independentemente.
  O modelo não foi validado com dados de campo nem com eventos fora da amostra.

## Variáveis usadas no treino

- `altitude_m`, `declividade_pct`, `distancia_rio_m`, `solo_unidade` (one-hot).
- **Fora do treino, de propósito:**
  - `distancia_ancora_m` — circular: o rótulo foi definido a partir dela; incluí-la faria o
    modelo "decorar" a regra em vez de aprender com o terreno.
  - Métricas de chuva do CHIRPS (máx. diária 103.33 mm; média anual
    1150.4 mm; 2 dias > 50 mm;
    máx. 48h 129.16 mm; máx. 72h 141.55 mm) — são **constantes
    para todos os pontos** (série única municipal), variância zero, sem poder de separação
    espacial. A estação INMET A726 não foi usada: fica a 30,2 km, tem 560 dias sem leitura
    e marcou 0,0 mm em 26/10/2026, quando Americana teve >100 mm e alagamentos.

## Métricas (teste estratificado, 25% = 300 pontos, 15 positivos)

| Métrica | Valor |
|---|---|
| Acurácia | 0.950 |
| Precisão | 0.500 |
| Recall | 0.733 |
| F1 | 0.595 |
| ROC-AUC | 0.975 |
| F1 validação cruzada (5-fold) | 0.521 ± 0.077 |
| ROC-AUC validação cruzada (5-fold) | 0.964 ± 0.010 |

Matriz de confusão no teste [[VN, FP], [FN, VP]]: `[[274, 11], [4, 11]]`

## Importância das variáveis

- distancia_rio_m: 0.540
- solo_unidade_Area_Urbana: 0.232
- altitude_m: 0.067
- declividade_pct: 0.048
- solo_unidade_LVd6: 0.042
- solo_unidade_PVAd20: 0.034
- solo_unidade_LVwf1: 0.033
- solo_unidade_Corpo_dagua: 0.005
- solo_unidade_PVAd9: 0.000
- solo_unidade_PVAd5: 0.000

## Distribuição do risco previsto (1.200 pontos)

- Alto (prob. ≥ 0,66): **60 pontos**
- Médio (0,33–0,66): **53 pontos**
- Baixo (< 0,33): **1087 pontos**

Ver `mapa_risco.png`.

## Limitações mais importantes

1. **Rótulos aproximados:** só 10 eventos de alagamento verificados e rótulo por proximidade
   (800 m / 500 m). O modelo aprende "perto de onde já alagou", não a física da inundação.
2. **Poucos positivos:** 60 de 1.200 pontos (5%). O teste tem só 15 positivos — as métricas
   são instáveis e podem mudar muito com poucos eventos a mais.
3. **Distância ao rio é aproximação:** cada rio é um único ponto de referência, não o traçado
   completo; a distância real até o leito é menor.
4. **Solos em 2/3 dos pontos são do vizinho amostrado mais próximo** (só 400 de 1.200 pontos
   foram amostrados no BDIA 1:250.000). Pontos de área urbana e corpo d'água (com `unidade`
   vazia no BDIA) foram mapeados para as classes `Area_Urbana` e `Corpo_dagua` a partir da
   legenda, para não perder o sinal de impermeabilização.
5. **Sem chuva espacial:** não há dado de chuva por ponto — o modelo não distingue um dia de
   chuva fraca de um de chuva extrema; ele estima suscetibilidade do terreno, não risco em
   tempo real.
6. **Sem validação externa:** nenhum evento fora da amostra e nenhuma checagem de campo.
   **Não usar este mapa para decisões de moradia, obras ou evacuação.**

## O que melhoraria o modelo (por ordem de impacto)

1. Mais rótulos reais: registros de ocorrência da Defesa Civil de Americana (pontos exatos
   por evento) e/ou levantamento de campo nos 10 eventos conhecidos.
2. Traçado vetorial dos rios (OpenStreetMap/Overpass) para calcular a distância real até o
   leito e a cota do terreno em relação ao rio.
3. Chuva local: pluviômetro do CEMADEN em Americana (acesso manual em
   mapainterativo.cemaden.gov.br) para substituir a média de grade CHIRPS.
4. MDE completo de 30 m (SRTM/TOPODATA) em vez da grade amostral de 1.200 pontos, com
   acúmulo de fluxo e índice topográfico de umidade (TWI) como variáveis.
5. Uso do solo por ponto (MapBiomas raster) como indicador de impermeabilização.
6. Validar com um evento futuro ou com parte dos eventos separada no tempo.

## Arquivos

- `train_model.py` — script reutilizável (este modelo).
- `tabela_modelagem.csv` — 1.200 pontos com features, rótulo, probabilidade e classe de risco.
- `modelo_random_forest.joblib` — modelo treinado (scikit-learn 1.9.1).
- `mapa_risco.png` — mapa de suscetibilidade (alto/médio/baixo).
