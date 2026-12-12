# Projeto Final MIRAVEC · Relatório de racionalização completo do Grupo 1

**12/12/2026 · Grupo 1 · MIRAVEC · CESAR School 2026.2**

---

## Identificação e recorte

**Grupo, projeto e disciplina:** Grupo 1 — **MIRAVEC** (Monitoramento Integrado de Ovitrampas e Estações Disseminadoras no Recife). Disciplinas de **Projetos 2**, **Banco de Dados e IA** e **Análise e Visualização de Dados**, CESAR School, 2026.2 (Prof. Victor Hugo Wanderley Freire). **Parceiro:** GEVACZ — Gerência de Vigilância Ambiental e Controle de Zoonoses da Prefeitura do Recife.

**Integrantes e responsabilidades.** Todos os seis integrantes participaram da entrega final e revisaram o repositório e a documentação antes da consolidação (seção 16).

| Integrante | Papel no projeto | Responsabilidade na entrega final |
|---|---|---|
| **Pedro Soares** | Dados e pipeline | Ingestão das bases reais (2024–2026 e Neon), dicionário de dados, 45 decisões de limpeza, 11 verificações de qualidade com trava *Write-Audit-Publish* e auditoria valor a valor |
| **João Gonçalves** | Análise geoespacial | Junção espacial ovitrampa × EDL, complemento via shapefiles UTM (155 locais), grade de calor (500 m), análise DiD com painel balanceado, sensibilidade e conferência manual |
| **Thor Hector** | Frontend e visualização | Identidade visual acessível (claro/escuro), app estático HTML/Vega-Lite, relatório Quarto em R/ggplot2, gráficos exploratórios em Python e painéis no Streamlit |
| **Pedro Lucas** | UX/UI e pesquisa | Racionalização das vistas, teste de leitura, auditorias de daltonismo e WCAG 2.2 (10 telas HTML e 30 telas Streamlit com 0 violações) e roteiro de validação com a GEVACZ |
| **Eduardo Henrique** | Backend e integração | Camada 1 ETL (Prefect + MongoDB + PySpark + Neon), extrator de APIs externas (InfoDengue, Open-Meteo, IBGE, INMET), Docker e roteiros de reprodução |
| **Alberto Ricardo** | Backend e integração | App Streamlit com autenticação (`bcrypt`), recorte no servidor, preparo sob demanda via Neon, modo visitante seguro (LGPD), servidor FastMCP + Assistente IA (DeepSeek) e organização da entrega |

