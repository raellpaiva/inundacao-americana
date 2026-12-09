# Previsão de inundações em Americana-SP

Projeto de Machine Learning para mapear as áreas de Americana-SP com maior risco de inundação, ajudando moradores, Defesa Civil e prefeitura a prevenir e responder melhor às enchentes.

**Página pública do projeto (app):** https://inundacao-americana.vercel.app/

## O que tem aqui

- `site/` — o aplicativo (PWA instalável): consulta do risco por CEP, rua ou localização, e o mapa com os 1.200 pontos

- `csv/` — base de dados em CSV, um arquivo por conjunto: chuva, relevo, rios, solos, uso do solo, eventos de alagamento e fontes
- `modelo/` — modelo Random Forest v1, tabela de modelagem (1.200 pontos) e relatório com métricas
- `expansao/` — camadas expandidas (relevo fino, chuva diária, distância até rios, solos) e âncoras de alagamento
- `mapa-interativo.html` — mapa interativo com os pontos coloridos por risco; abre no navegador, sem servidor
- `build_mapa.py`, `build_mapa_png.py` — geradores do mapa interativo e do mapa em PNG

## Método

**Modelo:** Random Forest (scikit-learn), 300 árvores, `class_weight='balanced_subsample'`, `min_samples_leaf=2`, `random_state=42`. Treino em 08/12/2026. Relatório completo em `modelo/modelo_relatorio.md`.

- **Base:** grade fina de 1.200 pontos (40×30) sobre Americana-SP (`modelo/tabela_modelagem.csv`).
- **Variáveis usadas no treino:** altitude, declividade, distância até o rio mais próximo e tipo de solo (one-hot). O uso do solo (MapBiomas, Coleção 11, 2025) faz parte da base de dados do projeto (`csv/Uso_do_solo.csv`). A distância até o local de alagamento mais próximo e as métricas de chuva ficaram fora do treino de propósito: a primeira é circular (o rótulo foi definido a partir dela) e as segundas são constantes para todos os pontos.
- **Rótulo v1 por proximidade:** um ponto foi marcado como "alagou" se fica a até **800 m de um local de alagamento conhecido** ou a até **500 m do Ribeirão Quilombo**. Positivos: 61 de 1.200 pontos (5,1%).
- **Risco previsto:** alto 60, médio 53, baixo 1.087.
- **Métricas no teste** (300 pontos, 15 positivos): acurácia 0,950; precisão 0,500; recall 0,733; F1 0,595; ROC-AUC 0,975. Validação cruzada 5-fold: F1 0,521 ± 0,077; ROC-AUC 0,964 ± 0,010.
- **Aviso honesto:** as métricas medem o quanto o modelo reproduz a regra de rotulagem por proximidade, **não** uma validação contra alagamentos observados ponto a ponto. O modelo não foi validado com dados de campo nem com eventos fora da amostra. **Não usar para decisões de moradia, obras ou evacuação.**

### Ribeirão Colombo

O Ribeirão Colombo existe oficialmente — a ANA o enquadra até a confluência com o Rio Piracicaba, em Americana — mas **não foi encontrado nenhum ponto ou traçado verificado dele** em Nominatim/OpenStreetMap, no WFS de hidrografia da SP Águas/DAEE, no IBGE BC250 nem no diagnóstico da Câmara de Americana (pesquisa em `expansao/ribeirao_colombo_pesquisa.md`). Por isso ele entra em `csv/Rios.csv` como 8º curso **sem coordenadas**, com a ressalva de não usar como ponto do rio, e a ponte sobre o Colombo aparece como local do evento de dezembro de 2026 em `csv/Alagamentos.csv` (vídeo de @silvafernandafabianada, 07–08/12/2026), sem localização exata georreferenciada. Nenhum traçado ou coordenada foi inventado.

## Eventos verificados

10 eventos de alagamento verificados com fontes (2012–2026), incluindo 06–07/12/2026, com 95,8 mm em 24 h e alagamento no Centro Cívico, na Av. Bandeirantes e na região do Flamengo. Ver `csv/Alagamentos.csv`.

## Fontes dos dados

- Chuva: CHIRPS (mensal e diária, 2021–2026); estação INMET A726 Piracicaba (a mais próxima, 30,2 km)
- Relevo: SRTM via AWS Terrain Tiles (Terrarium)
- Rios e locais de alagamento: OpenStreetMap / Nominatim
- Solos: IBGE BDIA (1:250.000)
- Uso do solo: MapBiomas Coleção 11 (2025)
- Ver `csv/Fontes.csv` e `expansao/expansao_fontes.md` para as fontes com data de acesso.

## Como rodar

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install scikit-learn pandas joblib requests matplotlib pillow openpyxl
python3 modelo/train_model.py   # retreina o modelo e regenera a tabela
python3 build_mapa.py           # regenera mapa-interativo.html
```

## Próximos passos

- Rótulos reais da Defesa Civil de Americana
- Traçado vetorial dos rios e chuva do CEMADEN
- Alerta com previsão de chuva e relatos de moradores no mapa

A planilha completa (`.xlsx`), os mapas em PNG e o modelo treinado (`.joblib`) são arquivos binários e não estão neste repositório — os mesmos dados estão nos CSVs.

Autor: Antonio Rael de Paiva (github.com/raellpaiva)
