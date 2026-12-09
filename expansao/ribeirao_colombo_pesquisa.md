# Ribeirão Colombo — pesquisa de traçado verificado

Data da pesquisa: 09/12/2026. Endereço de referência: Rua Valência, 155, Jardim Bertoni, Americana-SP — Nominatim: (-22.7389701, -47.2798650).

## Resultado

**Não existe traçado ou ponto verificado do Ribeirão Colombo em nenhuma das fontes consultadas.** Por isso nenhum arquivo `ribeirao_colombo_trace.csv/.geojson` foi criado — não há coordenada verificada para salvar, e inventar uma seria erro.

## O que foi verificado (existência, sem coordenadas)

- ANA, "São Paulo – Bacia do Piracicaba" (quadro de enquadramento, Classe 3): "Ribeirão Colombo até a confluência com o Rio Piracicaba, no Município de Americana". https://www.ana.gov.br/arquivos/institucional/sag/CobrancaUso/BaciaPCJ/Textos/Sao_Paulo-Bacia_do_Piracicaba.pdf
- ALESP, Notas de Plenário (23/04/2008): nascente em Campinas, atravessa Hortolândia, recebe afluentes de Paulínia, Sumaré e Nova Odessa e deságua no Rio Piracicaba. https://www.al.sp.gov.br/noticia/?id=308926
- Câmara de Nova Odessa, Requerimento 248/2024: pergunta sobre o desassoreamento "do Ribeirão Colombo do trecho que compreende a Cidade de Nova Odessa". https://siscam.camaranovaodessa.sp.gov.br/arquivo?Id=131404
- UFSCar (Petean, 2011): "Caracterização das áreas de preservação permanente da sub-bacia do ribeirão Colombo, município de Americana-SP" — existe, mas o texto/mapa não foi localizado online.

## O que foi checado e NÃO contém o Colombo

| Fonte | Checagem | Resultado |
|---|---|---|
| Nominatim (OSM) | busca "Ribeirão Colombo, Americana, SP" | 0 resultados |
| OSM, API map (7 tiles: centro, leste, norte, sul, noroeste, Nova Odessa, Sumaré) | busca por "colombo" no XML | 0 ocorrências |
| SP Águas / DAEE, WFS `sibh:hidrografia_completa` (base GISAT 1:50.000) | `NomeTrecho ILIKE '%Colombo%'` + contagem (resultType=hits) | 0 feições (controle: Quilombo = 313) |
| IBGE BC250 2023, `hid_trecho_drenagem_l` (1.599.240 registros varridos) | busca por "Colombo" no campo `nome` | 4 ocorrências, nenhuma é o Ribeirão Colombo: 3× "Igarapé Colombo" no Acre (lon ≈ -71,2, lat ≈ -9,0) e 1× "Córrego do Colombo" no Vale do Paraíba (lon -45,42..-45,37, lat -22,61..-22,54) |
| Câmara de Americana, SISCAM doc. 363392, diagnóstico dos cursos d'água (texto integral, 577 mil caracteres) | busca por "colombo" | 0 ocorrências; cobre ~30 córregos, o Colombo não está entre eles |
| DAE Americana, Plano de Saneamento SES Vol. I (texto) | busca por "colombo" | 0 ocorrências |
| DAE Americana, Plano de Saneamento SES Vol. IV, Planta Geral (p. 14) | inspeção visual do mapa | rios não rotulados em escala legível; não há rótulo "Colombo" identificável |
| SEMIL, ArcGIS `SubBacias_do_Estado_de_São_Paulo` (FeatureServer 0 e 2) | campos da camada | sem campo de nome — não permite identificar a sub-bacia do Colombo |

## Candidatos NÃO verificados no OSM (leste de Americana)

Dois córregos sem nome no OSM, na região leste. **Nenhum deles pode ser chamado de Colombo sem fonte que o nomeie.**

- Cadeia A (oeste): ways OSM 548638856 + 538398225 + 711144381 + 711144382; de (-22.72643, -47.29958) a (-22.70680, -47.32086), rumo ao Rio Piracicaba, mas termina ~1,4 km antes dele (Piracicaba nessa longitude está em lat ≈ -22,689..-22,694). Ponto mais próximo da Rua Valência: (-22.724626, -47.299776), **2.591 m** (haversine ponto-a-segmento).
- Cadeia B (leste): ways OSM 539135197 + 539135195 + 539135196 + 539135189 + 538399774; de (-22.72316, -47.29039) a (-22.70540, -47.27975), rumo ao Rio Atibaia, mas termina ~0,5 km antes dele (Atibaia nessa longitude está em lat ≈ -22,7006). Ponto mais próximo da Rua Valência: (-22.723158, -47.290389), **2.063 m**.

Cálculo: fórmula de Haversine (R = 6.371.000 m), distância mínima ponto-a-segmento sobre a polilinha, a partir de (-22.7389701, -47.2798650). Valores válidos apenas para os córregos sem nome indicados; **não são a distância até o Ribeirão Colombo**.

## O que falta para verificar o traçado

1. Shapefile oficial com o nome: base hidrográfica ottocodificada da ANA (BHO) ou a base do DAEE/CETESB de enquadramento com o atributo de nome — as duas bases consultadas (GISAT via WFS e BC250) não trazem o nome.
2. Ou o mapa da sub-bacia do trabalho da UFSCar (Petean, 2011).
3. Ou levantamento em campo / confirmação da Prefeitura de Americana ou do DAE (o diagnóstico SISCAM 363392 não cobre o Colombo).

## Arquivos de trabalho

- Este relatório: `expansao/ribeirao_colombo_pesquisa.md`
- Não foi criado `expansao/ribeirao_colombo_trace.csv` (sem traçado verificado).

## Decisão de Antonio (09/12/2026)

Antonio decidiu **manter o Ribeirão Colombo no projeto**, porque foi onde houve a inundação mais recente (07–08/12/2026, ponte sobre o Colombo com campo de futebol e parque alagados — vídeo de @silvafernandafabianada, https://www.instagram.com/p/DgtfeRHER1S/).

O que foi feito, sem inventar traçado nem coordenada:

- `csv/Rios.csv`: 8º curso, Ribeirão Colombo, com latitude/longitude em branco e a observação de que o traçado não foi verificado.
- `alagamentos.json` e `csv/Alagamentos.csv`: a ponte sobre o Colombo entrou nos locais do evento ALG-2026-12-06, com a fonte do vídeo e a ressalva de que a localização exata da ponte não foi georreferenciada.
- O site (Vercel) passa a mostrar o Colombo no evento de dezembro de 2026, após regenerar `data.js` e republicar.

O que continua sem verificação: o traçado do rio, a localização exata da ponte e a distância da Rua Valência até o Colombo. Nada disso foi incluído no modelo (o modelo continua com os 7 cursos com ponto de referência). Para verificar o traçado, seguem valendo os 3 caminhos acima (shapefile oficial com o nome, mapa da UFSCar 2011, ou confirmação da Prefeitura/DAE).
