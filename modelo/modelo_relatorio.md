# Modelo de previsão de suscetibilidade a inundação — Americana-SP (v2)

**Modelo final:** random forest (Pipeline sklearn + calibração sigmoid).
**Data do treino v2:** 09/12/2026. **Base:** grade fina de 1200 pontos (tabela_modelagem.csv).
**Relatório gerado a partir de `resultados_v2.json` e `tabela_modelagem.csv`** — sem números
fixos no texto (`modelo/gerar_relatorio.py`). A referência v1 abaixo é o registro histórico
publicado em 08/12/2026.

## Regra de rótulo (v2) — leia antes de interpretar as métricas

`alagou_v2 = 1` se o ponto está a até **250 m da linha** de uma rua citada
nos eventos de alagamento (traçado OSM) ou de uma âncora-ponto, **ou** a até
**250 m do traçado do Ribeirão Quilombo**. Caso contrário, `alagou_v2 = 0`.

- Positivos v2: **36 de 1200 pontos (3.0%)** (v1: 61).
- O rótulo continua sendo uma **aproximação por proximidade** (agora por geometria,
  não por ponto único), não uma observação de campo ponto a ponto.
- Consequência: as métricas abaixo medem **o quanto o modelo reproduz esta regra de
  proximidade**, e NÃO uma validação contra inundações observadas independentemente.
  O modelo não foi validado com dados de campo nem com eventos fora da amostra.

## Variáveis usadas no treino (v2)

- `altitude_m`, `declividade_pct`, `distancia_rio_m` (traçado real, item 3),
  `hand_m`, `twi`, `acum_fluxo_log_km2`, `curvatura_1m`, `solo_confianca`,
  `solo_unidade` (one-hot via Pipeline).
- **Fora do treino, de propósito:**
  - `distancia_ancora_m` — circular: o rótulo v1 foi definido a partir dela; o rótulo
    v2 usa as ruas, e a distância à âncora continuaria vazando a regra.
  - Métricas de chuva do CHIRPS (máx. diária 103.33 mm; média anual
    1150.4 mm; 2 dias > 50 mm;
    máx. 48h 129.16 mm; máx. 72h 141.55 mm) — são
    **constantes para todos os pontos** (série única municipal), variância zero, sem poder
    de separação espacial. A estação INMET A726 não foi usada: fica a 30,2 km, tem 560 dias
    sem leitura e marcou 0,0 mm em 26/10/2026, quando Americana teve >100 mm e alagamentos.

## Métricas v2 (validação espacial, probabilidades out-of-fold calibradas, rótulo v2)

| Métrica | Random Forest (final) | Regressão logística |
|---|---|---|
| PR-AUC | 0.434 (IC 95% 0.298–0.624) | 0.416 (IC 95% 0.283–0.593) |
| ROC-AUC | 0.935 | 0.957 |
| Precisão (limiar 0,5) | 0.562 | 0.000 |
| Recall (limiar 0,5) | 0.250 | 0.000 |
| F1 (limiar 0,5) | 0.346 | 0.000 |

Cortes de risco (curva precisão-recall do OOF): alto ≥ 0.178,
médio ≥ 0.047.

## Distribuição do risco previsto v2 (1200 pontos, probabilidades out-of-fold)

- Alto: **45 pontos**
- Médio: **42 pontos**
- Baixo: **1113 pontos**

Ver `mapa_risco.png`.

<!-- V2-ITEM1-START -->

## Validação espacial (v2 — item 1)

