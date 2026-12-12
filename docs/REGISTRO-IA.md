# Registro de uso de IA

Exigência da disciplina de Análise e Visualização de Dados. Cada entrada
diz o que foi gerado com apoio de IA, com qual ferramenta, e **como o
resultado foi verificado** — a verificação é a parte que importa.

Ferramenta usada: Claude (Anthropic).

> Este arquivo saiu do repositório na reorganização em camadas de 30/11/2026 e voltou
> em 03/12/2026, agora em `docs/`. As entradas antigas ficam como foram escritas: os
> caminhos citados nelas são os de antes da reorganização (`app/`, `pipeline/` e
> `mcp_server/` hoje ficam em `src/`).

---

## 2026-10-27 — Perfilamento das bases

**O que:** scripts em Python para ler as planilhas da GEVACZ e levantar
estrutura, volumes, tipos e anomalias.

**Verificação:** todos os números do perfilamento foram conferidos contra
a leitura direta dos arquivos. Três erros foram encontrados e corrigidos
durante o processo:

1. A primeira versão do parser de coordenadas assumia escala fixa e
   derrubava DS 3 e DS 5. Detectado porque os dois distritos retornaram
   zero coordenadas válidas, o que era implausível.
2. A segunda versão não tratava sinal invertido e derrubava DS 7 e DS 8.
   Detectado pelo mesmo sintoma.
3. A terceira não tratava graus-minutos-segundos e derrubava DS 6.

O padrão de verificação adotado a partir daí: **resultado zero em um
distrito inteiro é tratado como suspeita de bug, não como achado**, até
inspeção manual do arquivo.

---

## 2026-10-27 — Dicionário de dados

**O que:** redação do documento a partir do perfilamento.

**Verificação:** cada número citado no dicionário foi extraído por script,
não digitado à mão. Os domínios de `OBS` e as fórmulas de IPO e IDO foram
conferidos contra o material de treinamento da própria GEVACZ.

---

## 2026-10-27 — Cruzamento espacial

**O que:** implementação em Python do cálculo de distância e da
classificação de cobertura.

**Verificação:** a execução revelou um sexto formato de coordenada que o
dicionário não havia catalogado (`8. 0194858`, no DS II). Isso foi
detectado porque o distrito aparecia com zero armadilhas georreferenciadas
apesar de ter 420 linhas na aba de georreferenciamento — novamente o
padrão "zero é suspeito".

Também foi testada a hipótese de que a cobertura aparente seria artefato
da completude das coordenadas. A correlação medida, r = 0,78, confirmou a
suspeita e levou à criação do terceiro estado de cobertura.

---

## 2026-11-06 — Pipeline em R

**O que:** tradução para R/tidyverse da lógica validada em Python, mais a
estrutura do repositório.

**Verificação:** o pipeline foi executado sobre as bases reais e sua saída
comparada com a da implementação em Python, por `tests/comparar_py_r.R`.
Resultado da comparação:

| Métrica | R | Python |
|---|---|---|
| Armadilhas georreferenciadas | 2.653 | 2.653 |
| Distância mediana até a EDL | 471 m | 471 m |
| Cobertas a 500 m | 1.418 | 1.418 |
| Distância máxima | 11.379 m | 11.379 m |

**Três defeitos foram encontrados pela comparação, não pela leitura do
código:**

1. `DT_ENVIO_DS` vinha vazia em R e preenchida em Python. Causa: o
   `readxl` infere tipo pelas primeiras 1.000 linhas e a primeira célula
   preenchida é a 17.767. Perda silenciosa de 13.687 valores.
2. `as.Date` com `tryFormats` interrompia a execução em vez de devolver
   `NA` quando nenhum formato casava.
3. O diagnóstico do ganho da normalização da chave media uma simulação do
   identificador, não o identificador real, e reportava zero. Passou a
   guardar a forma crua de ambos os arquivos.

**O que isso reforça:** manter duas implementações independentes da mesma
lógica é o que torna esse tipo de defeito visível. Nenhum dos três
apareceria em uma revisão de código, porque todos falham em silêncio.

---

## 2026-11-06 — Quarto defeito, encontrado na execução em outra máquina

**O que:** ao rodar o pipeline no Windows com `readxl` 1.6.0, a tabela de
latência mostrou `n = 1` em duas das quatro etapas.

**Causa:** `DT_DIG` chega como texto contendo o serial do Excel
(`"46088"`), porque uma única célula da coluna tem uma data escrita à mão
com erro de digitação (`"14/06/20260"`). Essa célula faz o `readxl` tipar
a coluna inteira como texto, e o conversor de datas, que tratava serial
numérico mas não serial em texto, devolvia `NA` para 30.461 valores.

