#!/usr/bin/env python3
"""Gera a VERSION do service worker a partir do hash do conteúdo dos
arquivos do app shell e a escreve em site/assets/sw.js.

RODAR ANTES DE CADA DEPLOY (depois de qualquer alteração em site/):
    python3 site-build/build_sw_version.py

Sem isso, o cache do service worker não muda e os usuários continuam
recebendo a versão antiga do app. A VERSION é o hash SHA-256 (12
caracteres) do conteúdo concatenado dos arquivos listados em APP_SHELL
em sw.js; qualquer alteração em app.js, data.js, style.css, index.html,
vendor/ ou fontes gera uma VERSION nova, e o app avisa o usuário com
"Nova versão disponível, atualizar"."""
import hashlib
import os
import re

REPO = "/home/hatch/workspace/projetos/inundacao-americana-repo"
SITE = os.path.join(REPO, "site")
SW = os.path.join(SITE, "assets", "sw.js")

with open(SW, encoding="utf-8") as f:
    sw = f.read()

m = re.search(r"var APP_SHELL = \[(.*?)\];", sw, re.S)
if not m:
    raise SystemExit("APP_SHELL não encontrado em sw.js")
files = re.findall(r"'([^']+)'", m.group(1))

h = hashlib.sha256()
for rel in files:
    # '/' é servido como index.html
    rel = "/index.html" if rel == "/" else rel
    path = os.path.join(SITE, rel.lstrip("/"))
    if not os.path.exists(path):
        raise SystemExit(f"arquivo do app shell não existe: {path}")
    with open(path, "rb") as f:
        h.update(f.read())
    h.update(rel.encode("utf-8"))

version = "inundacao-americana-" + h.hexdigest()[:12]
sw_new = re.sub(r"var VERSION = '[^']*';",
                f"var VERSION = '{version}';", sw, count=1)
if sw_new == sw:
    raise SystemExit("não consegui substituir a linha VERSION em sw.js")
with open(SW, "w", encoding="utf-8") as f:
    f.write(sw_new)
print(f"OK: VERSION = {version} ({len(files)} arquivos no app shell)")
