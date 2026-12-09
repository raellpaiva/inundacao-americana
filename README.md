# Previsão de inundações em Americana-SP

Projeto de Machine Learning para mapear as áreas de Americana-SP com maior risco de inundação, ajudando moradores, Defesa Civil e prefeitura a prevenir e responder melhor às enchentes.

**Página pública do projeto:** https://muse.ai/s/mapa-de-risco-de-inundacao-e81a336e-kxz7oxp4oxjfxxxi/ZU0eEnsIoMc__7SDFAKYcJYjedS4n9-WIaSTMYZgWGM

## O que tem aqui

- `csv/` — base de dados em CSV, um arquivo por conjunto: chuva, relevo, rios, solos, uso do solo, eventos de alagamento e fontes
- `modelo/` — modelo Random Forest v1, tabela de modelagem (1.200 pontos) e relatório com métricas
- `expansao/` — camadas expandidas (relevo fino, chuva diária, distância até rios, solos) e âncoras de alagamento
- `mapa-interativo.html` — mapa interativo com os pontos coloridos por risco; abre no navegador, sem servidor
- `build_mapa.py`, `build_mapa_png.py` — geradores do mapa interativo e do mapa em PNG

## Modelo v1 (Random Forest)

- 1.200 pontos (grade 40×30), 61 positivos (5,1%)
- Risco previsto: alto 60, médio 53, baixo 1.087
- Teste (300 pontos): acurácia 0,950; precisão 0,500; recall 0,733; F1 0,595; ROC-AUC 0,975
- Rótulo v1 por proximidade: ponto positivo se está a até 800 m de um local de alagamento conhecido ou a até 500 m do Ribeirão Quilombo
- Aviso honesto: as métricas medem o quanto o modelo reproduz a regra de rotulagem por proximidade, não uma validação contra alagamentos observados ponto a ponto. **Não usar para decisões de moradia, obras ou evacuação.**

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