**O que falhou na verificação:** o defeito estava também no ambiente de
desenvolvimento, e passou. O teste `comparar_py_r.R` comparava apenas as
métricas de cobertura; as de latência não eram verificadas. O relatório
de execução mostrava `n = 1` na tela e isso não foi conferido antes da
entrega.

**Correção dupla:** a função `como_data()` passou a aplicar serial,
formatos escritos e faixa de plausibilidade em sequência, em vez de
escolher uma estratégia. E o teste de comparação passou a cobrir as
quatro métricas de latência, em contagem e mediana.

**Lição registrada:** uma tabela impressa no relatório de execução não é
verificação. O que não está no teste automatizado não está verificado.

---

## 2026-11-07 — Cadastro de EDL e mapa de cobertura

**O que:** fusão do pipeline com um trabalho paralelo de cadastro de EDL e
mapa. Entraram a leitura do cadastro sem depender da coluna Nº, as
estações retiradas, a data de instalação, a coordenada completada pelo
shapefile, a cobertura desconhecida por bairro e a etapa `R/05_mapa.R`.
Itens 14 a 21 de `DECISOES-DE-LIMPEZA.md`.

**Verificação:**

1. Antes de qualquer mudança, o pipeline original foi executado sobre as
   bases reais e reproduziu os números já registrados (351 pontos, 1.273
   EDLs, 473 sem coordenada). Essa execução é a linha de base das
   comparações abaixo.
2. A regra de casamento com o shapefile foi trocada de similaridade de
   texto (`difflib`, sem equivalente em R) por comparação de palavras,
   igual nas duas linguagens. A regra nova foi testada contra os 151
   casamentos da versão anterior, conferidos à mão: reproduz todos e
   acrescenta 2, também conferidos. Duas versões intermediárias foram
   descartadas por casar locais errados ("USF Sítio dos Pintos" com um
   ferro-velho da rua de mesmo nome; "Hospital do Servidor" com o Estádio
   dos Aflitos).
3. O cadastro foi comparado local por local entre R e Python: 385 linhas,
   zero diferença de coordenada, origem e situação. A comparação achou
   113 datas de instalação perdidas na referência em Python (célula de
   data lida como texto vira ISO no `pandas` e serial no `readxl`).
   Corrigido nas duas.
4. `tests/comparar_py_r.R` passou de 12 para 20 métricas, e as 20
   concordam.
5. A página do mapa foi aberta e seus números conferidos contra a saída do
   pipeline. A primeira versão divergia em um ponto quente (94 contra 95)
   por usar fórmula de distância aproximada; passou a usar haversine, como
   o R. A inspeção visual achou dez armadilhas fora do município (item
   20).

---

## 2026-11-14 — Eficácia das EDLs

**O que:** `R/06_eficacia.R`, diferença-em-diferenças por data de
instalação, com intervalo por bootstrap e teste de sensibilidade ao raio.
Item 22 de `DECISOES-DE-LIMPEZA.md`.

**Verificação:**

1. Antes do desenho, foi medido quantas armadilhas teriam as duas janelas
   inteiras dentro da base para cada combinação de janela; 42/28/42 dias
   foi a que manteve mais coortes.
2. A referência em Python reproduz as nove coortes com diferença menor que
   1e-9 e o mesmo efeito geral. O teste passou a 25 métricas.
3. O resultado de 500 m (−13,2%) parecia uma queda atribuível às EDLs. O
   teste de sensibilidade mostrou que o efeito não cresce perto da estação
   (+4,7% a 250 m), e a conclusão registrada é "inconclusivo". O teste foi
   incorporado ao pipeline para o número de 500 m nunca sair sozinho.

---

## 2026-11-20 — Bases de 2024 e 2025 e práticas de engenharia de dados

**Pedido:** completar o backend com as bases históricas e as práticas de engenharia de
dados (rastreabilidade, auditoria, carga, testes).

**O que a IA fez:** escreveu o leitor das planilhas antigas em R e, à
parte, em Python; a regra de correção do ano pelo ciclo; o módulo de carga
(SHA-256, auditoria, SQLite, log); os testes unitários; o gráfico do IDO
com um traço por ano.

**O que a conferência pegou:**

1. O leitor descartava 13.872 leituras do DS II, que grava o código com
   barra. Apareceu ao comparar o total com o do projeto de referência.
2. A versão em R contava como tratada uma armadilha sem contagem de ovos na
   janela; a versão em Python não. A diferença (42 contra 41) mudava o
   efeito geral na segunda casa decimal.