**Data, versão e localização:** 12/12/2026, versão 2.0 (**Projeto Final completo** — evolução integral da versão 1.0 da AV1 de 20/10/2026). Este guia está versionado no repositório [`albertojr-ctrl/Projeto-grupo-1`](https://github.com/albertojr-ctrl/Projeto-grupo-1) em [`docs/racionalizacao.md`](racionalizacao.md) e compilado em [`reports/racionalizacao-final.pdf`](../reports/racionalizacao-final.pdf).

---

## 1. Estado atual comprovado

Na **AV1 (20/10/2026)**, o MIRAVEC comprovava um recorte mínimo sobre uma **base sintética** de 5 bairros do Distrito Sanitário I (ciclos 7 a 18 de 2026, 1.569 registros, painel estático em PDF). Na **entrega final**, o sistema completo opera sobre os **dados reais da GEVACZ** nos **8 Distritos Sanitários do Recife**: **152.513 leituras** de **3.149 ovitrampas** (02/01/2024 a 15/07/2026), cadastro unificado de **379 locais ativos com 1.430 estações disseminadoras de larvicida (EDLs)** (mais 6 locais retirados), **4 fontes externas reais** (InfoDengue, Open-Meteo, IBGE Censo 2022 e INMET A301), arquitetura completa em **4 camadas** com banco **Neon PostgreSQL**, **MongoDB Atlas**, **PySpark + Prefect**, **SQLite Gold**, dashboard **Streamlit** com login e **modo visitante seguro (LGPD)**, **servidor MCP (FastMCP)** com **Assistente IA (DeepSeek)** e **102 testes automatizados passando** no CI.

> **Proteção LGPD no repositório público:** as planilhas originais da GEVACZ (`data/raw/`) e o banco gerado (`data/processed/miravec.sqlite`) contêm endereços e coordenadas exatas de residências e, por isso, **não sobem para o GitHub**. Em produção no Streamlit Community Cloud, o banco analítico é reconstruído sob demanda a partir do Neon protegido por credenciais (`src/app/preparo.py`), e quem acessa sem conta entra pelo **modo visitante**, que recebe coordenadas arredondadas ao centro de células de ~110 m, sem endereços nem saída de logs/SQL direto.

### O que existe e onde verificar

| Artefato | O que comprova | Onde verificar |
|---|---|---|
| **Camada 1 — ETL Bronze → Silver** | Ingestão com Prefect (`@flow`, `@task`, `Cron`), MongoDB Atlas (Bronze), PySpark com preservação de `latitude_texto`/`longitude_texto` (Silver) e carga no Neon | [`src/etl/`](../src/etl/README.md) |
| **Camada 2 — Pipeline Gold (8 etapas)** | Extração unificada (Neon ou planilhas), 45 regras documentadas, cobertura, grade de calor 500 m, eficácia DiD, APIs externas e trava *Write-Audit-Publish* (11 regras) | [`src/pipeline/`](../src/pipeline/__main__.py), [`main.py`](../main.py), [`docs/pipeline.md`](pipeline.md) |
| **Camada 3 — App Web Streamlit + Modo Visitante** | 3 perfis reais (`bcrypt`, recorte no servidor `dados.recortar()`), preparo sob demanda via Neon, conferência de pendências e modo visitante (~110 m, só leitura) | [`src/app/`](../src/app/miravec_app.py), [`streamlit_app.py`](../streamlit_app.py), [`docs/app.md`](app.md) |
| **Camada 4 — Servidor MCP + Assistente IA** | Servidor FastMCP (`5` ferramentas `@mcp.tool`) e `AssistenteDeepSeek` em modo somente leitura (`NEON_LEITURA` ou `BancoRecortadoSQLite` em memória), com cota diária | [`src/mcp_server/`](../src/mcp_server/servidor.py), [`docs/mcp-agente.md`](mcp-agente.md) |
| **Relatório analítico Quarto (R) e Notebook** | Análise exploratória completa (7 gráficos em R/ggplot2, checagem de títulos e conferência quádrupla) e série em Python | [`reports/relatorio-eda.qmd`](../reports/relatorio-eda.qmd), [`reports/relatorio-eda.html`](../reports/relatorio-eda.html), [`notebooks/serie_ovitrampas.ipynb`](../notebooks/serie_ovitrampas.ipynb) |
| **Página web estática e templates** | Página autocontida (`miravec_app.html`) e mapa Vega-Lite validado por schema para apresentação sem servidor | [`web/app_template.html`](../web/app_template.html), [`web/mapa_template.html`](../web/mapa_template.html) |
| **Decisões de limpeza e dicionário** | 45 decisões numéricas e de método com efeito medido; dicionário completo de bases reais, Neon e APIs externas | [`docs/DECISOES-DE-LIMPEZA.md`](DECISOES-DE-LIMPEZA.md), [`docs/dicionario-de-dados.md`](dicionario-de-dados.md) |
| **Acessibilidade e rigor visual** | Medição de daltonismo (CIELAB ΔE), contraste WCAG 2.2 claro/escuro, axe-core + Lighthouse (HTML: 10 telas; Streamlit: 30 telas, 0 violações) | [`docs/acessibilidade.md`](acessibilidade.md), [`docs/acessibilidade/streamlit/resumo.md`](acessibilidade/streamlit/resumo.md) |
| **Suíte de testes e CI/CD** | 102 testes passando sem dados nem rede (60 pipeline, 26 app, 16 MCP) + 3 condicionais + conferência manual e reconciliação Neon × planilhas | [`tests/`](../tests/), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| **Ambiente reprodutível (Docker e scripts)** | Imagem Python 3.12 + OpenJDK (PySpark) e atalhos Windows (`executar_windows.bat`, `abrir_app.bat`) | [`Dockerfile`](../Dockerfile), [`docker-compose.yml`](../docker-compose.yml), [`docs/COMO-EXECUTAR.md`](COMO-EXECUTAR.md) |
| **Registro de uso de IA e roteiros** | Histórico datado completo (22 blocos) de prompts, entregas e conferências; roteiro de validação com a GEVACZ e slides SR2 | [`docs/REGISTRO-IA.md`](REGISTRO-IA.md), [`docs/validacao/roteiro-teste-gevacz.md`](validacao/roteiro-teste-gevacz.md), [`docs/roteiro-slides-sr2.md`](roteiro-slides-sr2.md) |

### Fluxo operacional e arquitetura em 4 camadas

Na AV1, o sistema se inseria apenas na consolidação de um ciclo digitado em Excel. Na entrega final, o MIRAVEC conecta a ponta operacional (planilhas e APIs) ao uso executivo e de campo sem substituir a coleta da GEVACZ:

```mermaid
flowchart LR
  subgraph Origem["1 · Origem e APIs Públicas"]
    P["Planilhas GEVACZ<br/>2024–2026 + EDLs + Shapefiles"]
    A["InfoDengue · Open-Meteo<br/>IBGE Censo 2022 · INMET A301"]
  end
  subgraph L1["Camada 1 · Ingestão (src/etl/)"]
    E["Prefect + MongoDB (Bronze)<br/>PySpark (Silver)"]
  end
  subgraph Neon["Neon PostgreSQL (Nuvem)"]
    N[("monitoramento · cadastro<br/>miravec_planilha_edl · shapefiles<br/>miravec_externas · usuarios/conferencias")]
  end
  subgraph L2["Camada 2 · Pipeline Gold (src/pipeline/)"]
    G["8 etapas em Python<br/>11 regras WAP + Auditoria<br/>SQLite Gold (37 tabelas) + CSV"]
  end
  subgraph L34["Camadas 3 e 4 · Produto e IA"]
    APP["App Streamlit (src/app/)<br/>3 Perfis + Modo Visitante LGPD"]
    MCP["Servidor FastMCP + DeepSeek<br/>(src/mcp_server/, só leitura)"]
    REL["Relatório Quarto (R) + HTML"]
  end
  P --> E --> N
  P -- "carregar-tudo" --> N
  A -- "externas --neon" --> N
  N --> G --> APP
  G --> MCP
  G --> REL
  N <--> APP
```

### Situação por etapa do fluxo na entrega final

| Etapa | O que faz | Situação | Onde verificar |
|---|---|---|---|
| **Origem e Bronze** | Coleta, leitura em laboratório e digitação em planilhas pela GEVACZ; APIs externas baixadas com SHA-256 | Integrada como entrada determinística (planilhas locais ou Bronze MongoDB) | [`src/etl/extract.py`](../src/etl/extract.py), [`src/pipeline/extracao/`](../src/pipeline/extracao/externas.py) |
| **Silver (Neon)** | Tipagem com PySpark preservando coordenadas em texto e carga unificada de EDLs e shapefiles | Executada e reconciliada linha a linha (152.512/152.513 idênticas) | [`src/etl/transform.py`](../src/etl/transform.py), [`tests/comparar_neon_planilhas.py`](../tests/comparar_neon_planilhas.py) |
| **Tratamento e WAP** | 45 regras de limpeza, auditoria valor a valor e 11 verificações bloqueantes (*Write-Audit-Publish*) | Executada sobre os 8 DS (152.513 leituras) | [`src/pipeline/tratamento.py`](../src/pipeline/tratamento.py), [`src/pipeline/qualidade.py`](../src/pipeline/qualidade.py) |
| **Análise e Gold** | Índices, cobertura 3 estados, grade 500 m, DiD + placebo e correlação defasada com casos/chuva | Executada; gera `miravec.sqlite` (37 tabelas), CSVs e GeoJSON | [`src/pipeline/analise/`](../src/pipeline/analise/eficacia.py), [`src/pipeline/carga.py`](../src/pipeline/carga.py) |
| **Operação e IA** | App Streamlit por perfil, retorno de 288 pendências, modo visitante LGPD e Assistente IA MCP | Executada e testada (26 testes app + 16 MCP + 30 telas WCAG) | [`src/app/miravec_app.py`](../src/app/miravec_app.py), [`src/mcp_server/servidor.py`](../src/mcp_server/servidor.py) |
| **Validação em campo** | Teste cronometrado de 5 segundos e tarefas com profissional da GEVACZ | Protocolo pronto; aplicação presencial pendente de agenda com o parceiro | [`docs/validacao/roteiro-teste-gevacz.md`](validacao/roteiro-teste-gevacz.md) |

### O que ainda é hipótese, proposta ou dependência

- **Eficácia causal das EDLs (ainda inconclusiva):** com janela até 15/07/2026 e **175 locais sem data de instalação**, o efeito estimado a 500 m é **−7,2% (IC95%: −15,8% a +3,0%)** e não cresce próximo à estação — faltam coletas posteriores a julho de 2026 e as datas de instalação faltantes.
- **Regras da GEVACZ ainda sem resposta formal (seção 3):** fator ×100 no IDO, tratamento oficial da ovitrampa seca (`OBSERVACOES = 1`), regra de atribuição de ciclo para palheta recuperada (`REC`, 5.709 leituras), significado exato de `QT`, códigos de imóvel e "envio ao distrito", além da validação presencial do roteiro (`docs/validacao/`).
- **INMET A301 em nuvem:** o extrator e o leitor de CSV anual estão implementados e testados offline, mas a API exige `INMET_TOKEN` (sem o token, a fonte fica fora sem derrubar o pipeline).
- **Evoluções pós-entrega (`docs/roadmap.md`):** gravar o schema `miravec_saida` diretamente no Neon para eliminar o tempo de preparo ao acordar do Streamlit Cloud; login sem senha por código no e-mail; chuva por bairro via APAC/CEMADEN; e fluxo de digitação direta para reduzir o atraso de 15 dias.

### Evolução do escopo: SR1 → AV1 → SR2 → Entrega Final

| Marco | Base de dados | Escopo funcional | Produto entregável |
|---|---|---|---|
| **SR1 (03/10/2026)** | Planilhas parciais | Diagnóstico inicial do problema e wireframe com mapa de cobertura | Deck de 14 slides + Lean Inception revisada |
| **AV1 (20/10/2026)** | Sintética (1 DS, 5 bairros, 12 ciclos) | Consolidação de um ciclo (V1–V3) sem mapa, EDL ou dados reais | Scripts Python + PDF estático em 5 estados |
| **SR2 (05/12/2026)** | Real completa (8 DS, 2024–2026, 4 APIs) | Pipeline Python 8 etapas, ETL Prefect/PySpark/Neon, DiD corrigido, Quarto, app Streamlit + MCP | Sistema 4 camadas + auditoria WCAG 2.2 |
| **Entrega Final (12/12/2026)** | Real + Neon sob demanda | Modo visitante seguro (LGPD + cota IA compartilhada), docs e CI alinhados, guia completo | Repositório pronto + app Cloud + este relatório |

**Escopo final entregue:** todo o ciclo da GEVACZ após a digitação — da ingestão bruta à resposta de pendências em campo — cobrindo os 8 distritos, histórico 2024–2026, mapa interativo e grade de calor, prioridade para novas EDLs, avaliação DiD com placebo, contexto epidemiológico/climático/demográfico, Assistente IA somente leitura e modo visitante público.

---

## 2. Decisão e perguntas

O MIRAVEC atende agora os **três perfis operacionais da GEVACZ** no servidor (além do **modo visitante** para avaliação externa):

> **Declaração de decisão:** o **Gestor da GEVACZ** (Recife inteiro) e o **Gerente de Distrito Sanitário** (seu DS) consultam o MIRAVEC a cada ciclo para decidir **onde instalar as próximas EDLs**, **se as estações instaladas estão reduzindo o IDO**, **quais registros devolver à origem para conferência** e **onde a vigilância está subdimensionada frente à população, chuva e casos**. O **Agente de Campo** (seus bairros) consulta a lista de armadilhas e o mapa para **conferir e responder pendências diretamente na planilha de origem**.

| ID | Pergunta analítica | Ação apoiada | Fonte no `miravec.sqlite` |
|---|---|---|---|
| **P1** | Quais leituras precisam de conferência na origem e quais distritos atrasam mais de um ciclo (15 dias) entre coleta e digitação? | Devolver pendências ao distrito/laboratório antes de consolidar e cobrar digitação no prazo | `pendencias_leituras`, `leituras`, `miravec_conferencias` |
| **P2** | Como o IDO e o IPO evoluíram por ciclo e mês (2024–2026) e por que o IPO não distingue áreas? | Adotar o IDO como métrica decisória e descontar a sazonalidade ao avaliar intervenções | `indices_ciclo_ds`, `indices_mes`, `indices_bairro` |
| **P3** | Onde estão os pontos quentes descobertos (sem EDL a até 500 m) e quais bairros devem receber novas EDLs primeiro? | Priorizar a alocação de novas EDLs em pontos quentes persistentes sem cobertura | `cobertura`, `pontos_mapa`, `grade_calor`, `prioridade_bairros`, `persistencia_pontos_quentes` |
| **P4** | As EDLs já instaladas reduziram o IDO nas armadilhas vizinhas (descontando a sazonalidade)? | Avaliar eficácia com painel balanceado, sensibilidade ao raio e teste placebo; cobrar datas faltantes | `eficacia_coortes`, `eficacia_sensibilidade`, `eficacia_resumo`, `eficacia_placebo` |
| **P5** | O IDO acompanha ou antecipa os casos de dengue e a chuva, e como está a cobertura por 10 mil habitantes? | Contextualizar alertas climáticos/epidemiológicos e identificar bairros densos sem EDL | `contexto_semana`, `contexto_defasagem`, `contexto_bairro`, `clima_dia` |

**Período, território e unidade de análise.** De **02/01/2024 a 15/07/2026** (24 ciclos/ano em 2024–2025; ciclos 1 a 12 em 2026), cobrindo todos os **8 Distritos Sanitários do Recife** (`94` bairros no Censo IBGE; `95` polígonos no shapefile municipal). As unidades de análise variam por camada: **armadilha × ano × ciclo** (`leituras`, 152.513 linhas), **armadilha** (`cobertura`, 2.871), **local de EDL** (`pontos_edl`, 385), **célula de 500 m** (`grade_calor`, 532), **coorte de instalação** (`eficacia_coortes`, 18) e **semana epidemiológica / bairro** (`contexto_*`).

**O que fica fora desta entrega.** Substituição da coleta em campo ou da digitação oficial em laboratório (fluxo previsto na Fase 3 do roadmap), login institucional único (SSO) com a Prefeitura e modelagem preditiva individual de casos por imóvel.

**Conclusões que os dados NÃO autorizam.** (1) O IDO mede densidade de ovos em armadilhas, **não** risco individual ou incidência clínica de dengue; (2) maior IDO perto de EDLs em cortes transversais reflete **viés de seleção** (a GEVACZ instalou onde havia mais ovos), não piora causada pela estação; (3) correlações entre chuva, IDO e casos (`r = 0,52` e `r = 0,41`) mostram **associação temporal sazonal**, não causalidade isolada; (4) resultado inconclusivo no DiD (`IC95%: −15,8% a +3,0%`) significa **ausência de evidência** com a janela atual e 175 datas ausentes, não prova de ineficácia.

---

## 3. Pedido de dados faltantes (rastreamento AV1 → Entrega Final)

Todos os **10 pedidos registrados na AV1** foram rastreados até a entrega final, somados a **4 novas lacunas reveladas pela base real**.

### Rastreamento dos 10 pedidos da AV1

| # | Pedido da AV1 | Situação na entrega final | O que foi feito / evidência |
|---|---|---|---|
| **1** | Planilhas reais digitadas (2024 a 2026) | **Resolvido** | Recebidas e processadas as 17 planilhas reais (2024 DS I–VIII, 2025 DS I–VIII e Geral 2026): **152.513 leituras** |
| **2** | Data de digitação por registro | **Resolvido parcialmente** | Disponível na planilha de 2026 (`DT_DIG`), permitindo medir mediana de **15 dias**; ausente nas planilhas de 2024–2025 |
| **3** | Significado do campo `QT` | **Pendente com a GEVACZ** | Mantido fora de todo cálculo analítico (`docs/dicionario-de-dados.md`) |
| **4** | Regra oficial para OVT seca, OVT extraviada e palheta extraviada | **Tratado por convenção documentada** | `F/E/R/D` ficam fora do denominador (`OBS_SEM_LEITURA`); OVT seca sem contagem tratada com sensibilidade |
| **5** | Confirmação do fator ×100 no IDO | **Pendente com a GEVACZ** | Adotada definição da Nota Técnica nº 3/2025 (ovos ÷ positivas, sem ×100) documentada em todas as telas |
| **6** | Regra de atribuição de ciclo para palheta recuperada (`REC`, 5.709 leituras) | **Pendente com a GEVACZ** | Preservado código `REC` e registrado em [`docs/dicionario-de-dados.md`](dicionario-de-dados.md#L56-L58) |
| **7** | Significado dos códigos de tipo de imóvel (`O`, `C`, `R`) | **Pendente com a GEVACZ** | Não usado como filtro decisório |
| **8** | Número de armadilhas programadas/instaladas por bairro e ciclo | **Pendente com a GEVACZ** | Continua usando registros recebidos/examinados sem inferir cobertura da programação |
| **9** | Cadastro unificado de EDLs com localização e data de instalação | **Resolvido parcialmente** | Unificado `TOTAL DE EDL POR DS.xlsx` (379 locais ativos, 1.430 EDLs) + 8 shapefiles (+155 coordenadas); **ainda faltam 175 datas de instalação** |
| **10** | Total correto de EDLs no DS VI | **Resolvido** | Contagem linha a linha do cadastro unificado auditada e reconciliada com as abas por distrito (`DECISOES`, item 14) |

### Novas lacunas reveladas pelos dados reais (para devolução à GEVACZ)

| Lacuna real encontrada | Quantidade / impacto | Onde está registrada |
|---|---|---|
| **Locais ativos de EDL sem data de instalação** | **175 de 379 locais** (concentrados no DS VI e DS VIII) — tiram coortes e 1.382 armadilhas da inferência causal DiD | `pendencias_edl.csv`, página *Qualidade dos dados* |
| **EDLs sem coordenada mesmo após shapefiles** | **17 locais / 36–38 estações** (DS II e VIII, mais USF Parque dos Milagres sem bairro) — geram estado "desconhecida" | `pendencias_edl.csv`, [`DECISOES`](DECISOES-DE-LIMPEZA.md#L351-L410) |
| **Armadilhas só de 2024–2025 sem georreferenciamento** | **278 códigos** (de 491 sem coordenada no total) ficam fora dos gráficos espaciais e do DiD | `leituras_tidy.csv`, [`README.md`](../README.md#L116-L117) |
| **Leituras suspeitas ou inconsistentes na origem** | **288 pendências** (datas anteriores à coleta, fechada com ovos, envio antes da coleta, > 3.000 ovos) + `INMET_TOKEN` ausente | `pendencias_leituras.csv`, página *Conferir na origem* |

---

## 4. Encomenda específica do grupo

Todos os requisitos da trilha do Grupo 1 (que na AV1 tinham itens marcados como *"não se aplica"* ou *"meta"*) estão agora **integralmente executados sobre os dados reais**:

| Exigência da ficha do Grupo 1 | Onde está na entrega final | Situação |
|---|---|---|
| Mapa do fluxo adotado (existente vs. integrado pelo MIRAVEC) | Seção 1 (diagrama 4 camadas) e [`docs/arquitetura.md`](arquitetura.md) | **Executado** |
| Dicionário completo (OVT, EDL, Neon e 4 APIs) e códigos de situação | Seção 5 e [`docs/dicionario-de-dados.md`](dicionario-de-dados.md) | **Executado** |
| Definição de observação válida e fórmulas para cada indicador (I1–I8) | Seção 7 e [`src/pipeline/analise/indices.py`](../src/pipeline/analise/indices.py) | **Executado** |
| Diagnóstico completo das EDLs (cadastro unificado + shapefiles + DiD) | Seções 1, 5, 7 e 11; `pontos_edl.csv` e `eficacia_*` | **Executado** |
| Marcas de tempo reais (coleta → leitura → digitação → envio) | Seções 7 e 8 (`mediana = 15 dias`, Gráfico 7) | **Executado** |
| Rastreamento de problemas reais da entrada até a auditoria | Abaixo e Seção 6 (`auditoria/*.csv`, `pendencias_leituras.csv`) | **Executado** |
| Distinção entre recebido, examinado, positivo, sem leitura e pendente | Seções 5, 6 e 7; páginas *Visão geral*, *Minha área* e *Conferir* | **Executado** |
| Denominador recalculado em tempo real ao aplicar filtros e perfis | Seções 10 e 11 (`dados.recortar()` e testes `pytest`) | **Executado** |

### Evidências reais rastreáveis da entrada à auditoria

1. **Ordem temporal impossível (`validar_datas_processo`):** na planilha de 2026, todo o ciclo 3 do bairro **SAT** teve a data de leitura gravada em `04/02/2026` para coletas ocorridas em `26/02/2026` (60 leituras), além de 3 registros com digitação anterior à coleta. A regra `coleta ≤ leitura ≤ digitação` esvaziou as **63 datas inválidas** e gravou cada par original × tratado em `auditoria_datas_processo.csv`, evitando distorcer o tempo de laboratório.
2. **Datas digitadas no ano errado (`corrigir_ano_coleta`):** nos ciclos finais de 2024 (3.857 coletas de dez/24 digitadas como dez/25) e 2025 (6.940 coletas de nov–dez/25 digitadas como 2026), o algoritmo pelo calendário quinzenal corrigiu **12.334 datas**, descartou **157** e registrou tudo em `auditoria_datas_coleta.csv`.
3. **Erros de digitação na contagem de ovos (`limpar_contagens`):** a armadilha `VAR4122` trouxe o serial de data do Excel (`45.533`) como contagem de ovos, e `EM4012` trouxe o próprio número do código (`4.012`). Ambas foram descartadas (`7` nas planilhas, `5` no Neon) e registradas em `auditoria_contagens_ovos.csv` e `pendencias_leituras.csv`.
4. **Chaves com espaço/barra (`normalizar_id_ovt`):** normalizar `REC 1001 → REC1001` e `ROS/2001 → ROS2001` elevou as armadilhas casadas com coordenada de **2.506 para 2.871** (**+365 armadilhas**, recuperando **13.872 leituras** históricas do DS II).

---

## 5. Inventário e dicionário

### Bases reais, banco Neon e APIs externas

| Fonte / Camada | Origem / Tabela | Grão e chave | Período e volume real |
|---|---|---|---|
| **Leituras OVT 2026** | `PLANILHA GERAL OVT 2026 ...xlsx` / Neon `monitoramento` | armadilha × ciclo (`ano + ciclo + id_ovt`) | 26/01 a 15/07/2026 · **31.455 leituras**, 2.871 armadilhas, ciclos 1–12 |
| **Leituras OVT 2024–2025** | 16 arquivos `.xls` por DS (`OVITRAMPAS 2024/`, `2025/`) / Neon `monitoramento` | largo → longo (`ano + ciclo + id_ovt`) | **60.344** (2024) + **60.714** (2025) = **121.058 leituras**, 24 ciclos/ano |
| **Georreferenciamento OVT** | `Georreferenciamento OVT 2026 ATUALIZAÇÃO.xlsx` / Neon `cadastro` | armadilha (`id_ovt`) | 2.872 linhas · **2.658** válidas no Recife (com `lat_texto`/`lon_texto` no ETL) |
| **Cadastro e Shapefiles EDL** | `TOTAL DE EDL POR DS.xlsx` + `ESTAÇÕES DISSEMINADORAS shapefile/` / Neon `miravec_*` | local (`id_edl`: `DS<n>-<nnn>`) | **379 locais ativos (1.430 EDLs)** + 6 retirados · **155 coords** do shapefile |
| **Malha municipal** | `BASE Distritos sanitários shapefile/` (`DSI.shp`–`DSVIII.shp`) / Neon | polígono de bairro | **95 polígonos** (SIRGAS 2000 / EPSG:31985 → WGS 84) |
| **InfoDengue (Fiocruz/FGV)** | `info.dengue.mat.br/api/alertcity` (2611606) / `miravec_externas` | semana × doença | **309 linhas** semanais (Dengue, Chikungunya, Zika desde 2024) |
| **Open-Meteo (ERA5 + Forecast)** | `archive-api` + `api.open-meteo.com` / `miravec_externas` | dia | **1.074 dias** (histórico diário desde 2024 + previsão 16 dias) |
| **IBGE Censo 2022** | Agregados por bairro ("basico") / `miravec_externas` | bairro | **94 bairros** do Recife (população e densidade hab/km²) |
| **INMET Estação A301** | `apitempo.inmet.gov.br` (ou CSV anual) / `miravec_externas` | dia (≥ 20 h válidas) | Contingência pronta (API retornou 0 B sem `INMET_TOKEN` em 29/11) |
| **Operação do App** | Neon (ou `data/app/miravec_app.sqlite`) | usuário / acesso / chave pendência | `miravec_usuarios`, `miravec_acessos`, `miravec_conferencias` |

**Arquitetura de tabelas no `miravec.sqlite` (37 tabelas em 4 camadas catalogadas em `catalogo.csv`):**

- **Bruto (no Neon, 6 entradas catalogadas):** `monitoramento`, `cadastro`, `miravec_planilha_edl`, `miravec_shapefiles`, `miravec_cargas`, `miravec_externas`.
- **Tratado (7 tabelas):** `leituras` (152.513), `armadilhas` (2.871), `pontos_edl` (385), `cobertura` (2.658), `casos_semana` (309), `clima_dia` (1.074), `populacao_bairro` (94).
- **Analítico (14 tabelas):** `indices_ciclo_ds`, `indices_bairro`, `indices_mes`, `prioridade_bairros` (82), `pontos_mapa`, `grade_calor` (532 células), `eficacia_coortes` (18), `eficacia_sensibilidade`, `eficacia_resumo`, `eficacia_placebo`, `persistencia_pontos_quentes`, `contexto_semana` (151), `contexto_defasagem` (18), `contexto_bairro` (82).
- **Controle (10 tabelas):** `verificacoes` (11 regras), `pendencias_leituras` (288), 6 tabelas `auditoria_*`, `fontes_externas`, `catalogo` (além de `execucoes` e `fontes`).

### Dicionário resumido dos campos decisórios

| Campo original → tratado | Significado e tipo | Domínio, regra e nulos | Papel analítico |
|---|---|---|---|
| `ID_OVT` → `id_ovt_cru`, `id_ovt` | Código da armadilha (Nominal) | Letras + 4 dígitos; removidos espaços, traços e barras | Chave de junção (`ano × ciclo × id_ovt`) e georreferenciamento |
| `DT_COLETA` → `dt_coleta` | Data de campo (Temporal) | 02/01/2024 a 15/07/2026; 12.334 corrigidas, 157 descartadas | Eixo temporal contínuo e janelas do mapa e da eficácia |
| `DT_LEITURA`, `DT_DIG` → `dt_leitura`, `dt_dig` | Leitura e digitação (Temporal) | Apenas 2026; exigida ordem `coleta ≤ leitura ≤ digitação` (63 zeradas) | Latência do processo (mediana 15 dias) |
| `N_OVOS` → `n_ovos` | Ovos na palheta (Quantitativo) | 0 a ~4.700; vazio nunca vira zero; >10.000 ou = código → NA | Numerador do IDO e definição de positiva (`> 0`) |
| `OBS` → `obs` | Ocorrência de campo (Nominal) | `F`, `E`, `R`, `D`, `REC` (ou vazio); lixo textual em 2024–2025 limpo | Separa não examinadas (`F/E/R/D`) e sinaliza recuperadas |
| `LATITUDE`, `LONGITUDE` → `lat`, `lon` | Posição WGS 84 (Quantitativo) | 7 formatos unificados; sinal negativo forçado; limites do Recife; ~110 m para visitante | Mapa, distância às EDLs e grade de calor |
| `QUANT. DE EDL REAL` → `qt_edl`, `status` | EDLs por local (Quant./Nominal) | `ativa` (379 locais / 1.430 EDLs) vs. `retirada` abaixo de TOTAL (6 / 31) | Apenas `ativa` com coordenada entra na cobertura |
| `DATA INSTALAÇÃO` → `data_instalacao`, `data_precisao` | Data de implantação (Temporal) | 204 de 379 locais (dia ou mês); 175 ausentes | Define coortes tratadas e janela `−42d / +28d / +42d` do DiD |

### Códigos de situação nas planilhas reais (`OBS`)

| Código | Significado oficial | Tratamento no pipeline Gold |
|---|---|---|
| *(vazio)* com `n_ovos` numérico | Leitura válida realizada | Entra em `examinadas`; se `n_ovos > 0`, entra em `positivas` |
| *(vazio)* sem `n_ovos` | Visitada / sem contagem (ou OVT seca sem código) | Fora de `examinadas` (ausência nunca vira zero); sinalizada em `situacao` |
| `F` | Imóvel fechado | Em `OBS_SEM_LEITURA`: fora de `examinadas`. Se trouxer `n_ovos`, vira pendência |
| `E` | Ovitrampa extraviada | Em `OBS_SEM_LEITURA`: fora de `examinadas`. Se trouxer `n_ovos`, vira pendência |
| `R` | Visita recusada | Em `OBS_SEM_LEITURA`: fora de `examinadas`. Se trouxer `n_ovos`, vira pendência |
| `D` | Imóvel desocupado / desaparecida | Em `OBS_SEM_LEITURA`: fora de `examinadas` |
| `REC` (`REC-2025`, `REC-2026`) | Palheta recuperada no ciclo seguinte | Mantida como observação sinalizada (5.709 leituras; regra de ciclo pendente com GEVACZ) |

---

## 6. Registro de qualidade

O pipeline executa com **trava Write-Audit-Publish (WAP) completa** (`src/pipeline/qualidade.py` e `src/pipeline/__main__.py`): nenhuma base (`miravec.sqlite`), CSV, GeoJSON, página HTML ou manifesto é publicado se qualquer uma das **11 verificações automáticas** falhar (nesse caso, apenas os CSVs de diagnóstico/auditoria são salvos para investigação e o processo sai com código `1`).

### As 11 verificações bloqueantes e o registro de limpeza medido

| Verificação / Regra | Procedimento em código | Resultado medido (base real 29/11/2026) | Decisão e auditoria |
|---|---|---|---|
| **1–2. Chaves e integridade** | `id_ovt` não nulo; `n_ovos ≥ 0`; unicidade em `ano × ciclo × id_ovt` (`normalizar_id_ovt`, `remover_duplicadas`) | +365 armadilhas casadas; 13.872 leituras do DS II recuperadas; 14 duplicadas resolvidas; 124 ciclos recuperados | Mantida leitura com contagem; `auditoria_chaves_ovt` (289 chaves) |
| **3–4. Limites geográficos** | `LIM_LAT` (−8,30 a −7,90) e `LIM_LON` (−35,05 a −34,80); sinal S/O negativo forçado (`ler_coordenada`) | 7 formatos unificados; 2.658 de 2.871 armadilhas válidas; ~2.000 pontos do DS II no mar zerados | Ponto no mar vira NA; 10 armadilhas >100 m do limite saem do mapa (`pendencias_ovt_fora_do_recife`) |
| **5. Cobertura mínima de geo** | Fração das **leituras** com `id_ovt` georreferenciado > 80% | Passa (> 90% das leituras com coordenada válida) | Bloqueia publicação se cair abaixo de 80% (corrige medição sobre cadastro) |
| **6–7. Abrangência dos 8 DS** | Todos os 8 distritos (`I` a `VIII`) presentes nas leituras e no cadastro de EDL | 8 de 8 distritos presentes nas duas bases | Evita entrega parcial por aba ou arquivo ausente |
| **8–9. Cadastro e shapefile EDL** | `id_edl` único; cada ponto do shapefile usado por no máximo 1 local (`completar_coord_shapefile`) | 379 locais ativos (1.430 EDLs), 6 retirados; **155 locais** completados via shapefile (nota ≥ 0,6 + palavra do nome) | `auditoria_edl`; evita casamento falso por nome de rua |
| **10–11. Ordem e datas** | Sem datas futuras; `corrigir_ano_coleta`; `validar_datas_processo` (`coleta ≤ leitura ≤ digitação`) | **12.334 datas** de coleta corrigidas, **157** descartadas; **63 datas** de leitura/digitação zeradas; **7 contagens** descartadas | `auditoria_datas_coleta`, `auditoria_datas_processo`, `auditoria_contagens_ovos`, **288 pendências** devolvidas |

**Execução incremental e carga atômica (`src/pipeline/carga.py`):** a cada execução, o pipeline calcula o **SHA-256** de todas as entradas (planilhas ou tabelas do Neon + respostas brutas das APIs) e de todos os scripts (`src/pipeline/*.py` e `web/*.html`). Se nada mudou, pula o reprocessamento; quando executa, grava o SQLite em arquivo temporário e só realiza a troca atômica após aprovação das 11 regras WAP.

---

## 7. Fichas de indicador

Todos os índices agregam sempre como **soma do numerador ÷ soma do denominador** dentro do recorte filtrado (nunca média de taxas). Na entrega final, as 3 fichas da AV1 foram expandidas para **8 indicadores em produção (I1–I8)**:

| Campo | I1 · Proporção examinada | I2 · IDO *(principal)* | I3 · IPO *(contexto)* | I4 · Latência de digitação |
|---|---|---|---|---|
| **Pergunta** | P1 | P2, P3, P4 | P2 (contraste de saturação) | P1 |
| **Fonte e grão** | `leituras`; armadilha × ciclo | `leituras`; armadilha × ciclo | `leituras`; armadilha × ciclo | `leituras` (2026); leitura |
| **Fórmula** | `100 × examinadas ÷ recebidas` | `ovos ÷ positivas` *(sem ×100)* | `100 × positivas ÷ examinadas` | `mediana(dt_dig − dt_coleta)` |
| **Unidade e filtro** | %; `F/E/R/D` e implausíveis fora | ovos / armadilha positiva | %; satura em 97%–99% | dias (`0` a `400` d válidos) |
| **Limite** | Não mede programação de campo | Vigilância, não risco clínico | Não discrimina áreas no Recife | Disponível só em 2026 |

| Campo | I5 · Cobertura espacial | I6 · Efeito DiD das EDLs | I7 · Defasagem (Spearman) | I8 · Cobertura per capita |
|---|---|---|---|---|
| **Pergunta** | P3 | P4 | P5 | P5 |
| **Fonte e grão** | `cobertura`; armadilha | `eficacia_*`; coorte (painel balanceado) | `contexto_defasagem`; semana × lag | `contexto_bairro`; bairro |
| **Fórmula** | `dist_edl_m ≤ 500 m` (3 estados) | `(IDO trat. dep/ant) ÷ (IDO ctrl. dep/ant) − 1` | `ρ(IDO_t, casos_{t+k})` e `ρ(chuva_{t-k}, IDO_t)` | `10.000 × edls_ativas ÷ pop` |
| **Unidade e filtro** | % coberta / descoberta / desconhecida | % no IDO; IC95% bootstrap (1.000×) | `ρ` de Spearman (`k = 0..8` sem.) | EDLs por 10 mil hab. (IBGE) |
| **Limite** | Raio 500 m a confirmar; 17 EDLs sem geo | 175 EDLs sem data; janela até 15/07 | Associação sazonal, não causalidade | População fixa do Censo 2022 |

### Conferência independente quádrupla

Além da checagem automática em código, os números do MIRAVEC foram validados por **quatro vias independentes**:

1. **Conta manual direta nas células das planilhas (`tests/conferencia_manual_indices.py`):** lê diretamente os `.xlsx`/`.xls` brutos sem nenhuma função do pipeline e recalcula IPO e IDO à mão:

| Recorte conferido à mão | Examinadas | Positivas | Ovos | IPO (mão) | IDO (mão) | IDO (pipeline) | Bate? |
|---|---|---|---|---|---|---|---|
| `RECIFE ANTIGO`, 2026, ciclo 1 | 15 | 15 | 1.006 | 100,0% | 67,1 | 67,1 | **sim** |
| `SOLEDADE`, 2026, ciclo 6 | 9 | 9 | 1.355 | 100,0% | 150,6 | 150,6 | **sim** |
| `ALTO DO MANDÚ`, 2026, ciclo 10 | 8 | 6 | 693 | 75,0% | 115,5 | 115,5 | **sim** |
| `DERBY`, 2026, ciclo 6 | 9 | 8 | 894 | 88,9% | 111,8 | 111,8 | **sim** |
| `COELHOS`, 2024, ciclo 10 | 12 | 12 | 2.786 | 100,0% | 232,2 | 232,2 | **sim** |

2. **Paridade entre duas linguagens (R × Python):** o pipeline foi implementado inicialmente em R (`DECISOES`, item 41) e reescrito em Python (`src/pipeline/`). Comparadas arquivo por arquivo sobre os mesmos dados (28/11/2026), todas as tabelas analíticas, auditorias e coortes saíram idênticas (diferença apenas na 3ª casa do IC bootstrap pela semente aleatória).
3. **Reconciliação banco Neon × planilhas (`tests/comparar_neon_planilhas.py`):** **152.512 de 152.513 leituras idênticas** em contagem, data de coleta e bairro; as 2 divergências detectadas (`JOR8049` 2024 c1 e `CAM3013` 2026 c9) são defeitos no CSV de entrada do ETL externo.
4. **Suíte `pytest` sem rede nem dados privados:** **102 testes passando** (e 3 condicionais) cobrindo regras de limpeza, leitores das 4 APIs via *fixtures*, ida e volta no Postgres, recorte de perfis, modo visitante, WAP e servidor MCP.

---

## 8. Fichas de racionalização visual

As escolhas visuais seguem a hierarquia de precisão perceptual de **Cleveland e McGill (1984)** — posição em escala comum > comprimento > área/cor — e substituem a dupla verde/vermelho do wireframe inicial por **azul (`#2A78D6` / `#3987E5`) para EDLs** e **rampa sequencial laranja (`#EC9562` → `#8A3510`) para IDO**, legível por daltônicos (seção 13).

| Vista / Gráfico | Pergunta e decisão | Marca, canal e escala | Alternativa descartada e o que o leitor conclui / não conclui |
|---|---|---|---|
| **V1 · Série do IDO e saturação do IPO** (`Visão geral`, `Distância`) | **P2:** justifica trocar o IPO pelo IDO e mostra a estação chuvosa | Linha e ponto; posição vertical; IPO recortado em `90–100%` (e `85–100%` no Quarto) com faixa cinza e IDO a partir de zero | **Descartada:** série por número de ciclo (ciclos se sobrepõem no calendário; substituída pela **data de coleta** no app/contexto) e eixo duplo. **Conclui:** o IPO satura em ~98%; o IDO sobe no 1º semestre. **Não conclui:** tendência causal de ano só com 2 semestres. |
| **V2 · Atraso de digitação por DS** (`Visão geral`, `Relatório`) | **P1:** expõe quais distritos atrasam mais de um ciclo (15 dias) | Barra horizontal / boxplot por DS; comprimento / posição em dias com linha de referência em `15 d` e cor para `> 15 d` | **Descartada:** média simples (poucos registros com >100 dias distorcem a média; usada **mediana**). **Conclui:** DS V, VII, VIII e VI passam de 15 dias (mediana geral: 15 d). |
| **V3 · Mapa interativo e grade de calor 500 m** (`Mapa`) | **P3:** localiza pontos quentes descobertos, alcance real das EDLs e células de 500 m | Posição geográfica (`pydeck`), luminosidade do laranja (quartis de IDO), azul para EDLs, anel grosso na prioridade e contorno em toda ovitrampa; grade fixa 500 m (≥ 3 armadilhas); **~110 m** no modo visitante | **Descartada:** mapa coroplético único por bairro (esconderia focos concentrados dentro de bairros grandes como Boa Viagem) e célula com 1 armadilha (muito ruidosa). **Conclui:** onde há pontos quentes sem EDL e o efeito de reduzir o raio de 500 m para 250 m. |
| **V4 · Onde instalar + dispersão multivariada** (`Onde instalar`, `Relatório`) | **P3:** ranqueia bairros e cruza IDO × % cobertura × tamanho × DS | Tabela ordenada e barras de pontos quentes descobertos; dispersão posição X/Y (duas métricas) + área (armadilhas) + matiz Okabe-Ito (DS) | **Descartada:** ordem alfabética (rascunho da AV1) ou ranking por IDO bruto sem cobertura. **Conclui:** Boa Viagem lidera com 23 pontos quentes sem EDL (39% coberta). **Não conclui:** que EDL piora o bairro (correlação = `0,01` por viés de seleção). |
| **V5 · Eficácia DiD, raio e placebo** (`Eficácia das EDLs`) | **P4:** responde se as EDLs reduziram os ovos perto delas | Ponto e intervalo IC95% em escala comum centrada no zero; barras divergentes por coorte | **Descartada:** comparar faixas de distância em corte transversal sem grupo controle ou antes/depois (confundiria efeito com viés de instalação). **Conclui:** resultado inconclusivo (`−7,2%`, IC95% cruza o zero). |
| **V6 · Contexto externo e per capita** (`Contexto`) | **P5:** relaciona IDO semanal com dengue, chuva (e previsão 16 d) e IBGE | Séries semanais alinhadas em painel compartilhado; tabela de defasagem (`0–8` sem.); tabela per capita | **Descartada:** sobrepor 3 grandezas no mesmo eixo vertical. **Conclui:** chuva (`r = 0,52`, lag 3 sem.) e casos (`r = 0,41`, lag 4 sem.) se associam ao IDO; Alto José do Pinho tem IDO 303,3 e 0 EDL/10 mil hab. **Não conclui:** causalidade. |
| **V7 · Pendências e qualidade auditada** (`Conferir`, `Qualidade`, `Minha área`) | **P1:** devolve erros à origem e exibe as 11 travas WAP e 6 auditorias | Tabelas filtradas pelo recorte com busca, badge de status e formulário com histórico | **Descartada:** esconder erros de origem e corrigir silenciosamente. **Conclui:** transparência integral do dado alterado e do que aguarda campo. |

### Figuras reais geradas pelo projeto

![Evolução do IDO por ciclo (2024–2026)](../reports/figuras_python/01_ido_por_ciclo.png)

![Saturação do IPO por ciclo (2024–2026)](../reports/figuras_python/02_ipo_por_ciclo.png)

![IDO por distrito e mês em 2026](../reports/figuras_python/03_ido_ds_mes_2026.png)

![Distribuição da contagem de ovos por palheta positiva](../reports/figuras_python/04_distribuicao_ovos.png)

Os dois gráficos adicionais gerados em R/ggplot2 — **dispersão multivariada por bairro** (IDO × cobertura × armadilhas × distrito) e **boxplot de latência coleta → digitação por DS** (destacando a régua de 15 dias) — estão incorporados diretamente em [`reports/relatorio-eda.html`](../reports/relatorio-eda.html) e na versão compilada [`reports/racionalizacao-final.pdf`](../reports/racionalizacao-final.pdf).

---

## 9. Revisão de vistas, método e segurança

Ao longo do projeto, cinco revisões críticas — guiadas por testes, auditoria visual e requisitos de LGPD — transformaram o código e as visualizações:

1. **Revisão da V2 (AV1 → Final):** na AV1, Coelhos no ciclo 15 (sem fichas) aparecia como IDO = `0`, induzindo o leitor a achar que não havia ovos. A revisão manteve a ausência como lacuna marcada (`"sem dados"`) com barras de examinadas em baixo — padrão mantido no app final (ponto vazado/linha descontínua e aviso onde as leituras terminam).
2. **Revisão de paleta, contraste e títulos (`DECISOES`, itens 31 e 40; `acessibilidade.md`):**
   - Troca do verde por azul para eliminar confusão na deuteranopia/protanopia; adição de contorno claro/escuro em todas as ovitrampas (corrigindo contraste `1,85:1` / `1,93:1` contra o fundo do mapa); e escurecimento de botão primário (`#2B6FCB`, `4,95:1`), código inline (`#6FAE92`, `6,8:1`) e código em legenda (`#B5E0CC`, `5,1:1`) no tema escuro do Streamlit.
   - Quatro títulos do relatório Quarto que não se sustentavam após o recálculo completo foram reescritos para refletir exatamente os números (por exemplo, *"Os bairros mais infestados estão entre os menos cobertos"* → *"Entre os bairros, infestação e cobertura por EDL não andam juntas"*, Spearman = `0,01`).
3. **Revisão estatística do modelo DiD (`DECISOES`, item 44):** durante a auditoria pré-SR2 (29/11/2026), corrigimos dois vieses metodológicos em `src/pipeline/analise/eficacia.py`:
   - **Painel balanceado por coorte:** passaram a entrar apenas armadilhas com leitura válida nas duas janelas (`antes` e `depois`), eliminando o salto artificial de armadilhas novas de 2026 nas coortes da virada 2025→2026.
   - **Controle fixo na sensibilidade ao raio:** ao testar 250 m e 350 m, armadilhas entre 250 m e 500 m (sob possível influência da EDL) deixaram de contaminar o grupo controle, que permaneceu fixo fora de `500 m` (`397` armadilhas).

| Métrica DiD | Modelo anterior (28/11) | Modelo corrigido (29/11 — painel balanceado + controle fixo) |
|---|---|---|
| **Efeito geral a 500 m** | −5,5% (IC95%: −14,8% a +4,8% · 535 tratadas) | **−7,2%** (**IC95%: −15,8% a +3,0%** · 471 tratadas) |
| **Sensibilidade a 350 m** | −1,0% (904 controles) | **−7,1%** (397 controles fixos) |
| **Sensibilidade a 250 m** | +6,9% (1.401 controles contaminados) | **−2,4%** (397 controles fixos) |
| **Placebo (1 ano antes)** | +5,8% (IC95% inclui zero) | **+6,7%** (IC95%: −2,9% a +18,5%, inclui zero) |

4. **Revisão da trava Write-Audit-Publish e leitura Neon (`DECISOES`, itens 29, 33 e 45):** preservação de `latitude_texto`/`longitude_texto` no ETL (`+256` armadilhas recuperadas), correção do nome do bairro em 5.986 leituras antigas, validação de `LIM_LON` além de `LIM_LAT`, cálculo da cobertura mínima de 80% sobre as **leituras** (não sobre o cadastro) e bloqueio total da publicação (SQLite, CSV, mapa e HTML) em falha de regra.
5. **Revisão arquitetural de LGPD e publicação Cloud (`PR #11` e `PR #12`):** remoção da antiga cópia pública `data/publico/miravec.sqlite` do GitHub (substituída por geração sob demanda via Neon em [`src/app/preparo.py`](../src/app/preparo.py)) e substituição das contas reais de demonstração pelo **Modo Visitante seguro** (só leitura na sessão, posição arredondada ao centro de célula de ~110 m em `dados.aproximar()`, sem link do Google Maps, sem exemplos de auditoria com coordenada, Assistente IA em cópia em memória sem colunas pessoais e cota diária compartilhada `MIRAVEC_IA_LIMITE_VISITANTE`).

---

## 10. Arquitetura do produto e wireframe funcional

O produto final entrega o sistema completo em **4 camadas integradas** — substituindo o painel estático único da AV1 por uma aplicação interativa multiperfil servida pelo servidor (`streamlit_app.py`), onde o navegador recebe apenas os dados autorizados ao recorte do usuário.

### Perfis, perspectivas e controle de acesso

| Perfil / Modo | Recorte aplicado no servidor (`dados.recortar()`) | Páginas disponíveis | Permissões e travas |
|---|---|---|---|
| **Gestor da GEVACZ** *(conta real)* | Recife inteiro (8 DS) | 12 páginas (`Visão geral`, `Mapa`, `Distância e ovos`, `Onde instalar`, `Eficácia`, `Cadastro`, `Contexto`, `Conferir na origem`, `Qualidade`, `Assistente IA`, `Usuários`, `Minha conta`) | Cria/gerencia usuários com senha provisória; consulta Neon `NEON_LEITURA` ou SQLite; registra conferências |
| **Gerente de distrito** *(conta real)* | Apenas o seu DS (`ds == u.ds`) | 11 páginas (sem `Usuários`) | Vê eficácia global (poder estatístico) e contexto, mas dados de armadilhas/EDL filtrados ao DS |
| **Agente de campo** *(conta real)* | Apenas seus bairros (`bairro ∈ u.bairros`) | 6 páginas (`Minha área`, `Mapa`, `Cadastro`, `Conferir na origem`, `Assistente IA`, `Minha conta`) | Vê link do Google Maps na lista de campo; responde pendências gravando no banco |
| **Modo Visitante** *(`MIRAVEC_DEMO=1`)* | 3 perspectivas sem conta (`Gestor`, `Gerente DS VI`, `Agente Boa Viagem`) | 11 / 11 / 6 páginas (nunca `Usuários`) | **Somente leitura:** respostas só em `st.session_state`, posição ~110 m (LGPD), sem link Maps, sem `lat`/`lon` no CSV ou auditorias, IA sem colunas pessoais e cota compartilhada |

### Controles de segurança, filtros e estados da interface

- **Autenticação (`src/app/auth.py`):** hash `bcrypt` custo 12, comparação contra hash falso para prevenir enumeração de e-mails, bloqueio por 15 minutos após 5 falhas consecutivas, troca obrigatória de senha provisória, recarregamento de perfil/ativo a cada interação e encerramento por 30 minutos de inatividade.
- **Assistente IA & MCP (`src/mcp_server/banco.py`):** validação de privilégios do papel `NEON_LEITURA` (recusa `DATABASE_URL` do dono), consultas em transação somente leitura (`prepare=True`, timeout 15 s) no Postgres, e no SQLite `PRAGMA query_only = ON` + `sqlite3.set_authorizer` bloqueando escrita, `ATTACH` e tabelas restritas (`miravec_usuarios`, `miravec_acessos`). Visitantes sempre usam cópia em memória sem colunas casando `_COLUNA_PESSOAL` nem tabelas `auditoria_*`.
- **Estados explícitos na UI:** (1) *Preparando via Neon* (`_acompanhar_preparo` mostra etapa 1–8 e tempo ao vivo enquanto o login funciona); (2) *Sem dados / API ausente* (exibe aviso claro sem derrubar outras abas); (3) *Zero calculado vs. sem dados* (mantém `0` numérico distinto de ausência `"—"` / `"sem dados"`); (4) *Cota IA esgotada* (bloqueia novas perguntas preservando o resto do dashboard).

---

## 11. Testes numéricos, automatizados e de sensibilidade

### Suíte automatizada e CI/CD (`CI MIRAVEC`)

A cada push na `main` ou pull request, o workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) executa `python -m pytest -q` sem necessidade de planilhas privadas nem internet:

| Bloco de testes | Quantidade | O que valida |
|---|---|---|
| **Pipeline Gold** (`tests/pipeline/`) | **60 passando** | Regras de limpeza (datas, chaves, 7 formatos de coordenada, contagens), leitura de *fixtures* das 4 APIs externas, análise DiD balanceada, travas WAP (bloqueio de publicação em falha) e ida/volta |
| **App Streamlit e LGPD** (`tests/app/`) | **26 passando** (+ 1 condicional pipeline) | Autenticação `bcrypt`, bloqueio 5/15 min, recorte no servidor (inclusive auditoria), preparo via Neon, modo visitante ~110 m, ocultação de link/coordenada e cota IA compartilhada |
| **Servidor MCP e Assistente** (`tests/mcp/`) | **16 passando** (+ 1 condicional Postgres) | Ferramentas `@mcp.tool`, `sqlite3.set_authorizer`, bloqueio de escrita/`ATTACH`, cópia isolada do visitante sem `lat`/`logradouro`/`auditoria_*` e `AssistenteDeepSeek` com *mock* |
| **Total no CI (`main`)** | **102 passed, 3 skipped** | Verde no commit `a91532f` (CI MIRAVEC em 1m05s) |

Além do `pytest`, foi executado **teste ponta a ponta da interface Streamlit (`streamlit.testing.v1.AppTest`)** sobre a `main` após o merge do PR #12, validando o fluxo de entrada sem erros nas 3 perspectivas do modo visitante (`visitante_gestor`, `visitante_gerente_ds`, `visitante_agente`) e confirmando a ocultação dos botões com `MIRAVEC_DEMO=0`.

### Análises de sensibilidade e robustez nos dados reais

1. **Sensibilidade do raio de cobertura das EDLs (`500 m` vs. `250 m`):** a 500 m (premissa de alcance do *Aedes*), **84%** das armadilhas estão cobertas e restam **92** pontos quentes descobertos (Boa Viagem lidera com 23). Ao reduzir a premissa para **250 m** no controle do mapa, a cobertura cai para **41%**, demonstrando por que a validação desse raio com a GEVACZ altera a escala da priorização.
2. **Sensibilidade da eficácia DiD ao raio (com controle fixo fora de 500 m, 397 armadilhas):** a 500 m o efeito é **−7,2%** (`IC95%: −15,8% a +3,0%`); a 350 m é **−7,1%**; a 250 m é **−2,4%**. Como o efeito não aumenta quanto mais próxima a estação está, a análise reforça o veredito inconclusivo.
3. **Teste placebo temporal (1 ano antes da instalação, sem EDLs):** gerou variação de **+6,7%** (`IC95%: −2,9% a +18,5%`, incluindo zero), mostrando ausência de tendência prévia espúria nas áreas tratadas.
4. **Persistência dos pontos quentes:** das **509 armadilhas** no quartil superior do IDO nos últimos 90 dias, **48%** já estavam no quartil superior um ano antes (contra **25%** ao acaso; Spearman = `0,48`), e 5 dos 10 primeiros bairros se repetem — confirmando que o ranking aponta focos estruturais, não ruído de um ciclo isolado.

---

## 12. Teste de leitura e validação com usuário

### Teste de leitura externo executado (base da AV1 — 20/10/2026)

Executado com pessoa adulta externa ao grupo, sem explicação prévia e cronometrado (2 min 30 s totais, roteiro completo no pacote da AV1):

| Tarefa | Pergunta | Resposta esperada | Resultado | Tempo |
|---|---|---|---|---|
| **1 · Localizar** | No ciclo 18, qual problema revisar primeiro? | OVT seca: 5 registros (3,8% de 132) | **Coincidiu** (identificou OVT seca e 3,8%) | 25 s |
| **2 · Comparar** | O que mudou no IDO e nas examinadas entre ciclos 12 e 18? | IDO caiu de 92,5 para 40,5; examinadas de 114 para 124 | **Coincidiu** | 45 s |
| **3 · Decidir e limite** | Qual bairro aprofundar e o que não se pode concluir? | São José ou Santo Amaro (diferença 0,3); sem risco de doença; base simulada | **Coincidiu** (notou empate e limites) | 50 s |

### Protocolo de validação presencial com a GEVACZ (`docs/validacao/roteiro-teste-gevacz.md`)

Para o produto completo sobre dados reais, o grupo elaborou o protocolo completo de validação presencial (~25 min por sessão, a ser aplicado com analista ou gestor real da GEVACZ), contendo:

1. **Teste de 5 segundos** nas 5 vistas principais (*Painel*, *Mapa*, *Eficácia*, *Cadastro*, *Qualidade*) anotando a resposta literal do participante.
2. **Reconhecimento sem ajuda da área prioritária:** *"Se você tivesse 10 estações novas para instalar amanhã, onde colocaria?"* — verificando se o usuário identifica Boa Viagem e os pontos quentes descobertos pelo contorno grosso e pelo ranking.
3. **Quatro tarefas operacionais cronometradas (T1–T4):** identificar distrito mais lento na digitação (`DS V`/`VII`, 18 d), contar pontos quentes descobertos no DS VI, interpretar o veredito de eficácia e checar data de instalação no cadastro.
4. **Matriz achado → decisão (`corrigir` / `rejeitar`):** todo achado classificado por gravidade (`impede`, `atrasa`, `incomoda`) ligado ao arquivo/commit de correção.

**Transparência sobre o estado atual:** até a data de encerramento desta entrega (12/12/2026), o teste presencial com usuário real da GEVACZ ainda **não foi aplicado em campo**, ficando documentado como próxima atividade operacional com o parceiro.

---

## 13. Acessibilidade e rigor visual

A acessibilidade foi auditada quantitativamente em todas as versões visuais do projeto (`python docs/acessibilidade/medir_cores.py` e scripts Playwright + `axe-core` em `tests/web/`).

### Simulação de daltonismo (CIELAB ΔE, Machado et al., 2009)

| Visão simulada | Ordem clara → escura da rampa IDO preservada? | Menor ΔE entre faixas vizinhas | Menor ΔE entre EDL (azul) e qualquer faixa IDO |
|---|---|---|---|
| **Normal** | sim | **12,9** | 98,6 |
| **Deuteranopia** | sim | **11,7** | 100,4 |
| **Protanopia** | sim | **12,6** | 89,2 |
| **Tritanopia** | sim | **12,6** | 83,1 |

*(ΔE > 10 indica distinção perceptual clara à vista em todas as deficiências de cor testadas.)*

![Simulação da paleta do mapa em visão normal, deuteranopia, protanopia e tritanopia](../docs/acessibilidade/paleta_daltonismo.png)

### Contraste WCAG 2.2 medido (claro, escuro e ajustes no Streamlit)

| Elemento | Tema claro | Tema escuro | Mínimo WCAG 2.2 | Situação e correção aplicada |
|---|---|---|---|---|
| **Texto principal / secundário** | `15,5:1` / `7,9:1` | `14,5:1` / `9,4:1` | `4,5:1` | **Atende** |
| **Legendas e notas sobre fundo** | `5,1:1`–`5,4:1` | `5,7:1`–`6,0:1` | `4,5:1` | **Corrigido** (cinza claro ajustado de `#6B756F` para `#616B65`) |
| **Ponto de EDL sobre bairro / água** | `3,7:1` / `3,3:1` | `4,1:1` / `4,7:1` | `3,0:1` | **Atende** |
| **Contorno de toda ovitrampa** | `6,8:1` | `8,1:1` | `3,0:1` | **Corrigido** (adicionado contorno porque faixas extremas têm `1,85–1,93:1`) |
| **Botão primário (Streamlit escuro)** | — | `4,95:1` | `4,5:1` | **Corrigido** (`#2B6FCB` no CSS de `_estilo_global`) |
| **Código inline / em legenda (Streamlit)** | — | `6,8:1` / `5,1:1` | `4,5:1` | **Corrigido** (`codeTextColor = "#6FAE92"` e `#B5E0CC` em legenda) |

### Redundância e auditoria automática completa

- **Nenhuma informação depende só da cor:** toda faixa de IDO traz limite numérico e dica textual; pontos quentes descobertos têm anel mais grosso e aparecem em tabela/CSV; cobertura desconhecida usa anel cinza; ano atual tem linha mais espessa e rótulo na ponta; mês incompleto usa marcador vazado.
- **App HTML (`tests/web/auditar_acessibilidade.js`, 20/11/2026):** **5 telas em 2 temas (10 combinações)** com **0 violações no axe-core** (WCAG 2.0/2.1/2.2 A/AA) e **nota 100 em Acessibilidade no Lighthouse** nas 5 telas (`docs/acessibilidade/resumo.md`).
- **App Streamlit (`tests/web/auditar_streamlit.js`, 03/12/2026):** **30 telas auditadas** (login + todas as páginas nos 3 perfis) com **0 violações** (`docs/acessibilidade/streamlit/resumo.md`).
- **Limitações honestas:** os pontos renderizados em WebGL pelo `pydeck` não são inspecionáveis por DOM pelo `axe-core` nem recebem foco individual pelo teclado — toda a informação tabular do mapa é acessível por teclado nas tabelas equivalentes de *Onde instalar*, *Distância e ovos*, *Cadastro* e *Minha área*.

---

## 14. Resultados e limites

### Achados consolidados nos dados reais (execução de 29/11/2026)

| Pergunta | Achado comprovado | Evidência / Onde ver | Ação sustentada agora |
|---|---|---|---|
| **P1 · Qualidade e atraso** | Mediana de **15 dias** entre coleta e digitação (DS V/VII levam 18 d); **288 leituras** com inconsistência e **12.334 datas** corrigidas | `pendencias_leituras`, Gráfico 7, página *Conferir* | Devolver lista das 288 pendências por DS/agente e cobrar digitação no ciclo de 15 dias |
| **P2 · IPO vs. IDO** | **IPO satura em 97%–99%** (98% das armadilhas têm ovos); IDO varia com a chuva (1º sem. > 2º sem.; jun/26 −21% vs. jun/25) | Gráficos 1–3, página *Visão geral* e *Distância* | Adotar **IDO** como indicador decisório principal e comparar meses equivalentes |
| **P3 · Cobertura e prioridade** | **84%** cobertas a 500 m (**41%** a 250 m); **92 pontos quentes descobertos**; **48% de persistência** em 1 ano; **Boa Viagem** lidera com **23** | Página *Mapa*, *Onde instalar*, `persistencia_*` | Priorizar instalação de novas EDLs nos 92 pontos quentes descobertos (iniciando por Boa Viagem) |
| **P4 · Eficácia das EDLs** | Efeito de **−7,2% a 500 m (IC95%: −15,8% a +3,0%)** em 18 coortes (471 tratadas); não cresce a 250 m (−2,4%); placebo `+6,7%` | Página *Eficácia*, `eficacia_resumo` | **Não** afirmar redução causal ainda; cobrar da GEVACZ as **175 datas de instalação faltantes** e dados pós-jul/2026 |
| **P5 · Contexto externo** | Chuva antecede IDO em **3 semanas (`r = 0,52`)**; IDO antecede dengue em **4 semanas (`r = 0,41`)**; Alto José do Pinho tem IDO 303,3 e **0 EDL/10 mil hab.** | Página *Contexto*, `contexto_*` | Usar chuva/IDO como alerta sazonal contextual e corrigir lacunas per capita em bairros densos |

### Hipóteses rejeitadas e interpretações corrigidas

1. *"O IPO mostra queda perto das EDLs"* → **Rejeitada:** o IPO varia 0,3 p.p. entre faixas de distância (`98,1%` a `98,4%`), completamente saturado.
2. *"A EDL piora o IDO porque o índice perto dela é maior (210 vs. 160)"* → **Corrigida:** viés de seleção da GEVACZ (que instala primeiro onde já há mais ovos); quando controlado pelo DiD antes/depois, a estimativa pontual fica negativa (`−7,2%`).
3. *"Bairros mais infestados são os menos cobertos por EDL"* → **Rejeitada:** a correlação de Spearman entre cobertura e IDO é `0,01` (nula); os 14 bairros mais infestados já têm >70% de cobertura, com exceção estrutural de Boa Viagem (39%, 157 armadilhas).
4. *"Na sensibilidade a 250 m o efeito sobe para +6,9%"* → **Corrigida:** o sinal positivo vinha de contaminar o grupo controle com 1.004 armadilhas entre 250 m e 500 m; com controle fixo (>500 m), o resultado corrigido é `−2,4%`.

**Limites explícitos:** janela curta de acompanhamento pós-instalação (coletas só até 15/07/2026), 175 EDLs sem data, 278 códigos de 2024–2025 sem georreferenciamento, ausência de `INMET_TOKEN` no ambiente sem token, chuva do Open-Meteo em grade de ~10 km (cidade, não bairro) e ausência de validação presencial com a GEVACZ.

---

## 15. Como reproduzir

Todos os caminhos são relativos à raiz do repositório (`Projeto-grupo-1/`). Um clone limpo executa sem ajustes manuais:

### A · Modo completo local (Python 3.12)

```bash
# 1. Instalar dependências
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 2. Copiar .env.example para .env.local (DATABASE_URL, DEEPSEEK_API_KEY, etc.)
#    OU colocar as planilhas da GEVACZ em data/raw/ (ver data/raw/README.md)

# 3. Camada 1 (opcional): ETL Bronze (MongoDB) -> PySpark -> Silver (Neon/SQLite)
python main.py --etl

# 4. Baixar APIs externas e rodar Camada 2 (Pipeline Gold com trava WAP)
PYTHONPATH=src python -m pipeline.extracao.externas
python main.py                    # lê Neon se houver .env.local, senão data/raw/

# 5. Camada 3: abrir Dashboard Streamlit + Assistente IA
streamlit run streamlit_app.py    # no Windows: scripts/executar_windows.bat e scripts/abrir_app.bat

# 6. Camada 4: testar Servidor MCP (FastMCP)
python src/mcp_server/servidor.py
```

### B · Conferências e suíte automatizada

```bash
python -m pytest -q                           # 102 passed, 3 skipped (sem dados nem rede)
python tests/conferencia_manual_indices.py    # 5 de 5 recortes idênticos
python tests/comparar_neon_planilhas.py       # reconciliação Neon x planilhas (requer .env.local + data/raw)
python docs/acessibilidade/medir_cores.py     # contraste WCAG 2.2 e simulação de daltonismo
quarto render reports/relatorio-eda.qmd       # gera reports/relatorio-eda.html (requer R + Quarto)
```

### C · Docker (reprodutível sem instalar Python nem Java)

```bash
docker compose run --rm pipeline PYTHONPATH=/app/src python -m pipeline.extracao.externas
docker compose run --rm pipeline              # ou com --env-file .env.local e --fonte neon
docker compose up app                         # http://localhost:8501
```

### D · Streamlit Community Cloud (ambiente publicado)

Conectar `albertojr-ctrl/Projeto-grupo-1` (branch `main`, entrypoint `streamlit_app.py`, Python 3.12) e definir em **Settings → Secrets**: `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `DEEPSEEK_API_KEY`, `LLM_BASE_URL`, `MODELO`, `MIRAVEC_DEMO="1"` (ativa o modo visitante seguro), `MIRAVEC_IA_LIMITE_DIA="20"` e `MIRAVEC_IA_LIMITE_VISITANTE="20"`.

---

## 16. Contribuições

Todos os seis integrantes participaram de forma equivalente ao longo do projeto (SR1, AV1, SR2 e entrega final) e revisaram o repositório e este documento antes do fechamento.

| Integrante | Decisões e entregas principais | Artefatos e evidências | Revisão feita no grupo |
|---|---|---|---|
| **Pedro Soares** | Inventário completo das bases reais, dicionário de dados, 45 regras documentadas de limpeza, trava WAP (11 verificações) e reconciliação | [`docs/DECISOES-DE-LIMPEZA.md`](DECISOES-DE-LIMPEZA.md), [`src/pipeline/tratamento.py`](../src/pipeline/tratamento.py), [`src/pipeline/qualidade.py`](../src/pipeline/qualidade.py), [`docs/dicionario-de-dados.md`](dicionario-de-dados.md) | Revisou o pacote completo e conferiu as regras sobre a base real |
| **João Gonçalves** | Junção espacial por distância, casamento com shapefiles UTM (+155 EDLs), grade de calor 500 m, modelo DiD balanceado e conferências | [`src/pipeline/analise/`](../src/pipeline/analise/eficacia.py), [`tests/conferencia_manual_indices.py`](../tests/conferencia_manual_indices.py) | Revisou os cálculos, sensibilidades e tabelas do relatório |
| **Thor Hector** | Identidade visual claro/escuro, relatório Quarto em R (`ggplot2`), notebook Python, página estática Vega-Lite e visualização no Streamlit | [`reports/relatorio-eda.qmd`](../reports/relatorio-eda.qmd), [`notebooks/serie_ovitrampas.ipynb`](../notebooks/serie_ovitrampas.ipynb), [`web/`](../web/app_template.html) | Revisou títulos, escalas e legibilidade de todos os gráficos |
| **Pedro Lucas** | Racionalização das vistas, teste de leitura externo, auditoria de daltonismo e WCAG 2.2 (HTML e 30 telas Streamlit) e protocolo GEVACZ | [`docs/acessibilidade.md`](acessibilidade.md), [`tests/web/`](../tests/web/auditar_streamlit.js), [`docs/validacao/roteiro-teste-gevacz.md`](validacao/roteiro-teste-gevacz.md) | Revisou acessibilidade, limitações e roteiro de avaliação |
| **Eduardo Henrique** | Camada 1 ETL (Prefect + MongoDB + PySpark + Neon), extração das 4 APIs externas com SHA-256, Docker e guias de execução | [`src/etl/`](../src/etl/main.py), [`src/pipeline/extracao/externas.py`](../src/pipeline/extracao/externas.py), [`Dockerfile`](../Dockerfile), [`docs/COMO-EXECUTAR.md`](COMO-EXECUTAR.md) | Revisou reprodutibilidade, fallback sem Java e testes das APIs |
| **Alberto Ricardo** | App Streamlit com perfis (`bcrypt`), preparo via Neon, modo visitante seguro (LGPD), servidor FastMCP + Assistente IA (DeepSeek) e consolidação final | [`src/app/`](../src/app/miravec_app.py), [`src/mcp_server/`](../src/mcp_server/servidor.py), [`docs/racionalizacao.md`](racionalizacao.md), [`docs/REGISTRO-IA.md`](REGISTRO-IA.md) | Revisou segurança, PRs, CI/CD e fechamento completo da entrega |

---

## 17. Declaração de IA e reutilização

**Ferramentas utilizadas e período:** **Claude** (Anthropic — Claude.ai / Claude Code) e **Antigravity** (Google DeepMind) durante o ciclo de desenvolvimento de **20/10/2026 a 12/12/2026**, além da API da **DeepSeek** (`deepseek-v4.1-flash-1017`) integrada exclusivamente como motor de perguntas em linguagem natural (text-to-SQL somente leitura) no Assistente IA do app. Todo o histórico datado — **22 entradas** de trabalho com pedido, ferramenta, alterações e conferência — encontra-se em [`docs/REGISTRO-IA.md`](REGISTRO-IA.md).

**Finalidade e saída aproveitada:** estruturação e refatoração do pipeline (R → Python com ganho de ~3 min para ~13–20 s), implementação do ETL Prefect/PySpark, extração das APIs externas, app Streamlit multiperfil com modo visitante LGPD, servidor FastMCP, relatórios Quarto/HTML, auditorias automatizadas WCAG 2.2, suíte de 102 testes e compilação deste relatório final.

**Como o grupo verificou código, números e interpretações:**

1. **Conta manual independente** nas células brutas (`tests/conferencia_manual_indices.py`, 5/5 idênticos).
2. **Comparação arquivo por arquivo R × Python** e **Neon × planilhas** (`152.512 / 152.513` idênticas).
3. **Execução contínua de `pytest` no CI** (`102 passed, 3 skipped`) + teste `AppTest` da UI Streamlit.
4. **Auditoria dos títulos e conclusões:** 4 títulos do relatório Quarto e a sensibilidade do modelo DiD (28/11 → 29/11) foram corrigidos manualmente quando a conferência detectou interpretações imprecisas.
5. **Auditoria de acessibilidade (axe-core + Lighthouse + CIELAB)** sobre 10 telas HTML e 30 telas Streamlit.

**Dados enviados à IA e conformidade LGPD:** as planilhas privadas e o SQLite completo da GEVACZ **não** foram versionados no repositório público. Os prompts de código trabalharam com esquemas, amostras anonimizadas e testes unitários sintéticos; no app publicado, o Assistente IA consulta apenas uma cópia em memória sem coordenadas exatas, endereços ou anotações (`coluna_pessoal` e `auditoria_*` removidos).

**O que ainda não foi verificado externamente:** validação presencial em campo com profissional da GEVACZ (seção 12) e confirmação formal das regras pendentes (seção 3).

**Bibliotecas, bases e materiais reutilizados:** `pandas`, `numpy`, `scipy`, `shapely`, `pyproj`, `pyshp`, `openpyxl`, `xlrd`, `psycopg`, `pymongo`, `pyspark`, `prefect`, `streamlit`, `pydeck`, `altair`, `bcrypt`, `fastmcp`, `matplotlib`, `seaborn`, `pytest`, R (`dplyr`, `tidyr`, `ggplot2`, `readr`, `scales`, `patchwork`, `sf`), `axe-core`, `Lighthouse`, Vega/Vega-Lite; dados públicos do **InfoDengue** (Fiocruz/FGV), **Open-Meteo** (CC BY 4.0 / ERA5), **IBGE Censo 2022** e **INMET**; definições de indicadores da **Nota Técnica nº 3/2025 (Ministério da Saúde)** e material oficial da **PSA/GEVACZ (maio/2026)**.

---

## 18. Conferência da entrega

Este pacote pode ser lido e reproduzido integralmente sem apresentação oral:

| Evidência | Conteúdo exigido | Onde verificar | Situação |
|---|---|---|---|
| **E1 · Recorte e fluxo** | Estado atual real, 3 perfis + visitante, perguntas P1–P5, fluxo 4 camadas | Seções 1, 2 e 4; [`docs/arquitetura.md`](arquitetura.md) | **Pronto** |
| **E2 · Dados e qualidade** | Base real 2024–2026, dicionário, 11 regras WAP, 6 auditorias, Neon | Seções 5 e 6; [`docs/dicionario-de-dados.md`](dicionario-de-dados.md), [`docs/DECISOES-DE-LIMPEZA.md`](DECISOES-DE-LIMPEZA.md) | **Pronto** |
| **E3 · Cálculos** | Fichas I1–I8, conta manual 5/5, paridade R×Python, Neon×planilhas | Seção 7; [`tests/conferencia_manual_indices.py`](../tests/conferencia_manual_indices.py), [`tests/comparar_neon_planilhas.py`](../tests/comparar_neon_planilhas.py) | **Pronto** |
| **E4 · Produto e estados** | App Streamlit, Docker, modo visitante LGPD, MCP + DeepSeek, Quarto, HTML | Seções 10 e 15; [`src/app/`](../src/app/miravec_app.py), [`src/mcp_server/`](../src/mcp_server/servidor.py), [`reports/relatorio-eda.html`](../reports/relatorio-eda.html) | **Pronto** |
| **E5 · Racionalização** | Fichas V1–V7, 5 revisões de método/vista/LGPD, anexo A–E completo | Seções 8, 9 e Anexo A–E | **Pronto** |
| **E6 · Validação e autoria** | 102 testes no CI, sensibilidade, placebo, WCAG 2.2 (30 telas), IA e contribuições | Seções 11, 12, 13, 16 e 17; [`docs/REGISTRO-IA.md`](REGISTRO-IA.md), [`docs/acessibilidade.md`](acessibilidade.md) | **Pronto** *(validação presencial pendente de agenda GEVACZ)* |

---

## Anexo · Evidência da racionalização do produto

### A. Ponto de partida

- **Problema:** a GEVACZ não consegue saber em tempo hábil onde a infestação se concentra nem se as EDLs funcionam (atraso mediano de 15 dias na digitação, IPO saturado em ~98% e cadastro de EDLs fragmentado em 8 planilhas sem datas).
- **Recorte final demonstrável:** todo o município do Recife (8 DS), de 02/01/2024 a 15/07/2026, com **152.513 leituras**, **379 locais ativos de EDL** e integração automática a **4 APIs públicas**, acessível no app publicado sem expor dados residenciais (LGPD).

### B. Evolução do rascunho ao produto final

Na **AV1**, descartamos o rascunho inicial do SR1 (que abria por um mapa de cobertura e lista alfabética de bairros) em favor da consolidação do ciclo (V1–V3) e corrigimos o gráfico V2 que desenhava ausência de fichas como `0` ovos (comparação lado a lado incorporada na versão compilada [`reports/racionalizacao-final.pdf`](../reports/racionalizacao-final.pdf)).

No **produto final**, a mesma disciplina orientou a transição para a **arquitetura em 4 camadas** no app Streamlit:
1. O mapa voltou na página própria (**Mapa**), porém integrado ao fluxo completo com anéis de prioridade, grade de calor de 500 m, filtro de raio (`250 m ↔ 500 m`) e arredondamento de ~110 m no modo visitante;
2. A página **Visão geral** traz a evolução temporal contínua, a saturação do IPO e a latência de digitação por distrito;
3. As páginas **Onde instalar**, **Eficácia das EDLs**, **Contexto**, **Conferir na origem**, **Qualidade dos dados** e **Assistente IA** separam tarefa operacional de avaliação causal, respeitando o recorte de cada perfil no servidor.

### C. Matriz do raciocínio (V1 a V7)

| Elemento | Pergunta e decisão | Dado, indicador e cálculo | Escolha visual e motivo |
|---|---|---|---|
| **V1** | P2 · evolução do IDO vs. saturação do IPO | `indices_ciclo_ds`, `indices_mes`; soma ÷ soma | Linhas com ponto; eixo do IPO em 90–100% explicita saturação |
| **V2** | P1 · atraso entre coleta e digitação | `leituras` (2026); `mediana(dt_dig − dt_coleta)` | Barras/boxplot com linha em 15 dias; mediana resiste a outliers |
| **V3** | P3 · onde instalar e cobertura | `pontos_mapa`, `grade_calor` (≥3 armad.), `cobertura` | Mapa `pydeck` + anel grosso em prioridade + rampa laranja × azul EDL |
| **V4** | P3 · ranking de bairros | `prioridade_bairros`; pontos quentes sem EDL | Tabela e barras ordenadas do maior para o menor + dispersão multivariada |
| **V5** | P4 · eficácia das EDLs (DiD) | `eficacia_*` (painel balanceado, controle fixo >500 m) | Pontos e intervalos IC95% em torno de zero; placebo ao lado |
| **V6** | P5 · contexto climático/casos/IBGE | `contexto_*`, `clima_dia`; Spearman defasado e por 10k hab. | Séries semanais separadas por unidade e tabela per capita |
| **V7** | P1 · pendências e auditoria WAP | `pendencias_leituras`, `verificacoes`, `auditoria_*` | Tabelas recortadas com busca, histórico e formulário bidirecional |

### D. Alternativas descartadas e revisões com evidências

| Alternativa considerada | Por que foi descartada / revisada | Evidência verificada |
|---|---|---|
| **App estático único com senha em JS** | HTML estático expõe todos os dados no navegador; não protege dados por distrito nem LGPD | App migrado para **Streamlit** com `dados.recortar()` no servidor (`DECISOES`, item 39) |
| **Manter pipeline apenas em R** | Levava ~3 min e exigia ponte separada com ETL/app/MCP em Python | Reescrito em Python (**~13–20 s**) mantendo R no Quarto; paridade 100% checada (`item 41`) |
| **Publicar SQLite público no Git (`data/publico/`)** | Banco continha coordenadas exatas de imóveis com ovitrampa (risco LGPD) | Removido do Git; substituído por geração via Neon (`preparo.py`) + **Modo Visitante ~110 m** |
| **Contas de demonstração reais no Cloud** | Visitante anônimo podia criar usuários e gravar conferências na base da GEVACZ | Substituído por sessão somente leitura + cota IA compartilhada (`MIRAVEC_IA_LIMITE_VISITANTE`) |
| **Controle variável na sensibilidade do DiD** | Contaminava controle (397 → 1.401) e distorcia efeito a 250 m para `+6,9%` | Painel balanceado + controle fixo > 500 m (`−2,4%` a 250 m, `−7,2%` a 500 m) |

### E. Conclusão e limites

**O que o projeto final permite decidir com segurança:** (1) quais **288 leituras** precisam de conferência na origem e quais distritos atrasam mais de um ciclo na digitação; (2) por que o **IDO** deve substituir o IPO saturado nas decisões operacionais; (3) em quais bairros e células de 500 m alocar as próximas EDLs (**92 pontos quentes descobertos**, com **Boa Viagem** à frente com 23); e (4) que **ainda não há evidência estatística de redução do IDO pelas EDLs** (`−7,2%`, IC95% de `−15,8%` a `+3,0%`), apontando objetivamente as **175 datas de instalação** e os **17 locais sem coordenada** que a GEVACZ precisa completar para destravar a resposta causal definitiva.
