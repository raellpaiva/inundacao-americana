"""Testes do modelo v2 — pytest.

Uso: .venv/bin/python -m pytest tests/ -v
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelo"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelo"))

from geo_utils import (carregar_rotulos_defesa_civil, densificar_linha,
                       distancia_a_linhas, haversine_m, rotulo_por_buffer)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_haversine_conhecida():
    # 1 grau de longitude no equador ~ 111.195 m (raio 6.371.000 m)
    d = float(haversine_m(0.0, 0.0, 0.0, 1.0))
    assert d == pytest.approx(111194.93, rel=1e-6)
    # distância zero e simetria
    assert float(haversine_m(-22.73, -47.33, -22.73, -47.33)) == 0.0
    a = float(haversine_m(-22.73, -47.33, -22.74, -47.32))
    b = float(haversine_m(-22.74, -47.32, -22.73, -47.33))
    assert a == pytest.approx(b)
    # ~1,4 km entre dois pontos conhecidos de Americana
    assert 1000 < a < 2000


def test_densificar_e_distancia_a_linha():
    # linha reta de 1 km no equador; ponto sobre ela -> ~0; a 250 m -> ~250
    linha = np.array([[0.0, 0.0], [0.0, 0.009]])  # ~1.000 m
    densa = densificar_linha(linha, passo_m=25.0)
    assert len(densa) >= 40  # 1000/25
    d = distancia_a_linhas(np.array([0.0, 0.00225]), np.array([0.0045, 0.0045]),
                           [densa])
    assert float(d[0]) == pytest.approx(0.0, abs=13.0)  # erro < metade do passo
    assert float(d[1]) == pytest.approx(250.0, abs=15.0)


def test_rotulo_por_buffer():
    # dentro do buffer da rua
    assert rotulo_por_buffer(100, 5000, 5000) == 1
    # exatamente no limite (inclusivo)
    assert rotulo_por_buffer(250, 5000, 5000) == 1
    # fora de tudo
    assert rotulo_por_buffer(251, 5000, 5000) == 0
    # dentro só pelo Quilombo, com buffer de fallback maior
    assert rotulo_por_buffer(5000, 5000, 400, buffer_quilombo_m=500) == 1
    assert rotulo_por_buffer(5000, 5000, 400, buffer_quilombo_m=250) == 0
    # vetorizado
    out = rotulo_por_buffer([100, 9000], [9000, 100], [9000, 9000])
    assert list(out) == [1, 1]


def test_rotulos_defesa_civil_ausente_nao_falha():
    assert carregar_rotulos_defesa_civil("/caminho/que/nao/existe.csv") is None
    assert carregar_rotulos_defesa_civil() is None  # arquivo ainda não existe


def test_rotulos_defesa_civil_formato(tmp_path):
    csv = tmp_path / "rotulos.csv"
    csv.write_text("lat,lon,data,evento_id,local\n-22.73,-47.33,2026-10-26,ALG-X,Av. Teste\n,,2026-10-26,ALG-Y,sem coords\n")
    df = carregar_rotulos_defesa_civil(str(csv))
    assert len(df) == 1  # linha sem lat/lon descartada
    assert df.iloc[0]["lat"] == pytest.approx(-22.73)
    csv2 = tmp_path / "ruim.csv"
    csv2.write_text("latitude,longitude,data\n-22.73,-47.33,2026-10-26\n")
    with pytest.raises(ValueError):
        carregar_rotulos_defesa_civil(str(csv2))


def test_nenhuma_feature_de_treino_deriva_do_rotulo():
    """Garante que o pipeline final não usa variável circular: nenhuma
    feature pode ser (ou derivar de) distancia_ancora_m, do rótulo ou da
    probabilidade prevista."""
    from train_model_v2 import CAT, NUM
    proibidas = {"distancia_ancora_m", "alagou", "alagou_v2", "prob_inundacao",
                 "risco", "distancia_quilombo_m", "ancora_mais_proxima",
                 "distancia_quilombo_linha_m"}
    features = set(NUM) | set(CAT)
    assert features.isdisjoint(proibidas), f"features proibidas: {features & proibidas}"
    assert not any("ancora" in f or "alagou" in f for f in features)
    # e a tabela não pode ter prob_inundacao derivada do treino: ela é OOF
    # (checado no teste de consistência abaixo).


def test_tabela_consistente_com_resultados():
    """tabela_modelagem.csv, resultados_v2.json e cortes coerentes entre si."""
    import json
    df = pd.read_csv(os.path.join(BASE, "modelo", "tabela_modelagem.csv"))
    res = json.load(open(os.path.join(BASE, "modelo", "resultados_v2.json")))
    item5 = res["itens"]["5_pipeline_calibracao"]
    assert len(df) == 1200
    assert int(df["alagou"].sum()) == res["itens"]["3_rotulo_v2"]["positivos_v1"]
    assert int(df["alagou_v2"].sum()) == res["itens"]["3_rotulo_v2"]["positivos_v2"]
    assert int(df["alagou_v2"].sum()) == item5["n_positivos_v2"]
    # distancia_rio_m é o traçado real (item 4)
    assert np.allclose(df["distancia_rio_m"], df["distancia_rio_v2_m"])
    # risco segue os cortes do item 5 aplicados à prob OOF
    c = item5["cortes"]
    esperado = np.where(df["prob_inundacao"] >= c["corte_alto"], "alto",
                        np.where(df["prob_inundacao"] >= c["corte_medio"], "medio", "baixo"))
    assert list(df["risco"]) == list(esperado)
    assert {k: int((df["risco"] == k).sum()) for k in ("alto", "medio", "baixo")} == item5["distribuicao_risco_oof"]
    # colunas que o site usa continuam existindo
    for col in ("latitude", "longitude", "ponto_id", "altitude_m", "declividade_pct",
                "distancia_rio_m", "distancia_ancora_m", "ancora_mais_proxima",
                "prob_inundacao", "risco"):
        assert col in df.columns


def test_distancia_rio_v1_preservada():
    """A distância v1 (1 ponto por rio) continua disponível e igual à fonte."""
    df = pd.read_csv(os.path.join(BASE, "modelo", "tabela_modelagem.csv"))
    fonte = pd.read_csv(os.path.join(BASE, "expansao", "distancia_rios.csv"))
    m = fonte.set_index("ponto_id")["distancia_rio_m"]
    assert np.allclose(df["distancia_rio_v1_m"], df["ponto_id"].map(m))
