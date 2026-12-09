"""Item 3 (v2) — Rótulo por geometria (linhas e buffers).

Substitui o rótulo v1 ("a até 800 m de um ponto único") por geometria real:

- Ruas citadas nos eventos (9 das 14 âncoras): o traçado vem do OSM
  (expansao/geometrias_osm.json, buscado por geometrias_osm.py). O ponto
  passa a ser positivo se está a até BUFFER_RUA_M (250 m) da LINHA da rua.
- Âncoras que são pontos, não ruas (Centro Cívico, Mercado Municipal,
  Terminal Rodoviário, Parque Ecológico, Cemitério da Saudade): buffer de
  250 m ao redor do ponto — menor que os 800 m da v1 porque o ponto É o
  local (prédio, parque), não um ponto arbitrário sobre uma rua longa.
- Ribeirão Quilombo: buffer de 250 m sobre o traçado OSM, se existir; se
  não existir, mantém-se o buffer de 500 m do ponto de referência (v1) e
  documenta-se a lacuna.

Por que 250 m: o raio de 800 m da v1 existia para compensar o fato de a
âncora ser um ponto único sobre ruas de quilômetros de extensão; com a
linha real, 250 m cobre ~1 célula da grade (espaçamento ~350 m) ao redor
do eixo da rua/rio — mais honesto e menos inflado.

O rótulo antigo fica como coluna "alagou" (v1) para comparação; o novo é
"alagou_v2". Novas colunas: distancia_rua_m, distancia_ponto_m,
distancia_rio_v2_m, rio_v2_mais_proximo, distancia_quilombo_linha_m.
A distância ao rio v2 (todos os rios, traçado real) NÃO entra no rótulo —
só o Quilombo transborda nos eventos — mas entra como variável no item 4.

Rótulos reais da Defesa Civil: se existir
expansao/rotulos_defesa_civil.csv com colunas lat, lon, data
(opcional: evento_id, local), cada ponto vira um positivo observado com
buffer de 250 m e é somado ao alagou_v2. O arquivo NÃO existe hoje; o
código não falha sem ele (ver carregar_rotulos_defesa_civil em geo_utils).

Uso: .venv/bin/python modelo/rotulo_v2.py
Saída: tabela_modelagem.csv atualizada + resultados_v2.json (item 3) +
seção no relatório.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (BUFFER_QUILOMBO_FALLBACK_M, BUFFER_RIO_M, BUFFER_RUA_M,
                    GEOMETRIAS_OSM_JSON, QUILOMBO_REF, TABELA_CSV)
from geo_utils import (carregar_ancoras, carregar_rotulos_defesa_civil,
                       densificar_linha, distancia_a_linhas,
                       distancia_mais_proxima, haversine_m,
                       rotulo_por_buffer)
from report_sections import (carregar_resultados, fmt, salvar_resultados,
                             upsert_secao)

# Âncoras que são pontos (não ruas) — buffer ao redor do ponto.
ANCORAS_PONTO = [
    "Centro Cívico",
    "Mercado Municipal",
    "Terminal Rodoviário de Americana",
    "Parque Ecológico de Americana",
    "Cemitério da Saudade",
]


def main():
    df = pd.read_csv(TABELA_CSV)
    lat = df["latitude"].values
    lon = df["longitude"].values
    ancoras = carregar_ancoras()
    nomes_curtos = {k.split(",")[0]: v for k, v in ancoras.items()}

    with open(GEOMETRIAS_OSM_JSON, encoding="utf-8") as f:
        geo = json.load(f)

    # --- distância às ruas dos eventos (linhas densificadas a ~25 m) ---
    linhas_ruas = []
    ruas_sem_geometria = []
    for nome, linhas in geo["ruas"].items():
        if not linhas:
            ruas_sem_geometria.append(nome)
            continue
        for linha in linhas:
            linhas_ruas.append(densificar_linha(linha, passo_m=25.0))
    if linhas_ruas:
        df["distancia_rua_m"] = distancia_a_linhas(lat, lon, linhas_ruas)
    else:
        df["distancia_rua_m"] = np.nan
    print(f"ruas com geometria: {len(geo['ruas']) - len(ruas_sem_geometria)}/{len(geo['ruas'])}; "
          f"sem geometria: {ruas_sem_geometria}")

    # --- distância às âncoras-ponto ---
    pts_ponto = [nomes_curtos[n] for n in ANCORAS_PONTO]
    d_ponto, _ = distancia_mais_proxima(lat, lon, pts_ponto)
    df["distancia_ponto_m"] = np.round(d_ponto, 1)

    # --- distância a TODOS os rios (traçado real) — variável do item 4 ---
    linhas_rios = {}
    rios_sem_geometria = []
    for nome, linhas in geo["rios"].items():
        if not linhas:
            rios_sem_geometria.append(nome)
            continue
        linhas_rios[nome] = [densificar_linha(l, passo_m=25.0) for l in linhas]
    if linhas_rios:
        todas = [l for v in linhas_rios.values() for l in v]
        df["distancia_rio_v2_m"] = distancia_a_linhas(lat, lon, todas)
        # rio mais próximo: menor distância por rio
        dist_por_rio = {nome: distancia_a_linhas(lat, lon, v)
                        for nome, v in linhas_rios.items()}
        mat = pd.DataFrame(dist_por_rio)
        df["rio_v2_mais_proximo"] = mat.idxmin(axis=1)
    else:
        df["distancia_rio_v2_m"] = np.nan
        df["rio_v2_mais_proximo"] = None
    print(f"rios com geometria: {list(linhas_rios)}; sem: {rios_sem_geometria}")

    # --- Quilombo: linha se existir, senão fallback do ponto (v1) ---
    quilombo_linha = linhas_rios.get("Ribeirão do Quilombo")
    if quilombo_linha:
        df["distancia_quilombo_linha_m"] = distancia_a_linhas(lat, lon, quilombo_linha)
        d_quilombo = df["distancia_quilombo_linha_m"].values
        quilombo_modo = f"linha OSM ({len(quilombo_linha)} segmentos), buffer {BUFFER_RIO_M} m"
    else:
        df["distancia_quilombo_linha_m"] = np.nan
        d_quilombo = haversine_m(lat, lon, QUILOMBO_REF[0], QUILOMBO_REF[1])
        quilombo_modo = (f"FALLBACK: ponto de referência, buffer "
                         f"{BUFFER_QUILOMBO_FALLBACK_M} m (traçado não encontrado no OSM)")
    print("Quilombo:", quilombo_modo)

    # --- rótulo v2 (função pura em geo_utils, testada em tests/) ---
    buf_quil = BUFFER_RIO_M if quilombo_linha else BUFFER_QUILOMBO_FALLBACK_M
    d_rua = df["distancia_rua_m"].values
    # ruas sem geometria: fallback ao ponto da âncora com o mesmo buffer
    if ruas_sem_geometria:
        pts_falta = [nomes_curtos[n] for n in ruas_sem_geometria]
        d_falta, _ = distancia_mais_proxima(lat, lon, pts_falta)
        d_rua = np.minimum(d_rua, d_falta)
    alagou_v2 = rotulo_por_buffer(d_rua, df["distancia_ponto_m"].values,
                                  d_quilombo, buffer_rua_m=BUFFER_RUA_M,
                                  buffer_quilombo_m=buf_quil)

    # --- rótulos reais da Defesa Civil, se o arquivo existir ---
    dc = carregar_rotulos_defesa_civil()
    n_dc = 0
    if dc is not None and len(dc):
        d_dc, _ = distancia_mais_proxima(
            lat, lon, list(zip(dc["lat"].values, dc["lon"].values)))
        alagou_v2 = (alagou_v2 | (d_dc <= BUFFER_RUA_M).astype(int)).astype(int)
        n_dc = int(((d_dc <= BUFFER_RUA_M) & (alagou_v2 == 1)).sum())
        print(f"Defesa Civil: {len(dc)} pontos carregados; {n_dc} pontos da grade no buffer")
    else:
        print("Defesa Civil: arquivo expansao/rotulos_defesa_civil.csv não existe; nada somado")

    df["alagou_v2"] = alagou_v2
    n_v1 = int(df["alagou"].sum())
    n_v2 = int(df["alagou_v2"].sum())
    inter = int(((df["alagou"] == 1) & (df["alagou_v2"] == 1)).sum())
    so_v1 = int(((df["alagou"] == 1) & (df["alagou_v2"] == 0)).sum())
    so_v2 = int(((df["alagou"] == 0) & (df["alagou_v2"] == 1)).sum())
    print(f"positivos v1: {n_v1} | v2: {n_v2} | interseção: {inter} | só v1: {so_v1} | só v2: {so_v2}")

    df.to_csv(TABELA_CSV, index=False, encoding="utf-8")
    print("tabela atualizada:", TABELA_CSV)

    res = carregar_resultados()
    res["itens"]["3_rotulo_v2"] = {
        "descricao": "Rótulo por geometria: buffer 250 m sobre linhas OSM (ruas) e pontos-âncora; Quilombo por linha (250 m) ou fallback ponto (500 m)",
        "buffer_rua_m": BUFFER_RUA_M,
        "buffer_rio_m": BUFFER_RIO_M,
        "buffer_quilombo_fallback_m": BUFFER_QUILOMBO_FALLBACK_M,
        "ruas_com_geometria": [n for n, v in geo["ruas"].items() if v],
        "ruas_sem_geometria_fallback_ponto": ruas_sem_geometria,
        "rios_com_geometria": list(linhas_rios),
        "rios_sem_geometria": rios_sem_geometria,
        "quilombo_modo": quilombo_modo,
        "positivos_v1": n_v1,
        "positivos_v2": n_v2,
        "intersecao_v1_v2": inter,
        "so_v1": so_v1,
        "so_v2": so_v2,
        "prevalencia_v2_pct": round(100 * n_v2 / len(df), 2),
        "rotulos_defesa_civil": {"arquivo_existe": dc is not None,
                                 "n_pontos": int(len(dc)) if dc is not None else 0,
                                 "n_pontos_grade_no_buffer": n_dc},
        "distancia_rio_v2_m": {
            "min": float(df["distancia_rio_v2_m"].min()),
            "mediana": float(df["distancia_rio_v2_m"].median()),
            "media": round(float(df["distancia_rio_v2_m"].mean()), 1),
            "max": float(df["distancia_rio_v2_m"].max()),
            "n_menos_500m": int((df["distancia_rio_v2_m"] <= 500).sum()),
        },
        "distancia_rio_v1_m_para_comparar": {
            "min": float(df["distancia_rio_m"].min()),
            "mediana": float(df["distancia_rio_m"].median()),
            "media": round(float(df["distancia_rio_m"].mean()), 1),
        },
    }
    salvar_resultados(res)

    corpo = f"""**O que mudou:** o rótulo deixou de ser "a até 800 m de um ponto único" e