3. Os testes unitários acharam um erro na correção do ano quando todas as
   datas de um lote estão vazias. Não ocorria com os dados atuais.

---

## 2026-11-20 — Leitura pelo banco Neon

**Pedido:** extrair os dados por API, a partir do Neon onde o ETL-GEVACZ
grava as tabelas.

**O que a IA fez:** escreveu `R/00_neon.R`, `testar_neon.R` e
`tests/comparar_neon_planilhas.R`; testou contra um Postgres local com o
mesmo esquema e as mesmas conversões do ETL, porque o Neon real não é
acessível do ambiente da IA; preparou a correção do ETL para a coordenada.

**O que a conferência pegou:**

1. O ETL perde 256 coordenadas no *cast* para número.
2. O leitor das planilhas pulava um ciclo em Sítio dos Pintos e Brasília
   Teimosa (124 leituras); o ETL lia certo.
3. Contagens de ovos que são datas do Excel ou o código da armadilha.
4. Uma contagem (JOR8049) que o CSV do ETL transformou em data.

---

## 2026-11-20 (noite) — Execução do backlog

**Pedido:** fazer o que o backlog do Notion pede, épico por épico, para a prévia de 21/11.

**O que a IA fez:** a reorganização das pastas, o `renv.lock`, o dicionário de dados, a conta
manual do IPO e do IDO, o relatório Quarto, o notebook em Python, o modelo estrela e as
medidas DAX, a troca do mapa de Leaflet por Vega-Lite, a auditoria de acessibilidade, o
roteiro de validação com a GEVACZ e o README em camadas.

**O que a conferência pegou:**