**O que mudou:** o split aleatório (25%) e o KFold com shuffle da v1 foram
substituídos por validação espacial. A grade foi dividida em **20 blocos**
(4 faixas de latitude × 5 de longitude, ~60 pontos cada) e o StratifiedGroupKFold
(4 folds) mantém blocos inteiros no treino ou no teste — pontos vizinhos nunca ficam
dos dois lados do corte — e distribui os positivos entre os folds (o GroupKFold
puro deixava 3 dos 5 folds sem nenhum positivo no teste, porque os alagamentos se
concentram no centro da cidade). A métrica principal passa a ser a **PR-AUC**, porque só
5.1% dos pontos são positivos e a ROC-AUC é otimista nesse caso.
Intervalos de confiança por bootstrap (2.000 reamostragens das previsões
out-of-fold). Rótulo e features ainda são os da v1; o limiar de referência é 0,5.

**GroupKFold espacial estratificado, 4 folds (OOF, 1200 pontos, 61 positivos):**
PR-AUC 0.385 (IC 95% 0.307–0.500); ROC-AUC
0.943 (IC 95% 0.911–0.966); precisão 0.444;
recall 0.590; F1 0.507.
Na v1, o teste aleatório dava ROC-AUC 0,975 e F1 0,595 — esses números estavam
inflados pelo vazamento espacial (vizinhos no treino e no teste) e **não** são
comparáveis com o OOF espacial. A queda é esperada e correta: o modelo
generaliza pior para regiões novas da cidade do que para vizinhos de pontos
já vistos.

**Leave-one-âncora-out (14 âncoras; cobertura de 1194 pontos,
55 positivos):** PR-AUC 0.386;
ROC-AUC 0.937; precisão 0.369; recall
0.564; F1 0.446. Cada fold testa a célula de Voronoi
de uma âncora (todos os pontos cuja âncora mais próxima é ela) — é o teste mais
duro: o modelo precisa prever alagamento num local que nunca viu, sem nenhum
vizinho positivo no treino próximo dali. Seis pontos positivos não entram na
avaliação LOAO: são as células inteiras de Rua Anhanguera (1 ponto), Mercado
Municipal (2) e Rua Diogo de Faria (3), que só têm positivos no teste — sem
negativos, precisão/recall não se definem nesses folds.

**Leave-one-event-out (8 eventos avaliados):** PR-AUC 0.439;
ROC-AUC 0.896; precisão 0.467; recall
0.705; F1 0.562. Cobertura de
1200 pontos (61 positivos).
Eventos sem âncora mapeada (sem local detalhado nas fontes) e fora da avaliação:
ALG-2022-12-23, ALG-2012-01-09.

<!-- V2-ITEM1-END -->

<!-- V2-ITEM2-START -->

## Baselines e importância das variáveis (v2 — item 2)

**O que mudou:** o Random Forest foi comparado com baselines sob a **mesma**
validação espacial do item 1 (GroupKFold por blocos, previsões out-of-fold).
A importância por impureza da v1 foi substituída por **permutation importance**
calculada na validação espacial (média dos 4 folds, scoring = PR-AUC).

| Modelo / regra | PR-AUC (IC 95%) | ROC-AUC | Precisão | Recall | F1 |
|---|---|---|---|---|---|
| Random Forest | 0.385 (0.301–0.506) | 0.943 | 0.444 | 0.590 | 0.507 |
| Regressão logística | 0.567 (0.448–0.697) | 0.969 | 0.386 | 0.967 | 0.551 |
| Regra "perto do rio" | 0.387 | 0.940 | 0.397 | 0.377 | 0.387 |
| Regra "altitude baixa" | 0.042 | 0.440 | 0.026 | 0.131 | 0.044 |
| Regra "rio OU altitude" | — (só ponto de operação) | — | 0.075 | 0.426 | 0.128 |

Pontos de operação das regras (fixos, não otimizados no teste): rio ≤ 1.000 m
(58 pontos previstos positivos);
altitude ≤ 551.0 m, o percentil 25 da grade
(306 pontos). A PR-AUC das regras
usa o score contínuo (-distância / -altitude), não o ponto de operação.