passou a usar a geometria real: buffer de **{BUFFER_RUA_M} m sobre a linha** das
ruas citadas nos eventos (traçado do OpenStreetMap — Nominatim + API do OSM,
porque a Overpass API estava indisponível neste ambiente em 09/12/2026:
banimento em overpass-api.de, 429/timeout em kumi, erro de banco de dados em
private.coffee; geometrias em `expansao/geometrias_osm.json`) e buffer de
{BUFFER_RUA_M} m ao redor das âncoras que são pontos (Centro Cívico, Mercado
Municipal, Terminal Rodoviário, Parque Ecológico, Cemitério da Saudade).
O Ribeirão Quilombo usa o traçado OSM ({quilombo_modo}).

**Por que 250 m e não 800 m:** o raio de 800 m da v1 existia para compensar o
fato de a âncora ser um ponto único sobre ruas de quilômetros de extensão.
Com a linha real, 250 m cobre ~1 célula da grade (espaçamento ~350 m) ao
redor do eixo da rua ou do rio — mais honesto e menos inflado.

**Contagens (1.200 pontos):** positivos v1: **{n_v1}**; positivos v2:
**{n_v2}** ({100*n_v2/len(df):.1f}%); interseção: {inter}; só v1: {so_v1}
(pontos que eram positivos pelo raio de 800 m mas estão a mais de 250 m de
qualquer rua/rio — o raio antigo inflava a área); só v2: {so_v2}.