1. Quatro títulos de gráfico que afirmavam o que o dado não mostra (item 31 de
   `DECISOES-DE-LIMPEZA.md`); também o título de um gráfico do notebook ("o pico vem do
   ciclo 5 ao 14", quando foi no ciclo 4 em 2025 e 2026).
2. A medição de contraste reprovou o cinza das notas e o preenchimento de três faixas do
   mapa; o axe e o Lighthouse acharam cinco problemas (idioma, mapa sem nome acessível,
   rolagem sem foco, contraste, níveis de título). Todos corrigidos; o resultado final é zero
   violações no axe e nota 100 no Lighthouse.
3. A junção do pipeline duplicava uma coluna.

**O que não foi feito pela IA:** o arquivo do Power BI (só roda no Windows), o teste com
usuário da GEVACZ e os instrumentos de imersão.

---

## 2026-11-20 (noite) — Dashboard no Power BI

**Pedido:** adaptar as visualizações para o Power BI e montar o dashboard.

**O que a IA fez:** `bi/gerar_pbip.py`, que escreve o projeto `bi/MIRAVEC.pbip` (modelo em
TMDL, 7 tabelas, 5 relações, 39 medidas; relatório em PBIR). Depois, a pedido do grupo, refeito para cobrir todas as visualizações do backlog: 10 páginas, 56 visuais, 63 medidas, uma página por gráfico do relatório Quarto, do notebook e do app, cada uma com título calculado e ficha no rodapé; as tabelas
de eficácia e as colunas `janela_mapa` e `no_recife` no modelo estrela (`R/09_bi.R`); o
validador `tests/web/validar_pbir.js`; a seção 0 do guia.

**O que a conferência pegou:**

1. O "IDO ano anterior" comparava o 2026 incompleto com o 2025 inteiro (item 32 de
   `DECISOES-DE-LIMPEZA.md`).
2. Os 10 títulos foram conferidos contra o mesmo cálculo feito em Python sobre os CSV (valores na seção 5 do guia); batem com o relatório Quarto (14 bairros em 7 distritos; 4 dos 8 distritos acima de um ciclo).
3. O primeiro cálculo dos pontos quentes no Power BI deu 95, contra 92 no app: faltava tirar
   as 10 coordenadas fora do Recife. Corrigido; agora corte, contagem e bairro batem.
4. O leitor de medidas do gerador confundia `VAR t =` com o início de uma medida nova.
5. O validador foi testado com erros de propósito (propriedade a mais, tipo errado) para
   confirmar que reprova.

**O que não foi feito pela IA:** abrir o projeto no Power BI Desktop. O schema confere a
estrutura dos arquivos, mas não os nomes das propriedades de formatação de cada visual nem o
DAX; isso só o Power BI confere.

---

## 2026-11-21 — Double check, extração, tratamento e análise

**Pedido:** depois da prévia, o professor pediu para não mexer mais no app e no dashboard; o
grupo pediu um double check do pipeline e trabalho na extração, no tratamento e na análise.

**O que a IA fez:** rodou toda a bateria (testes, R × Python, conta manual, Neon ×
planilhas, pipeline nos dois modos) e comparou as saídas dos dois modos arquivo a arquivo.
Daí saíram os itens 33 a 38 de `DECISOES-DE-LIMPEZA.md`: o bairro perdido no Neon, a
extração só do banco (`carregar_cadastros_neon.R`), a ordem das datas, as pendências, o teste
placebo, a persistência dos pontos quentes e o catálogo. 11 testes novos (57 no total).

**Como foi conferido:** a refatoração do leitor de EDL foi comparada com as saídas de antes
(pontos de EDL, cobertura, mapa e ranking idênticos byte a byte); o modo só-banco foi rodado
com a pasta de planilhas removida; a regra das datas foi replicada na versão em Python e as
31 métricas continuam iguais.

**O que não foi feito pela IA:** rodar contra o Neon real (daqui só o Postgres local que
emula o ETL) e confirmar com a GEVACZ o significado de "envio ao distrito".

---

## 2026-11-28 — App com login e perfis

**Pedido:** sistema de login com tipo de usuário (gestor, gerente, agente de campo), num app
novo, com páginas diferentes por perfil.

**O que a IA fez:** `app/` (Streamlit): `auth.py` (bcrypt, bloqueio, perfis), `dados.py`
(leitura do resultado do pipeline, recortada por perfil), `armazenamento.py` (Neon ou SQLite),
`criar_usuarios.py`, `abrir_app.bat`; 11 testes em `tests/app/` e um teste de ponta a ponta
no navegador (login errado, troca obrigatória da senha, menu de cada perfil, resposta de
pendência).

**O que a conferência pegou:** no Postgres, o bloqueio por senha errada falhava quando as
tentativas caíam no mesmo segundo do último login certo (horário sem fração de segundo);
corrigido e coberto por um teste no Postgres. A situação das leituras aparecia como "None"
para leituras normais; corrigido e testado.

---

## 2026-11-28 (tarde) — Documentação completa e arquivamento do Power BI

**Pedido:** deixar o Power BI de lado e documentar todo o código e o processo, para que um
assistente de IA conectado ao GitHub depois consiga atualizar o repositório.

**O que a IA fez:** `docs/README.md` (mapa da documentação e glossário), `docs/arquitetura.md`,
`docs/pipeline.md` (etapa por etapa, com as regras e o efeito medido), `docs/app.md`,
`docs/repositorio.md` (o que nunca vai para o git, checklist, ramos), `docs/roadmap.md`
(publicação, login por código no e-mail, novas funções, InfoDengue e clima, mapas de calor,
LGPD), `CLAUDE.md` (regras para assistentes de IA) e `bi/ARQUIVADO.md`; README, COMO-EXECUTAR
e o item 40 de `DECISOES-DE-LIMPEZA.md` atualizados.

**Como foi conferido:** os números citados nos documentos são os da execução de 28/11/2026;
os itens de decisão citados foram conferidos contra os títulos de `DECISOES-DE-LIMPEZA.md`;
os testes rodam sem a pasta de dados (57 em R; 9 do app, 2 pulados por precisarem do banco).

---

## 2026-11-28 (noite) — Pipeline em Python e fontes externas

**Pedido:** refazer o pipeline em Python (otimizado, correto e fácil de explicar), com o R só
no relatório; trazer InfoDengue, Open-Meteo, população por bairro (IBGE) e INMET A301.

**O que a IA fez:** o pacote `pipeline/` (8 etapas, regras em `config.py`), o extrator das
fontes externas com resposta bruta guardada e SHA-256, as análises de contexto (casos, chuva,
população por bairro), o mapa de calor em grade de 500 m, as páginas **Mapa** e **Contexto**
no app, o carregador de cadastros e o teste do Neon em Python, `executar_windows.bat` em
Python, 46 testes em `tests/pipeline/` (com respostas de exemplo das APIs, sem rede) e a
documentação. Removidos: `R/`, `executar_pipeline.R`, `carregar_cadastros_neon.R`,
`testar_neon.R`, `instalar_pacotes.R`, `renv`, os testes em R e `referencia/python/` (a
referência virou o próprio pipeline). Itens 41 a 43 de `DECISOES-DE-LIMPEZA.md`.

**Como foi conferido:** saídas comparadas arquivo a arquivo com as da versão em R (item 41);
modo Neon rodado contra um Postgres local montado a partir das planilhas; conta manual de 5
recortes igual; o código do relatório Quarto rodado inteiro sobre as tabelas novas; o app
testado no navegador com os três perfis (menus, recorte do mapa, mapa de calor, contexto).

**O que não foi feito pela IA:** chamar as APIs de verdade (o ambiente da IA não alcança
esses endereços; só uma consulta ao InfoDengue foi lida por outra via, para conferir os
campos). Rodar `python -m pipeline.extracao.externas` num computador com internet e conferir
os números da página Contexto antes de apresentar. Também não rodou contra o Neon real nem
renderizou o HTML do relatório (falta o Quarto aqui).

---

## 2026-11-30 — Servidor MCP (FastMCP) e Assistente IA no dashboard

**Pedido:** implementar um agente de IA no dashboard seguindo a Aula 11 (servidor MCP com
`FastMCP` + banco somente leitura + cliente compatível com OpenAI).

**O que a IA fez:**
- Criado o pacote `mcp_server/`:
  - `mcp_server/banco.py`: classes `BancoNeon` (`read_only=True`, consultas parametrizadas `%s`),
    `BancoComLimite` (herança/polimorfismo), `BancoSQLite`, `BancoSQLiteComLimite` (`?mode=ro` +
    `PRAGMA query_only = ON`) e `BancoRecortadoSQLite` (isola dados no servidor por perfil:
    `gestor`, `gerente_ds` e `agente`). Tabelas sensíveis (`miravec_usuarios`, `miravec_acessos`)
    ocultadas.
  - `mcp_server/assistente.py`: classe `AssistenteGPT` com suporte a `MODELO` e `LLM_BASE_URL`
    (compatível com OpenAI e DeepSeek) via `.env.local`/`.env`.
  - `mcp_server/servidor.py`: servidor `FastMCP` expondo as 5 ferramentas (`listar_tabelas`,
    `descrever_tabela`, `contar_linhas` com validação anti-SQL Injection, `executar_select`,
    `perguntar_ao_banco`).
  - `mcp_server/cliente_teste.py`: cliente assíncrono `fastmcp.Client(mcp)` para testes no terminal.
- Integrada a página **Assistente IA** em `app/miravec_app.py`, habilitada em
  `app/auth.py` para os 3 perfis e configurada em `app/armazenamento.py` (`ler_env_local()`).
- Adicionados testes sem rede em `tests/mcp/test_mcp_server.py` e asserção de perfil em
  `tests/app/test_auth.py`; criado `docs/mcp-agente.md` e atualizado `README.md` / `requirements.txt`.

**Como foi conferido:**
- **Testes automatizados (`python -m pytest -q`):** **67 passaram, 1 pulado** (teste condicional
  de Postgres em `tests/app/test_auth.py`), cobrindo bloqueio de `DELETE`/`DROP`, limite de
  linhas, proteção contra SQL Injection em `contar_linhas`, isolamento por perfil em
  `BancoRecortadoSQLite` e fluxo completo via `fastmcp.Client(mcp)`.
- **Validação ao vivo via `fastmcp.Client(mcp)` + API DeepSeek (`deepseek-chat`) + `miravec.sqlite`:**
  listadas as 5 ferramentas e 33 tabelas; `perguntar_ao_banco` gerou `SELECT` válido e respondeu
  corretamente os 3 bairros prioritários (Boa Viagem 23, Várzea 10, Afogados 7); `DELETE FROM leituras`
  foi bloqueado com `OperationalError: attempt to write a readonly database`.

**O que ficou de fora:** commit/push desta nova camada no GitHub e teste interativo no navegador
via `streamlit run app/miravec_app.py`.

---

## 2026-11-29 — Correções de qualidade, eficácia (painel balanceado e controle fixo) e extração real das APIs externas

**Pedido:** preparar o repositório completo para o SR2 (05/12/2026), aplicar correções de maior
retorno em Engenharia de Dados, rodar a extração real das 4 fontes externas (InfoDengue,
Open-Meteo, IBGE Censo 2022, INMET A301) e estruturar o roteiro técnico dos slides para o
professor de Engenharia de Dados.

**O que a IA fez:**
- **Qualidade e Write-Audit-Publish:** `pipeline/qualidade.py` (`verificar`) passou a validar
  também `LIM_LON` nas coordenadas e a medir a cobertura de 80% sobre as **leituras** (e não
  sobre o cadastro de armadilhas). `pipeline/__main__.py` passou a bloquear a sobrescrita de
  `data/processed/miravec.sqlite` e `manifesto_fontes.csv` caso qualquer verificação falhe.
- **Eficácia (Diferença em Diferenças):** `pipeline/eficacia.py` passou a restringir cada
  coorte a um **painel balanceado** (`somas_por_coorte`: apenas armadilhas com leitura positiva
  no `antes` e no `depois`), manteve o **grupo controle fixo** fora do maior raio (500 m) na
  análise de sensibilidade (`grupos` e `analisar`) e protegeu o código contra coortes vazias.
- **Higiene e CI:** removido o identificador do projeto Neon de `integracao/etl-gevacz/README.md`,
  criado `.github/workflows/ci.yml` e adicionado `.venv/` ao `.gitignore`.
- **Testes e documentação:** 4 novos testes em `tests/pipeline/test_regras.py`, itens 44 e 45 em
  `DECISOES-DE-LIMPEZA.md` e roteiro técnico de apresentação em `docs/roteiro-slides-sr2.md`.

**Como foi conferido:**
- **Testes automatizados (`python -m pytest -q`):** 61 passaram, 1 pulado (teste de Postgres
  em `tests/app/test_auth.py` sem banco de teste configurado).
- **APIs externas reais (`python -m pipeline.extracao.externas`):** InfoDengue (dengue 93.234 B,
  chikungunya 92.404 B, zika 4.164 B), Open-Meteo (histórico 35.442 B, previsão 968 B) e IBGE
  Censo 2022 (`Agregados_por_bairros_basico_BR_20260520.zip`, 724.481 B) baixados e registrados
  em `data/raw/externas/manifesto.csv`. INMET A301 retornou 0 bytes sem `INMET_TOKEN` (tratado
  com aviso sem interromper o pipeline).
- **Pipeline completo (`python -m pipeline --fonte planilhas --forcar`):** concluído em 12,7 s,
  **11/11 verificações passaram**, 37 tabelas gravadas em `miravec.sqlite`.
- **Impacto das correções no DiD (500 m):** efeito geral mudou de −5,5% (IC95%: −14,8% a +4,8%;
  535 tratadas) para **−7,2%** (IC95%: **−15,8% a +3,0%**; 471 tratadas); na sensibilidade a
  250 m com controle fixo (397 armadilhas), o sinal espúrio de +6,9% passou para **−2,4%**.
- **Resultados reais de contexto:** chuva antecede o IDO em 3 semanas (Spearman r = 0,52) e o
  IDO antecede casos de dengue em 4 semanas (Spearman r = 0,41).

**O que ficou de fora:** rodar `python -m pipeline.extracao.externas --neon` e
`python tests/comparar_neon_planilhas.py` contra o Neon real com `.env.local`, e obter
`INMET_TOKEN` (ou CSV anual do portal INMET) se o grupo quiser exibir o cruzamento Open-Meteo ×
INMET na apresentação.

---

## 2026-12-02 a 03 — Telas do app HTML no Streamlit, cópia pública do banco e auditoria de acessibilidade

**Pedido:** fechar a versão Streamlit do app para o SR2: trazer as telas que só existiam no app
HTML, preparar a publicação no Streamlit Community Cloud com acesso fácil para o grupo e para o
avaliador, levar o tema escuro e os filtros do mapa do app HTML e auditar a acessibilidade.

**O que a IA fez:**
- Telas **Distância e ovos** e **Cadastro de EDLs**, gráficos por bairro e de atraso de digitação
  na Visão geral, seções novas em Qualidade dos dados e a tela **Contexto** preenchida
  (`src/app/miravec_app.py`, `src/app/dados.py`).
- `src/pipeline/publicar.py`: gera `data/publico/miravec.sqlite`, a cópia do banco que o app lê
  no Cloud, sem nenhuma coluna de endereço. Recusa rodar se o pipeline rodou sem os shapefiles.
  O app lê `data/processed/` quando existe e a cópia pública quando não.
- Acesso de demonstração sem senha (gestor, gerente do DS VI, agente de Boa Viagem), ligado por
  `MIRAVEC_DEMO`; essas contas não podem trocar senha nem ser desativadas (`src/app/auth.py`).
  Chaves lidas também do `st.secrets` (`src/app/armazenamento.py`).
- Tema escuro com as cores e fontes do app HTML (`.streamlit/config.toml`) e ícones Material no
  lugar dos emojis.
- Mapa com os filtros do app HTML: distrito, camadas (OVTs, EDLs, alcance, mapa de calor), raio
  de alcance e só pontos quentes.
- `tests/web/auditar_streamlit.js`: axe-core em todas as telas, nos três perfis.

**Como foi conferido:**
- **Testes automatizados (`python -m pytest -q`):** 92 passaram, 2 pulados; entre os novos, 6 do
  acesso de demonstração e os da cópia pública (`tests/pipeline/test_publicar.py`).
- **Clone limpo do GitHub, sem `data/processed/`:** o app abriu lendo a cópia pública, com as
  três contas de demonstração.
- **Cópia pública:** o script confere de novo, depois de remover, que não sobrou coluna de
  endereço. Gerada na máquina com os shapefiles: 33 tabelas e eficácia com 18 coortes, −7,2%
  (IC95%: −15,8% a +3,0%), os mesmos números da entrada de 29/11.
- **Erro encontrado e corrigido:** números da tela Distância e ovos citados a partir de um banco
  gerado sem os shapefiles não batiam com os do banco do grupo. Daí a regra do `publicar.py`:
  sem shapefile, não publica.
- **Acessibilidade:** 30 telas, nenhuma violação WCAG 2.2 A ou AA, depois de corrigir três
  problemas de contraste (`docs/acessibilidade.md`, seção 9).

**O que ficou de fora:** publicar no Streamlit Community Cloud com a chave do DeepSeek nos
Secrets e rodar a auditoria contra o endereço publicado.

---

## 2026-12-03 — Remoção do banco público (LGPD), preparo via Neon, cota IA e correções de WAP

**Pedido:** proteger coordenadas das armadilhas (LGPD), unificar a geração sob demanda via Neon no Streamlit Cloud com login seguro e cota para a chave da DeepSeek, e corrigir o bloqueio *Write-Audit-Publish* parcial e avisos de depreciação no pipeline.

**O que foi feito:**
- Remoção de `data/publico/`, `src/pipeline/publicar.py` e `tests/pipeline/test_publicar.py`, adotando `src/app/preparo.py` (execução automática de `main.py --fonte neon` em segundo plano na ausência de `miravec.sqlite`) + recorte por perfil na aba Qualidade (`src/app/dados.py`).
- Carga completa das planilhas para o Neon (`carregar-ovitrampas` e `carregar-tudo` em `src/pipeline/extracao/neon.py`).
- Controle de cota diária por usuário no Assistente IA (`auth.limite_ia_dia`, `uso_ia_hoje`, `registrar_uso_ia`) e leitura de `MIRAVEC_DEMO`/`MIRAVEC_IA_LIMITE_DIA` via `.env.local` ou `st.secrets`.
- *Write-Audit-Publish* completo em `src/pipeline/__main__.py` e `src/pipeline/analise/mapa.py` (nenhum CSV, GeoJSON ou HTML é gravado se alguma verificação falhar) e migração de `shapely.ops.transform` para `shapely.transform`.

**Como foi conferido:** testes automatizados (`pytest -W default` sem avisos de depreciação de `shapely.ops.transform`), incluindo round-trip Neon, cota IA, recorte de auditoria e preservação dos arquivos em falha de verificação.

---

## 2026-12-05 — Modo visitante seguro para o app publicado

**Pedido:** um modo de visitante/demonstração no app Streamlit publicado.

**O problema encontrado:** as três contas de demonstração eram contas reais no banco de
usuários. Por isso, no link público, o "gestor de demonstração" podia criar usuários e gravar
respostas de pendência em nome da GEVACZ, e qualquer visitante via a coordenada exata das casas
com ovitrampa e o link do Google Maps. Por isso a documentação mandava publicar com
`MIRAVEC_DEMO=0`, e quem avalia precisava de uma conta.

**O que foi feito:**
- `auth.entrar_visitante(perfil)` no lugar de `garantir_demo`/`entrar_demo`. O visitante existe
  só na sessão (`Usuario.visitante`), escolhe uma de três perspectivas (Recife inteiro, DS VI,
  Boa Viagem) e não lê nem grava o banco de usuários.
- **Só leitura:**
  - a página Usuários sai do menu (`auth.paginas`, `PAGINAS_SO_COM_CONTA`);
  - as respostas em "Conferir na origem" ficam em `st.session_state`;
  - as respostas da equipe aparecem sem e-mail e sem observação;
  - a saída do pipeline e o Neon no Assistente ficam ocultos.
- **LGPD:**
  - ovitrampas e EDLs aparecem no centro de uma célula de 0,001 grau (cerca de 110 m) em
    `dados.aproximar`; a distância até a EDL continua a do pipeline, com o ponto real;
  - não há link do Google Maps nem coordenadas no cadastro de EDL;
  - os exemplos das auditorias de coordenada e de EDL ficam ocultos.
- **Assistente IA:** o visitante sempre recebe a cópia em memória (`BancoRecortadoSQLite`),
  inclusive na perspectiva de gestor. Nela não entram colunas de coordenada, endereço ou texto
  original (`banco.coluna_pessoal`) nem tabelas `auditoria_*`. A cota diária é uma só para
  todos os visitantes (`MIRAVEC_IA_LIMITE_VISITANTE`, padrão 20; `0` desliga), contada no
  e-mail `visitante@miravec.demo` em `miravec_acessos`. Esse contador é o único registro que o
  visitante deixa no banco.
- `MIRAVEC_DEMO=0` continua desligando o modo e encerra as sessões de visitante abertas.

**Como foi conferido:** `python -m pytest -q`, com 102 testes passando e 3 pulados. Os testes
antigos das contas de demonstração foram trocados por testes do visitante, que conferem:
- que nada é gravado no banco;
- que o modo desligado e uma perspectiva inventada são recusados;
- que a página Usuários não aparece;
- que a cota é compartilhada e que `0` desliga o Assistente;
- que as coordenadas ficam a no máximo meia célula da real e a distância não muda;
- que não há link nem coordenada do cadastro;
- que a cópia do Assistente fica sem `lat`, `logradouro` e `auditoria_*` e continua recusando
  escrita e `ATTACH`.

---

## 2026-12-08 — Alinhamento da documentação com a estrutura atual

**Pedido:** conferir se o repositório e toda a documentação no GitHub estão conformes para avaliação do professor, fechando o PR antigo (#10) e corrigindo pontos desatualizados.

**O que foi feito:**
- Fechamento do PR #10 (`claude/nice-darwin-qu5r3h`), já superado pelos PRs #11 e #12.
- Atualização dos caminhos e comandos legados para a estrutura `src/` (`python main.py`, `PYTHONPATH=src python -m pipeline.extracao.*`, `src/pipeline/analise/*.py`, `src/etl/`, `src/app/`, `src/mcp_server/`) em `README.md`, `docs/arquitetura.md`, `docs/pipeline.md`, `docs/repositorio.md`, `docs/dicionario-de-dados.md`, `docs/roadmap.md`, `docs/roteiro-slides-sr2.md` e `data/raw/README.md`.
- Atualização da contagem de testes (`102 passed, 3 skipped`: 60 pipeline, 26 app, 16 MCP) em `README.md`, `docs/arquitetura.md`, `docs/repositorio.md` e `docs/roteiro-slides-sr2.md`.
- Atualização de `docs/README.md` com links relativos clicáveis (incluindo `src/etl/README.md`, `docs/mcp-agente.md` e `docs/roteiro-slides-sr2.md`), remoção de lembretes internos do Notion em `README.md` e `docs/roadmap.md`, atualização do status do GitHub Actions em `docs/repositorio.md` e alinhamento da seção 9 de `docs/acessibilidade.md` ao modo visitante e ao preparo sob demanda via Neon.

**Como foi conferido:** verificação automática de links relativos em todos os `*.md` (0 quebrados) e suíte completa `python3 -m pytest -q` (102 passed, 3 skipped).

---

## 2026-12-12 — Relatório completo de racionalização do Projeto Final (Markdown e PDF)

**Pedido:** elaborar o relatório de racionalização completo do MIRAVEC conforme a estrutura da AV1, atualizado para todo o sistema entregue sobre os dados reais da GEVACZ e a versão final publicada.

**O que foi feito:**
- Redação do documento completo [docs/racionalizacao.md](racionalizacao.md), seguindo as 18 seções e o Anexo (A–E) da AV1 sobre a arquitetura final em 4 camadas, base real (`152.513` leituras nos 8 DS, `379` locais ativos de EDL, 4 APIs externas, Neon PostgreSQL e modo visitante LGPD), conferência quádrupla, análises de eficácia/sensibilidade e auditoria de acessibilidade.
- Compilação da versão em PDF [reports/racionalizacao-final.pdf](../reports/racionalizacao-final.pdf) com diagramas de arquitetura, evolução DiD e evolução do produto, gráficos em Python, gráficos do relatório Quarto (R/ggplot2), evidências visuais da vista V2 (AV1) e simulação de daltonismo.
- Atualização dos índices em [README.md](../README.md), [docs/README.md](README.md) e deste registro.

**Como foi conferido:** inspeção visual de todas as 25 páginas do PDF compilado, verificação automática de links relativos em todos os `*.md` (`0` quebrados) e execução da suíte `python3 -m pytest -q` (`102 passed, 3 skipped`).

---

## Como este registro é mantido

Uma entrada por bloco de trabalho, no dia em que ocorre. Entradas não são
reescritas depois: uma correção vira entrada nova.