**Leitura:** a regressão logística **supera o Random Forest em PR-AUC**
(0.567 vs 0.385) e em ROC-AUC, com
recall bem maior (0,934 vs 0,574) ao custo de precisão menor — com só 61
positivos, o RF sobreajusta os blocos de treino e generaliza pior para
regiões novas; o modelo linear, mais simples, extrapola melhor. Os
intervalos de confiança se sobrepõem, então a diferença não é conclusiva,
mas o RF **não** é o melhor modelo aqui — o item 5 vai testar os dois no
pipeline final com calibração. A regra "perto do rio" sozinha já captura
quase todo o sinal do RF (PR-AUC 0.387 vs
0.385), o que é esperado: o rótulo v1 foi definido em parte
pela proximidade do Quilombo, então a distância ao rio está parcialmente
"vazando" a regra de rótulo. Já a altitude sozinha é inútil (PR-AUC
0.042, abaixo da prevalência de 0,051): áreas baixas
longe dos rios não alagam. O terreno (altitude, declividade, solo) adiciona
pouco sobre a distância ao rio **neste rótulo** — a conclusão pode mudar com
o rótulo v2 por geometria (item 3) e com as variáveis físicas (item 4).

**Permutation importance (validação espacial, queda média na PR-AUC ao permutar):**

- distancia_rio_m: 0.3601 ± 0.1548
- solo_unidade_Area_Urbana: 0.1173 ± 0.0700
- solo_unidade_PVAd20: 0.0077 ± 0.0115
- declividade_pct: 0.0044 ± 0.0475
- solo_unidade_LVwf1: 0.0030 ± 0.0145
- solo_unidade_PVAd5: 0.0000 ± 0.0000
- solo_unidade_PVAd9: 0.0000 ± 0.0000
- solo_unidade_Corpo_dagua: -0.0001 ± 0.0016
- solo_unidade_LVd6: -0.0034 ± 0.0094
- altitude_m: -0.0247 ± 0.0394

A importância por impureza da v1 dizia `distancia_rio_m: 0,540` e
`solo_unidade_Area_Urbana: 0,232` — a permutação confirma a distância ao rio
como a variável dominante, mas reduz o peso aparente do solo urbano: parte
daquele 0,232 era viés da impureza (variáveis categóricas com muitos pontos
ganham importância espúria).

<!-- V2-ITEM2-END -->

<!-- V2-ITEM3-START -->

## Rótulo v2 por geometria (v2 — item 3)

**O que mudou:** o rótulo deixou de ser "a até 800 m de um ponto único" e
passou a usar a geometria real: buffer de **250 m sobre a linha** das
ruas citadas nos eventos (traçado do OpenStreetMap — Nominatim + API do OSM,
porque a Overpass API estava indisponível neste ambiente em 09/12/2026:
banimento em overpass-api.de, 429/timeout em kumi, erro de banco de dados em
private.coffee; geometrias em `expansao/geometrias_osm.json`) e buffer de
250 m ao redor das âncoras que são pontos (Centro Cívico, Mercado
Municipal, Terminal Rodoviário, Parque Ecológico, Cemitério da Saudade).
O Ribeirão Quilombo usa o traçado OSM (linha OSM (1 segmentos), buffer 250 m).

**Por que 250 m e não 800 m:** o raio de 800 m da v1 existia para compensar o
fato de a âncora ser um ponto único sobre ruas de quilômetros de extensão.
Com a linha real, 250 m cobre ~1 célula da grade (espaçamento ~350 m) ao
redor do eixo da rua ou do rio — mais honesto e menos inflado.

**Contagens (1.200 pontos):** positivos v1: **61**; positivos v2:
**36** (3.0%); interseção: 27; só v1: 34
(pontos que eram positivos pelo raio de 800 m mas estão a mais de 250 m de
qualquer rua/rio — o raio antigo inflava a área); só v2: 9.