**Cobertura OSM:** ruas com geometria: {len(geo['ruas']) - len(ruas_sem_geometria)}/{len(geo['ruas'])}
{('— sem geometria (fallback ao ponto da âncora, mesmo buffer): ' + ', '.join(ruas_sem_geometria)) if ruas_sem_geometria else '— todas as 9 ruas foram encontradas.'}
Rios com traçado: {', '.join(f"{n} ({sum(len(l) for l in v)} vértices)" for n, v in linhas_rios.items()) if linhas_rios else 'nenhum'}.
Atenção: os traçados de Córrego Pylles e Córrego do Parque vieram como
fragmentos curtos (9 e 17 vértices) — o Nominatim só indexa parte desses
córregos urbanos. A distância até eles está superestimada onde o traçado
falta; o Quilombo (150 vértices) é o único traçado completo. O Rio
Piracicaba não tem traçado: a única resposta do Nominatim era a rua "Rua
Rio Piracicaba", descartada pela checagem de tag (`waterway`) — usar a rua
como rio teria corrompido a distância.
{('Sem traçado no OSM: ' + ', '.join(rios_sem_geometria) + '. O Ribeirão Colombo continua sem traçado verificado (ver `expansao/ribeirao_colombo_pesquisa.md`) — nada foi inventado.') if rios_sem_geometria else ''}

**Distância ao rio (nova, traçado real):** mediana
{float(df['distancia_rio_v2_m'].median()):.0f} m (v1, a 1 ponto por rio: mediana
{float(df['distancia_rio_m'].median()):.0f} m); {int((df['distancia_rio_v2_m'] <= 500).sum())}
pontos a menos de 500 m de um rio (v1: {int((df['distancia_rio_m'] <= 500).sum())}).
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
"""
    upsert_secao("ITEM3", "Rótulo v2 por geometria (v2 — item 3)", corpo)
    print("resultados salvos; seção escrita no relatório.")


if __name__ == "__main__":
    main()
