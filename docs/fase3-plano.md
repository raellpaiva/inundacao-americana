# Fase 3 — Plano (não implementado)

Plano do que vem depois da v2 do app (itens 7–13). Nada aqui foi
implementado: este documento só define as decisões, as opções e a ordem
sugerida, para o Antonio decidir antes de qualquer código.

Estado atual (fim da v2): PWA estático (HTML/CSS/JS + Leaflet) no Vercel,
dados gerados por `site-build/build_site_data.py` a partir de
`modelo/tabela_modelagem.csv`; consulta por CEP (ViaCEP → Nominatim), por
rua e por GPS; resultado por interpolação IDW dos 4 pontos vizinhos;
polígono do município (IBGE 3501608) embutido nos dados. Sem backend:
não há servidor, banco de dados nem contas de usuário. Qualquer item
abaixo que precise guardar dados de moradores exige um backend novo.

---

## (a) Botão "Reportar alagamento" — gerar rótulos reais futuros

### O que é
Um botão no app ("Reportar alagamento aqui") que permite a um morador
informar que um endereço alagou, com data/hora aproximada, profundidade
aproximada (ex.: "na altura do tornozelo / do joelho / da cintura / cobriu
o carro"), foto (opcional) e um campo de texto curto. Cada relato vira um
candidato a rótulo real ("alagou") para retreinar o modelo — hoje o modelo
só conhece os 10 eventos e as 14 âncoras levantados manualmente.

### Por que precisa de backend
O app atual é só arquivos estáticos: não há onde guardar um relato. As
opções, do mais simples ao mais completo:

| Opção | Como funciona | Custo | Esforço |
|---|---|---|---|
| 1. Formulário → planilha | O botão abre um Google Forms (ou similar); as respostas caem numa planilha que o Antonio revisa | Grátis | Baixo — só o botão + o form |
| 2. Vercel Serverless + banco grátis | Função serverless no Vercel grava num banco (ex.: Supabase Postgres, plano grátis, ou Turso). O app passa a ter uma API mínima (`POST /api/relatos`) | Grátis nos planos iniciais | Médio — API, banco, painel de revisão |
| 3. Backend próprio (FastAPI no Render/Railway, plano grátis) | Mesmo que a opção 2, mas com servidor próprio e mais controle (ex.: moderação, upload de foto) | Grátis/inicial | Médio-alto |

Recomendação: começar pela **opção 1** (Google Forms) para validar se os
moradores usam, e só migrar para a opção 2 quando houver volume de
relatos que justifique. A opção 1 não exige conta de usuário nem guarda
foto no nosso servidor (o Forms guarda).

### Moderação (obrigatória em qualquer opção)
Relato de morador não pode virar rótulo do modelo sem revisão, porque:
- pode ter erro honesto (endereço errado, data errada, confusão com
  poça d'água);
- pode ter má-fé (relato falso para valorizar/desvalorizar um bairro);
- pode expor dados pessoais (foto com placa de carro, rosto, número da
  casa visível).

Fluxo proposto:
1. Relato entra como **pendente** (nunca aparece no mapa público).
2. O Antonio (ou alguém da Defesa Civil, se topar) revisa: confere se o
   endereço existe, se a data bate com um dia de chuva (CHIRPS/estação)
   e se há outra fonte (foto, vídeo, notícia, outro relato no mesmo dia).
3. Só o relato **aprovado** vira ponto de "alagamento confirmado" e entra
   na próxima versão da tabela de modelagem; o reprovado fica registrado
   com o motivo, sem aparecer no mapa.
4. Regra de ouro: um único relato nunca muda o modelo sozinho — é preciso
   ao menos 2 relatos independentes no mesmo local/data, ou 1 relato +
   confirmação externa (foto/vídeo/notícia/Defesa Civil).

### Privacidade e LGPD
- Não pedir nome, telefone ou CPF. O relato é anônimo por padrão.
- A localização exata do relato (endereço + coordenadas) só aparece no
  mapa público depois de aprovada e agregada (ex.: ponto no meio da rua,
  nunca o número exato da casa).
- Fotos: se houver upload, remover metadados EXIF (GPS da foto) antes de
  guardar; avisar o morador para não fotografar pessoas, placas e
  documentos.
- Informar no formulário, em linguagem simples, o que é guardado e para
  quê (mesmo padrão do aviso de privacidade já presente no app).

### O que precisa ser decidido pelo Antonio
1. Opção de backend: começar pelo Google Forms (recomendado) ou já ir
   para Vercel + Supabase?
2. Quem modera: só o Antonio, ou convidar alguém (Defesa Civil,
   Secretaria de Meio Ambiente)?
3. Qual o critério mínimo de aprovação (2 relatos? 1 relato + foto?)?
4. O relato aprovado aparece no mapa público como ponto de alagamento,
   ou só entra no modelo sem aparecer no mapa?
5. Prazo de revisão: relatos pendentes por mais de quantos dias sem
   revisão são descartados?

### Riscos
- **Relatos falsos ou errados contaminando o modelo** — mitigado pela
  moderação e pela regra de 2 fontes.
- **Baixa adesão** — moradores podem não usar; mitigado por divulgar o
  botão junto com a Defesa Civil e nas redes, e por manter o formulário
  curto (menos de 1 minuto).
- **Exposição de dados pessoais** — mitigado por anonimato, agregação e
  remoção de EXIF.
- **Custo de manutenção** — um backend precisa de alguém olhando; o
  Google Forms não tem esse custo.

---

## (b) Modelo dependente da chuva — alerta com previsão

### O que é
Hoje o modelo responde "este local é suscetível a inundação?" (mapa
estático, sem data). O modelo dependente da chuva responde "este local
provavelmente vai alagar **nesta chuva**?" — uma linha do tempo por
evento: dada a chuva prevista (mm nas próximas horas/dias), qual a
probabilidade de alagamento por local, e um alerta ("chuva forte prevista
para hoje à noite: estes bairros têm maior chance de alagar").

### O que falta para construir
1. **Rótulos por evento, não por local.** Hoje cada ponto tem um único
   `alagou` (0/1) e uma única probabilidade. É preciso, para cada evento
   de chuva conhecido (os 10 eventos + os que vierem dos relatos da
   parte (a)), saber quais locais alagaram **naquele evento** e quanta
   chuva caiu naquele evento (chuva 24h/48h, já parcialmente coletada em
   `alagamentos.json` e `expansao/chuva_diaria.csv`).
2. **Chuva prevista.** Fonte de previsão por hora/dia para Americana:
   - INMET (grátis, API pública, previsão por município);
   - Open-Meteo (grátis, sem chave, previsão horária por coordenada);
   - Climatempo/CPTEC (podem exigir cadastro).
   Recomendação: começar com **Open-Meteo** (sem chave, simples) e
   comparar com o INMET.
3. **Modelo novo (ou extensão do atual).** Opções:
   - **Regra calibrada (mais simples):** para cada ponto, a probabilidade
     de alagar cresce com a chuva prevista segundo uma curva ajustada nos
     eventos conhecidos (ex.: regressão logística com chuva 24h + as
     variáveis atuais do ponto). Fácil de explicar e de auditar.
   - **Modelo de ML por evento (mais trabalhoso):** retreinar com uma
     linha por (ponto, evento), com a chuva do evento como variável.
     Exige a base de eventos da etapa 1 bem montada.
   Recomendação: começar pela regra calibrada; só ir para ML por evento
   se a regra se mostrar insuficiente.
4. **Canal de alerta.** O alerta precisa chegar ao morador sem ele abrir
   o app: notificação push do PWA (precisa de backend para enviar — ver
   parte (a), opção 2/3), ou divulgação via Defesa Civil/WhatsApp. Sem
   backend, o máximo que o app estático faz é mostrar "chuva prevista
   para hoje" quando o morador abre o app — útil, mas não é alerta.

### Limites honestos (não prometer o que não dá)
- Previsão de chuva erra: o alerta é uma **probabilidade**, nunca uma
  certeza ("pode alagar", nunca "vai alagar"). O texto do app precisa
  manter o tom da v2: nada de "seguro".
- Com poucos eventos (10), a calibração por evento é frágil: o modelo
  pode acertar os eventos conhecidos e errar nos novos. É preciso
  validar com eventos futuros antes de divulgar o alerta como
  confiável — e dizer isso no app.
- Alerta falso repetido destrói a confiança: melhor um alerta
  conservador (só avisar quando a chance for alta) do que avisar sempre.

### O que precisa ser decidido pelo Antonio
1. Fonte de previsão de chuva: Open-Meteo (recomendado para começar),
   INMET, ou outra?
2. Começar pela regra calibrada (recomendado) ou já pelo ML por evento?
3. Canal de alerta: só dentro do app (sem backend), notificação push
   (exige backend), ou repassar a previsão para a Defesa Civil divulgar?
4. Qual o limiar para disparar um alerta (ex.: probabilidade > 70% em
   algum bairro? chuva prevista > 50 mm em 24h?) — e quem define esse
   limiar?
5. O alerta mostra nomes de bairros/ruas específicos, ou só "Americana"
   como um todo? (Mostrar rua por rua exige mais confiança no modelo.)

### Riscos
- **Falsa sensação de segurança** (o maior risco): morador vê "sem
  alerta" e acha que está seguro. Mitigado por manter, em todo alerta e
  em todo resultado, o aviso de que o modelo não garante segurança, com
  199/193 sempre à vista — como já faz a v2.
- **Responsabilidade:** um alerta oficial mal dado pode gerar pânico ou
  omissão. Por isso, antes de qualquer alerta público, validar com a
  Defesa Civil de Americana e deixar claro que o projeto é independente,
  não oficial.
- **Dependência de fonte externa:** se a API de previsão cair, o alerta
  some. Mitigado por mostrar a data/hora da última previsão no app e
  avisar quando a previsão estiver desatualizada.

---

## Ordem sugerida

1. **Validar a v2** (deploy, uso real, corrigir o que aparecer).
2. **(a) — fase piloto com Google Forms:** botão no app + formulário +
   moderação manual pelo Antonio. Custo quase zero, gera os primeiros
   rótulos reais e testa a adesão.
3. **(b) — fase 1, só dentro do app:** mostrar a chuva prevista (Open-Meteo)
   junto com o resultado da consulta ("chuva de X mm prevista para hoje"),
   sem alerta automático. Isso já ajuda o morador e não exige backend.
4. **(a) — migrar para backend** (Vercel + Supabase) só se o piloto tiver
   volume: API de relatos, painel de moderação, remoção de EXIF.
5. **(b) — fase 2, regra calibrada + alerta:** com eventos suficientes
   (eventos conhecidos + relatos aprovados), calibrar a curva
   chuva → probabilidade, definir o limiar com a Defesa Civil e só então
   pensar em notificação push.

Nada das fases 2–5 deve começar antes de o Antonio decidir os pontos
listados em "O que precisa ser decidido" de cada parte — em especial quem
modera, qual o limiar de alerta e qual o papel da Defesa Civil.