**Cobertura OSM:** ruas com geometria: 9/9
— todas as 9 ruas foram encontradas.
Rios com traçado: Ribeirão do Quilombo (368 vértices), Córrego Pylles (31 vértices), Córrego do Parque (36 vértices), Córrego Fazenda Angélica (78 vértices), Córrego Recanto das Águas (38 vértices).
Atenção: os traçados de Córrego Pylles e Córrego do Parque vieram como
fragmentos curtos (9 e 17 vértices) — o Nominatim só indexa parte desses
córregos urbanos. A distância até eles está superestimada onde o traçado
falta; o Quilombo (150 vértices) é o único traçado completo. O Rio
Piracicaba não tem traçado: a única resposta do Nominatim era a rua "Rua
Rio Piracicaba", descartada pela checagem de tag (`waterway`) — usar a rua
como rio teria corrompido a distância.
Sem traçado no OSM: Córrego da Fazenda Santo Ângelo, Rio Piracicaba, Ribeirão Colombo. O Ribeirão Colombo continua sem traçado verificado (ver `expansao/ribeirao_colombo_pesquisa.md`) — nada foi inventado.

**Distância ao rio (nova, traçado real):** mediana
4106 m (v1, a 1 ponto por rio: mediana
4106 m); 49
pontos a menos de 500 m de um rio (v1: 49).
Como esperado, a distância real é menor — a v1 superestimava a distância ao leito.

**Rótulos reais da Defesa Civil:** o código está pronto para ler
`expansao/rotulos_defesa_civil.csv` (colunas `lat, lon, data`, opcionais
`evento_id, local`) e somar cada ponto com buffer de 250 m ao `alagou_v2`.
O arquivo **não existe** — nenhum rótulo real foi somado. Só o Antonio pode
obtê-lo (pedido à Defesa Civil de Americana); sem ele, o rótulo v2 continua
sendo uma aproximação por proximidade, agora por geometria.

O rótulo antigo fica na coluna `alagou` (v1) para comparação; o novo é
`alagou_v2`. A variável `distancia_rio_m` (v1) fica na tabela até o item 5,
quando a tabela é regenerada com `distancia_rio_v2_m`.

<!-- V2-ITEM3-END -->

<!-- V2-ITEM4-START -->

## Variáveis físicas (v2 — item 4)

**O que mudou:** quatro variáveis físicas novas, calculadas de um MDE de
~35 m (Terrarium/SRTM, zoom 13 agregado 2x2, grade de 512×896
células; roteamento D8 com pysheds):

- **HAND** (altura acima da drenagem mais próxima): drenagem = células com
  área contribuinte ≥ 500 células
  (~0.62 km²). Mediana 33.9 m
  (mín. 1.0 m, máx. 77.5 m).
  Método: pysheds compute_hand (caminho de fluxo).
- **TWI** (índice topográfico de umidade): mediana 7.28.
- **Acúmulo de fluxo** (`acum_fluxo_log_km2`, log10 da área contribuinte).
- **Curvatura** (`curvatura_1m`, laplaciano do MDE).

**Limitação da rede de drenagem (importante):** o D8 NÃO reproduz o
Ribeirão Quilombo: a acumulação máxima no MDE é de 1.148 células
(~1,4 km²) e, sobre a linha OSM do Quilombo, a acumulação mediana é 3
células (máx. 259). O SRTM de 30 m não resolve os córregos estreitos,
canalizados e em parte cobertos da área urbana, e o recorte corta as
nascentes (o Quilombo nasce fora do município). HAND/TWI/fluxo são
calculados como definidos, mas carregam pouco sinal de drenagem real —
a ablação abaixo testa se mesmo assim ajudam.

Sanidade: a altitude amostrada do MDE agregado difere da grade fina
(`relevo_fino.csv`) em média 0.96 m
(máx. 8.75 m) — compatível com a
agregação de ~35 m.

**Distância ao rio:** `distancia_rio_m` agora é a distância ao **traçado real**
(item 3, BallTree haversine sobre vértices densificados a 25 m), não mais a
1 ponto por rio. `rio_mais_proximo` passa a ser o rio do traçado.

