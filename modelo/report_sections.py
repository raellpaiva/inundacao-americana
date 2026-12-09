"""Ajuda para o relatório v2: guarda resultados em resultados_v2.json e
reescreve seções delimitadas de modelo_relatorio.md a partir dos valores
calculados — sem números fixos no texto do relatório.

Cada seção é delimitada por:
  <!-- V2-<CHAVE>-START --> ... <!-- V2-<CHAVE>-END -->
e pode ser reescrita quantas vezes for preciso.
"""
import json
import os

from config import RELATORIO_MD, RESULTADOS_JSON


def carregar_resultados():
    if os.path.exists(RESULTADOS_JSON):
        with open(RESULTADOS_JSON, encoding="utf-8") as f:
            return json.load(f)
    return {"versao": "v2", "itens": {}}


def salvar_resultados(res):
    with open(RESULTADOS_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
        f.write("\n")


def upsert_secao(chave, titulo, corpo):
    """Insere ou substitui a seção `chave` em modelo_relatorio.md.

    A seção é colocada logo antes de "## O que melhoraria o modelo" quando
    é nova; se já existe, só o conteúdo entre os marcadores é trocado.
    """
    inicio = f"<!-- V2-{chave}-START -->"
    fim = f"<!-- V2-{chave}-END -->"
    bloco = f"{inicio}\n\n## {titulo}\n\n{corpo.rstrip()}\n\n{fim}\n"
    with open(RELATORIO_MD, encoding="utf-8") as f:
        texto = f.read()
    if inicio in texto:
        antes = texto[: texto.index(inicio)]
        depois = texto[texto.index(fim) + len(fim):]
        texto = antes + bloco.rstrip("\n") + depois
    else:
        ancora = "## O que melhoraria o modelo"
        if ancora in texto:
            texto = texto.replace(ancora, bloco + "\n" + ancora, 1)
        else:
            texto = texto.rstrip() + "\n\n" + bloco
    with open(RELATORIO_MD, "w", encoding="utf-8") as f:
        f.write(texto)


def fmt(v, casas=3):
    return f"{v:.{casas}f}" if v is not None else "—"


def fmt_ic(valor, ic):
    if valor is None or ic is None:
        return "—"
    return f"{valor:.3f} (IC 95% {ic[0]:.3f}–{ic[1]:.3f})"
