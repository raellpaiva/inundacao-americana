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

## Método (v2 — 09/12/2026)

**Modelo:** random forest (Pipeline sklearn + calibração sigmoid). Treino v2 em 09/12/2026. Relatório completo em `modelo/modelo_relatorio.md`; métricas em `modelo/resultados_v2.json`.

- **Base:** grade fina de 1.200 pontos (40×30) sobre Americana-SP (`modelo/tabela_modelagem.csv`).
- **Variáveis usadas no treino:** altitude, declividade, distância até o rio mais próximo (traçado real OSM), HAND, TWI, acúmulo de fluxo, curvatura, confiança do solo e tipo de solo (one-hot via Pipeline). O uso do solo (MapBiomas, Coleção 11, 2025) faz parte da base de dados do projeto (`csv/Uso_do_solo.csv`); a tentativa de ler o raster MapBiomas por ponto falhou (403 neste ambiente) e a classe `Area_Urbana` do solo continua como indicador de impermeabilização. A distância até o local de alagamento mais próximo e as métricas de chuva ficaram fora do treino de propósito: a primeira é circular (o rótulo foi definido a partir dela) e as segundas são constantes para todos os pontos.
- **Rótulo v2 por geometria:** um ponto foi marcado como "alagou" se fica a até **250 m da linha** de uma rua citada nos eventos ou do traçado do Ribeirão Quilombo (OpenStreetMap). Positivos: 36 de 1.200 pontos (3.0%) — na v1 eram 61, com raio de 800 m de um ponto único.
- **Risco previsto (probabilidades out-of-fold):** alto 45, médio 42, baixo 1113. Cortes pela curva precisão-recall: alto ≥ 0.178, médio ≥ 0.047 (nada de 0,33/0,66 fixos).
- **Métricas (validação espacial por blocos, out-of-fold, rótulo v2):** PR-AUC 0.434 (IC 95% 0.298–0.624); ROC-AUC 0.935; precisão 0.562; recall 0.250; F1 0.346. A regressão logística marcou PR-AUC 0.416. Na v1, o teste aleatório dava ROC-AUC 0,975 e F1 0,595 — números inflados pelo vazamento espacial; a queda é esperada e correta.
- **Aviso honesto:** as métricas medem o quanto o modelo reproduz a regra de rotulagem por proximidade (agora por geometria), **não** uma validação contra alagamentos observados ponto a ponto. O modelo não foi validado com dados de campo nem com eventos fora da amostra. **Não usar para decisões de moradia, obras ou evacuação.**

## O que mudou da v1 para a v2

1. **Validação espacial:** split aleatório e KFold com shuffle → StratifiedGroupKFold por blocos (4 folds) + leave-one-âncora-out (PR-AUC 0.386) + leave-one-event-out (PR-AUC 0.439). PR-AUC virou a métrica principal, com IC 95% por bootstrap. GroupKFold espacial: PR-AUC 0.385.
2. **Baselines:** regressão logística e regras simples ("perto do rio", "altitude baixa") comparadas na mesma validação; permutation importance substituiu a importância por impureza. No rótulo v1 a logística venceu o RF; no rótulo v2 calibrado, o RF venceu.
3. **Rótulo por geometria:** 800 m de ponto único → 250 m da linha real (ruas e Quilombo, via OSM; Overpass indisponível, geometrias em `expansao/geometrias_osm.json`). Positivos: 61 → 36 (34 saíram, 9 entraram).
4. **Variáveis físicas:** HAND, TWI, acúmulo de fluxo e curvatura de MDE ~35 m (D8/pysheds); distância ao traçado real do rio; `solo_confianca` no lugar da imputação silenciosa. As físicas não melhoraram a PR-AUC (o D8 não reproduz o Quilombo no SRTM); o solo ajuda um pouco.
5. **Pipeline e calibração:** Pipeline sklearn (prevê pontos novos), calibração sigmoid, cortes pela curva precisão-recall, mapa com probabilidades out-of-fold.
6. **Qualidade de código:** parâmetros em `modelo/config.py`, `requirements.txt` com versões fixas, 8 testes pytest em `tests/`, relatório gerado a partir de `modelo/resultados_v2.json` (sem números fixos no texto).
7. **Segurança da mensagem (app):** "Risco baixo" virou "Baixa suscetibilidade", com aviso visível no cartão de resultado ("isso não garante segurança") e a base do resultado ("proximidade a alagamentos registrados e características do terreno"). Emergência 199/193 sempre à vista.
8. **Resultado mais correto (app):** o ponto mais próximo da grade foi substituído por interpolação IDW dos 4 vizinhos; se o ponto mais próximo estiver a mais de 500 m, o app avisa que o endereço está longe da grade. O retângulo de limites foi substituído pelo polígono do município (IBGE, malha 3501608, 182 vértices).
9. **Números dinâmicos (app):** contadores, legenda e filtros agora vêm de `SITE_DATA.meta`, gerado por `site-build/build_site_data.py` a partir da tabela final do v2 (1.200 pontos; 45 alto / 42 médio / 1.113 baixo; cortes 0,047/0,178).
10. **Service worker (app):** cache-first → stale-while-revalidate para `app.js`/`data.js` e o shell; versão gerada automaticamente por hash (`site-build/build_sw_version.py`), com aviso "Nova versão disponível, atualizar". Leaflet 1.9.4 e fontes IBM Plex hospedados localmente (sem CDN); o app funciona offline.
11. **Geocodificação (app):** debounce, cache de consultas em localStorage (7 dias), limite de 1 requisição por segundo ao Nominatim e mensagens de erro distintas (sem internet, endereço não encontrado, geolocalização negada/expirada).
12. **Acessibilidade e desempenho (app):** `aria-live` no resultado, foco gerenciado após a consulta, contraste revisado (badge "baixo" corrigido para 7,13:1), descrição textual do mapa, `preferCanvas` no Leaflet e ícones do manifest separados em `any` e `maskable`.
13. **Privacidade e testes (app):** texto curto informando que o endereço digitado é enviado ao ViaCEP e ao Nominatim só para localizar, e que a localização do celular não é guardada. Teste de fumaça Playwright em `site/tests/` (CEP, rua, localização, endereço inexistente e privacidade) — 2/5 passaram neste ambiente; os 3 testes de consulta precisam de internet para rodar.

**Fase 3 (só o plano, em `docs/fase3-plano.md`):** botão "Reportar alagamento" (backend, moderação, LGPD) e modelo dependente da chuva para alertas — nada implementado; depende de decisões do Antonio.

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