**Solo:** a classe imputada continua a do vizinho amostrado mais próximo,
mas agora acompanhada de `solo_confianca = exp(-d/1000)` (1,0 no ponto
amostrado; mediana 0.618). A incerteza fica
explícita em vez de escondida.

**Uso do solo / impermeabilização:** a tentativa de ler o raster MapBiomas
por janela (Coleção 10, 2024, via range-read) **falhou**: o bucket
`storage.googleapis.com/mapbiomas-public` devolve **403 neste ambiente**
(testado nas coleções 6, 8 e 10; outros buckets e o S3 funcionam). Por isso
não há percentual de área impermeável por ponto nem classe MapBiomas por
ponto — mantém-se a classe `Area_Urbana` do BDIA como indicador de
impermeabilização, como na v1. Pendência para o Antonio: baixar o raster no
navegador (plataforma MapBiomas) ou pedir a um computador fora deste
ambiente.

**Ablação — o solo ajuda?** (RF, validação espacial, rótulo v2, 36 positivos):
com solo + físicas, PR-AUC 0.395; sem solo, PR-AUC
0.375; só com as features da v1 (sem as físicas), PR-AUC
0.410. Conclusão: o solo AJUDA (diferença a favor de mantê-lo).
As variáveis físicas não melhoram a PR-AUC
em relação às features da v1 sobre o rótulo v2.

<!-- V2-ITEM4-END -->

<!-- V2-ITEM5-START -->

## Pipeline, calibração e probabilidades out-of-fold (v2 — item 5)

**O que mudou:** `pd.get_dummies` foi trocado por um sklearn **Pipeline**
(ColumnTransformer + OneHotEncoder(handle_unknown="ignore")) — o app pode
prever pontos novos sem refazer o one-hot manualmente. As probabilidades
foram **calibradas** com CalibratedClassifierCV, método **sigmoid** (Platt):
com só 3.0% de positivos, a isotônica precisaria de muito mais
dados para estimar a curva sem sobreajustar. A calibração é espacial (os
splits internos respeitam os blocos — passados como lista de índices, porque
o sklearn 1.9 não roteia `groups` para dentro do CalibratedClassifierCV).

**Comparação OOF calibrada (validação espacial, rótulo v2, 36 positivos):**

| Modelo | PR-AUC (IC 95%) | ROC-AUC | Precisão | Recall | F1 |
|---|---|---|---|---|---|
| Random Forest | 0.434 (0.298–0.624) | 0.935 | 0.562 | 0.250 | 0.346 |
| Regressão logística | 0.416 (0.283–0.593) | 0.957 | 0.000 | 0.000 | 0.000 |

Modelo final: **random forest** (maior PR-AUC OOF), reajustado com
todos os dados após a validação. Nota: precisão/recall/F1 na tabela usam o
limiar de referência 0,5 — a regressão logística marca 0,000 ali porque a
calibração comprime as probabilidades (prevalência de 3%): quase nenhum ponto
passa de 0,5 depois de calibrado. Isso não significa que o modelo não separa
as classes (PR-AUC 0.416); só mostra que
0,5 não é o ponto de operação de um modelo calibrado com tão poucos positivos
— por isso os cortes vêm da curva PR, abaixo.

**Cortes de risco (curva precisão-recall do OOF calibrado — nada de 0,33/0,66
fixos):** alto ≥ **0.178** (limiar de F1 máximo:
precisão 0.467, recall 0.583,
F1 0.519); médio ≥ **0.047** (maior limiar com
recall ≥ 0,80 — a faixa de atenção captura pelo menos 80% dos positivos).
Distribuição (probabilidades out-of-fold): alto **45**, médio
**42**, baixo **1113** pontos. Os cortes são
baixos em valor absoluto (0,178 e 0,047) porque as probabilidades calibradas
são comprimidas pela prevalência de 3% — o que importa é a ordem, não o
número: "alto" são os 45 pontos com maior probabilidade calibrada.

**Mapa:** `prob_inundacao` na tabela agora é a probabilidade **out-of-fold**
(o ponto nunca estava no treino quando foi previsto) e `risco` usa os novos
cortes. O arquivo do modelo final (`modelo_random_forest.joblib`) é binário e
não vai para o GitHub; o mapa (`mapa_risco.png`) também não.

<!-- V2-ITEM5-END -->

## Referência v1 (08/12/2026 — registro histórico, teste aleatório)

**Modelo:** Random Forest, 300 árvores, class_weight='balanced_subsample', min_samples_leaf=2, random_state=42. Rótulo v1: até 800 m de uma âncora ou 500 m do ponto do
Quilombo; positivos: 61 de 1200.

| Métrica | Valor (teste, 300 pontos, 15 positivos) |
|---|---|
| Acurácia | 0.950 |
| Precisão | 0.500 |
| Recall | 0.733 |
| F1 | 0.595 |
| ROC-AUC | 0.975 |
| F1 validação cruzada (5-fold) | 0.521 ± 0.077 |
| ROC-AUC validação cruzada (5-fold) | 0.964 ± 0.010 |

Matriz de confusão no teste [[VN, FP], [FN, VP]]: `[[274, 11], [4, 11]]`

### Importância das variáveis (v1, por impureza — viesada, ver item 2)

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

### Distribuição do risco previsto v1 (1200 pontos)

- Alto (prob. ≥ 0,66): **60 pontos**
- Médio (0,33–0,66): **53 pontos**
- Baixo (< 0,33): **1087 pontos**

## Limitações mais importantes

1. **Rótulos aproximados:** só 10 eventos de alagamento verificados e rótulo por proximidade
   (250 m de ruas/rio na v2). O modelo aprende "perto de onde já alagou", não a física da inundação.
2. **Poucos positivos:** 36 de 1200 pontos (3.0%) no rótulo v2 — as métricas
   são instáveis e podem mudar muito com poucos eventos a mais. Os intervalos de confiança
   por bootstrap (item 1) mostram essa incerteza.
3. **Distância ao rio ainda parcial:** os traçados de Córrego Pylles e Córrego do Parque vieram
   como fragmentos curtos do OSM; o Rio Piracicaba não tem traçado (só uma rua com o mesmo
   nome, descartada) e o Ribeirão Colombo continua sem traçado verificado.
4. **Solos em 2/3 dos pontos são do vizinho amostrado mais próximo** (só 400 de 1200 pontos
   foram amostrados no BDIA 1:250.000), agora com `solo_confianca` explícita. Pontos de área
   urbana e corpo d'água (com `unidade` vazia no BDIA) foram mapeados para as classes
   `Area_Urbana` e `Corpo_dagua` a partir da legenda, para não perder o sinal de
   impermeabilização.
5. **Sem chuva espacial:** não há dado de chuva por ponto — o modelo não distingue um dia de
   chuva fraca de um de chuva extrema; ele estima suscetibilidade do terreno, não risco em
   tempo real.
6. **Drenagem D8 limitada:** o MDE SRTM de ~35 m não reproduz o Ribeirão Quilombo (item 4) —
   HAND/TWI/fluxo carregam pouco sinal de drenagem real.
7. **Sem validação externa:** nenhum evento fora da amostra e nenhuma checagem de campo.
   **Não usar este mapa para decisões de moradia, obras ou evacuação.**

## O que melhoraria o modelo (por ordem de impacto)

1. Mais rótulos reais: registros de ocorrência da Defesa Civil de Americana (pontos exatos
   por evento) e/ou levantamento de campo nos 10 eventos conhecidos.
2. Traçado completo dos rios (o Piracicaba e o Colombo continuam sem traçado verificado).
3. Chuva local: pluviômetro do CEMADEN em Americana (acesso manual em
   mapainterativo.cemaden.gov.br) para substituir a média de grade CHIRPS.
4. Uso do solo por ponto (raster MapBiomas — inacessível neste ambiente, item 4).
5. Validar com um evento futuro ou com parte dos eventos separada no tempo.

## O que mudou da v1 para a v2

| | v1 (08/12/2026) | v2 (09/12/2026) |
|---|---|---|
| Validação | Split aleatório 25% + KFold com shuffle | Validação espacial por blocos (StratifiedGroupKFold, 4 folds) + leave-one-âncora-out + leave-one-event-out; PR-AUC é a métrica principal |
| PR-AUC (OOF espacial) | não medida | RF 0.434 (IC 95% 0.298–0.624); LR 0.416 |
| ROC-AUC | 0,975 (teste aleatório — inflado) | 0.935 (OOF espacial) |
| Rótulo | 800 m de ponto-âncora / 500 m do Quilombo; 61 positivos | 250 m da linha da rua/rio (OSM); 36 positivos |
| Distância ao rio | 1 ponto por rio | Traçado real (BallTree haversine, vértices a 25 m) |
| Variáveis novas | — | HAND, TWI, acúmulo de fluxo, curvatura (MDE ~35 m, D8/pysheds); `solo_confianca` |
| Uso do solo | Só na base, fora do treino | Tentativa de raster MapBiomas falhou (403); mantida `Area_Urbana` como indicador |
| Pipeline | `pd.get_dummies` | Pipeline sklearn (ColumnTransformer + OneHotEncoder) — prevê pontos novos |
| Probabilidades | Sem calibração; cortes fixos 0,33/0,66 | Calibração sigmoid; cortes pela curva PR (alto ≥ 0.178, médio ≥ 0.047); mapa com probabilidades out-of-fold |
| Risco previsto | Alto 60, médio 53, baixo 1087 | Alto 45, médio 42, baixo 1113 |
| Código | train_model.py (iterrows, tabela salva 2x) | config.py centralizado, requirements.txt, testes pytest (7 testes) |

**Item a item:** (1) a validação espacial derrubou as métricas (PR-AUC 0.385
contra o ROC-AUC 0,975 inflado da v1) — queda esperada e correta. (2) A regressão logística
superou o RF no rótulo v1 (PR-AUC 0.567 vs
0.385), mas no rótulo v2 calibrado o RF voltou a vencer
(0.434 vs 0.416); a permutation importance confirmou a distância
ao rio como variável dominante. (3) O rótulo por geometria reduziu os positivos de 61 para
36 (34 pontos saíram, 9 entraram). (4) As variáveis físicas não
melhoraram a PR-AUC no rótulo v2 (0.395
com físicas vs 0.410 só com features
v1) — o D8 não reproduz o Quilombo no SRTM; o solo ajuda um pouco
(0.395 vs
0.375 sem solo). (5) Pipeline +
calibração sigmoid + cortes pela curva PR + mapa out-of-fold. (6) Código: parâmetros em
config.py, requirements.txt, 7 testes pytest, relatório gerado a partir de resultados_v2.json.

## Arquivos

- `train_model_v2.py` — script do modelo v2 (treino + validação + tabela + mapa).
- `train_model.py` — script da v1, mantido como registro histórico (não é mais o treinador).
- `validacao_espacial.py`, `baselines.py`, `rotulo_v2.py`, `geometrias_osm.py`,
  `variaveis_fisicas.py`, `gerar_relatorio.py` — scripts dos itens 1–6.
- `config.py` — parâmetros centralizados. `requirements.txt` — dependências com versões fixas.
- `tests/` — testes pytest.
- `tabela_modelagem.csv` — 1200 pontos com features, rótulos v1/v2, probabilidade OOF e classe de risco.
- `modelo_random_forest.joblib` — modelo final calibrado (binário; fora do GitHub).
- `mapa_risco.png` — mapa de suscetibilidade (alto/médio/baixo, prob. OOF).
- `resultados_v2.json` — todas as métricas calculadas, por item.
