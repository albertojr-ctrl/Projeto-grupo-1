# MIRAVEC

Vigilância do *Aedes aegypti* no Recife, feita com a GEVACZ (Gerência de Vigilância Ambiental
e Controle de Zoonoses) da Prefeitura do Recife.

O MIRAVEC lê os dados que a GEVACZ já registra (do banco Neon, onde o ETL-GEVACZ grava as
leituras, ou das planilhas), cruza com dados públicos de casos, chuva e população, e responde
duas perguntas: **onde instalar as próximas estações disseminadoras de larvicida (EDLs)** e
**se as que já existem reduziram os ovos do mosquito**.

| Camada / Peça | O que é | Como abrir / rodar |
|---|---|---|
| **1. Ingestão Bronze → Silver (`src/etl/`)** | APIs públicas (**Open-Meteo** + **InfoDengue**) e CSVs da GEVACZ → **JSON + MongoDB Atlas (Bronze)** → **PySpark** → **SQLite + Neon PostgreSQL (Silver)**, orquestrado com **Prefect** | `python main.py --etl` (ou `python src/etl/main.py`) |
| **2. Pipeline Gold (`src/pipeline/` + `main.py`)** | Extrai do Neon (ou planilhas) + 4 APIs públicas, limpa, calcula índices, cobertura, DiD e grava com trava *Write-Audit-Publish* | `python main.py` |
| **3. App com login + Assistente IA (`src/app/` + `streamlit_app.py`)** | Painel Streamlit com 3 perfis (`gestor`, `gerente_ds`, `agente`), mapa acessível, contexto, pendências e **Assistente IA (DeepSeek)** | `streamlit run streamlit_app.py` ou `scripts/abrir_app.bat` |
| **4. Servidor MCP (`src/mcp_server/`)** | Servidor **FastMCP** (`@mcp.tool`) + **DeepSeek** (`deepseek-v4.1-flash-1017`) sobre o Neon ou `miravec.sqlite` em modo somente leitura | `python src/mcp_server/servidor.py` ou `fastmcp dev inspector src/mcp_server/servidor.py` |
| **Relatório Quarto & Página web** | EDA em R/ggplot2 (`reports/relatorio-eda.html`) e página única estática para apresentação (`data/processed/miravec_app.html`) | `quarto render reports/relatorio-eda.qmd` |

### Resumo das camadas do ETL (`src/etl/`)

| Camada | Arquivo | Responsabilidade |
|---|---|---|
| **Extract** | [`src/etl/extract.py`](src/etl/extract.py) | Extrai dados das APIs públicas (**Open-Meteo** e **InfoDengue**) e dos CSVs locais da GEVACZ |
| **Transform** | [`src/etl/transform.py`](src/etl/transform.py) | Lê a camada Bronze no MongoDB e converte cada série em DataFrames tipados com **PySpark** |
| **Load** | [`src/etl/load.py`](src/etl/load.py) | Grava os dados em **JSON**, **MongoDB Atlas** (Bronze), **SQLite** local e **Neon PostgreSQL** (Silver) |
| **Orquestração** | [`src/etl/main.py`](src/etl/main.py) / [`main.py`](main.py) | Encadeia todas as etapas com **Prefect** (`@flow`, `@task`, `exponential_backoff`, `.serve()` com `Cron`) |

> **Para rodar:** siga o [docs/COMO-EXECUTAR.md](docs/COMO-EXECUTAR.md). No Windows: dois cliques em
> `scripts/executar_windows.bat` (gera tudo) e depois em `scripts/abrir_app.bat`.
>
> **Para entender o código:** comece por [docs/README.md](docs/README.md), o mapa da
> documentação; o pipeline etapa por etapa está em [docs/pipeline.md](docs/pipeline.md).

---

## O problema e o que o MIRAVEC responde

A GEVACZ não consegue saber a tempo onde a infestação se concentra nem se as EDLs funcionam.
A problemática levantada na SR1 aponta três causas; o projeto ataca cada uma:

| Causa ou pergunta | Onde aparece | O que mostra (execução de 29/11/2026) |
|---|---|---|
| O dado chega atrasado | Relatório (gráfico 7); app (sem leitura no ciclo) | Mediana de 15 dias entre coleta e digitação: um ciclo inteiro |
| O IPO não diferencia áreas (98% das armadilhas têm ovos) | Relatório (gráficos 1 e 2); app (Visão geral, Mapa) | O IDO como indicador principal, por mês, bairro, armadilha e célula de 500 m |
| As bases de EDL estão espalhadas e sem data | Página web (Cadastro); app (Mapa) | 379 locais e 1.430 EDLs numa tabela só; 96% com coordenada, 54% com data de instalação |
| Onde instalar? | App (Mapa, Onde instalar, Minha área) | 84% das armadilhas têm EDL a até 500 m; 92 pontos de IDO alto estão descobertos; Boa Viagem lidera com 23 |
| As EDLs funcionaram? | Relatório (gráficos 3 e 6, placebo); página web (Eficácia) | Ainda não há evidência: −7,2% no IDO a 500 m (painel balanceado; IC95% de −15,8% a +3,0%) e efeito não cresce perto da estação |
| O IDO antecipa os casos? | App (Contexto) | Chuva 3 semanas antes (`r = 0,52`), IDO 4 semanas antes dos casos de dengue (`r = 0,41`) e cobertura per capita via IBGE Censo 2022 |
| Confiança no dado | Página web (Qualidade); app (Conferir na origem) | 11 correções com efeito medido, 11 verificações com trava Write-Audit-Publish completa, suíte `pytest` completa (pipeline, app e MCP), conta à mão, Neon conferido com as planilhas |

Base: 152.513 leituras de ovitrampa de 02/01/2024 a 15/07/2026 (2024 e 2025 nas planilhas
antigas por distrito, 2026 na planilha geral). O mapa e o ranking usam os últimos 90 dias de
coleta (17/04 a 15/07/2026).

## Como o dado anda

```mermaid
flowchart LR
  X["Planilhas da GEVACZ"] --> ETL["ETL-GEVACZ<br/>MongoDB → PySpark"]
  ETL --> N[("Neon Postgres")]
  C["Cadastro de EDL<br/>e shapefiles"] -- "extracao.neon carregar" --> N
  API["InfoDengue · Open-Meteo<br/>IBGE · INMET"] -- "extracao.externas" --> N
  N --> P1["1 Extração"]
  subgraph PY["python main.py"]
    P1 --> P2["2 Tratamento"] --> P3["3 Índices"] --> P4["4 Cobertura"]
    P4 --> P5["5 Mapa"] --> P6["6 Eficácia"] --> P7["7 Contexto"] --> P8["8 Carga"]
  end
  P8 --> DB[("miravec.sqlite")]
  DB --> APP["App com login + IA"]
  P8 --> CSV["CSV"] --> REL["Relatório Quarto (R)"]
  P8 --> WEB["Página web"]
```

As 8 etapas estão em `src/pipeline/`; todas as regras numéricas estão em
`src/pipeline/config.py`. Detalhe e efeito de cada regra: [docs/pipeline.md](docs/pipeline.md).

## Fontes externas

| Fonte | Para quê |
|---|---|
| **InfoDengue** (Fiocruz/FGV) | Casos de dengue, chikungunya e zika por semana no Recife |
| **Open-Meteo** (CC BY 4.0) | Chuva e temperatura diárias, histórico e previsão de 16 dias |
| **IBGE, Censo 2022** | População por bairro: armadilhas e EDLs por 10 mil habitantes |
| **INMET, estação A301** | Chuva medida no Recife, para conferir o Open-Meteo. A API pede `INMET_TOKEN`; sem ele a fonte fica de fora e não é citada no app |

`PYTHONPATH=src python -m pipeline.extracao.externas` baixa e guarda a resposta **bruta** com SHA-256; o
pipeline lê o que foi guardado, nunca a API, para o resultado ser reproduzível.

## Boas práticas de engenharia de dados

| Prática | Como aparece no projeto | Onde |
|---|---|---|
| Extração do banco | Com `--fonte neon` **todo** dado vem do Postgres do Neon: leituras do ETL-GEVACZ, cadastro de EDL e shapefiles da camada bruta, respostas das APIs. Só as colunas usadas; credencial fora do código | `src/pipeline/extracao/neon.py` |
| Sem troca silenciosa de fonte | Se o Neon foi escolhido e falha, o pipeline para com a causa | `src/pipeline/__main__.py` |
| Camada bruta no banco | Cadastro de EDL célula a célula, shapefiles com atributos em JSON e geometria em WKT, respostas das APIs em bytes, tudo com SHA-256; ida e volta conferidas antes de gravar | `src/pipeline/extracao/neon.py carregar`, `src/pipeline/extracao/externas.py` |
| Camadas e catálogo | Bruto (Neon) → tratado → analítico → controle; cada tabela com camada, grão, descrição e linhas | `catalogo.csv`, tabela `catalogo` |
| Uma função por regra | Cada regra de limpeza tem nome, guarda o valor original e tem item em `DECISOES-DE-LIMPEZA.md` | `src/pipeline/tratamento.py` |
| Parâmetros num lugar só | Raio, janelas, tolerâncias e limites | `src/pipeline/config.py` |
| Execução incremental | SHA-256 de cada entrada e do código; se nada mudou, avisa e para | `src/pipeline/carga.py` |
| Carga segura | Banco gravado numa cópia e trocado no fim; `execucoes` e `fontes` guardam o histórico | `data/processed/miravec.sqlite` |
| Auditoria valor a valor | Cada data, contagem, chave e coordenada alterada, com original, tratado e regra | `data/processed/auditoria/` |
| Validação a cada execução | 11 regras com trava Write-Audit-Publish: bloqueia publicação de `miravec.sqlite` e manifesto se alguma regra falhar | `src/pipeline/qualidade.py`, `src/pipeline/__main__.py` |
| Testes | 102 testes passando sem dados nem rede (60 do pipeline, 26 do app e 16 do MCP) + 3 condicionais (pipeline rodado / Postgres) | `tests/` |
| Conferência independente | IPO e IDO de 5 recortes recalculados à mão nas células; a versão em Python deu as mesmas tabelas que a antiga em R | `tests/conferencia_manual_indices.py`, item 41 |
| Fonte conferida contra a origem | Neon × planilhas, leitura a leitura | `tests/comparar_neon_planilhas.py` |
| Pendências devolvidas à origem | 288 leituras para a GEVACZ conferir, respondidas pelo agente no app | `pendencias_leituras`, `src/app/` |
| Robustez da análise | Placebo da eficácia e persistência dos pontos quentes (48% já eram quentes um ano antes, contra 25% ao acaso) | `src/pipeline/analise/eficacia.py`, `src/pipeline/analise/mapa.py` |
| Log | Tudo o que sai na tela | `logs/pipeline_<data>.log` |

## Limites desta versão

- **Raio de alcance da EDL:** 500 m é premissa a confirmar com a GEVACZ (a 250 m, a cobertura
  cai de 84% para 41%).
- **Eficácia:** as coletas de 2026 vão até 15/07; cada instalação tem seis semanas de
  acompanhamento depois da espera. Faltam as datas de instalação de 175 locais.
- **Histórico:** as armadilhas de 2024 e 2025 usam a coordenada do georreferenciamento de 2026;
  278 códigos que só existem nos anos antigos ficam sem coordenada.
- **Contexto:** correlação não é causa (chuva, ovos e casos sobem juntos na estação chuvosa); a
  chuva do Open-Meteo é a da cidade, não a do bairro.

## Roteiro da demonstração (5 minutos)

1. **Gestor, Visão geral:** "em jun/26 o IDO ficou 21% abaixo de jun/25; 92 pontos quentes
   sem EDL; 288 leituras para conferir na origem".
2. **Gestor, Mapa:** os pontos quentes sem EDL com anel claro; mova o alcance da EDL (de 500 para 250 m, a cobertura cai de 84% para 41%), filtre um distrito e troque para o mapa de calor.
3. **Gestor, Onde instalar:** "Boa Viagem lidera com 23"; baixe a lista.
4. **Gestor, Contexto:** o IDO semanal ao lado dos casos de dengue e da chuva; "o IDO antecipa
   os casos?" (a tabela de defasagem), com o aviso de que é associação.
5. **Gerente do DS VI:** o mesmo, só do seu distrito; sem Usuários no menu.
6. **Agente de Boa Viagem:** Minha área e Mapa do bairro; responda uma pendência.

No **relatório**: o IPO sem variação, a sazonalidade do IDO, a eficácia com o placebo. Para
explicar o pipeline: o diagrama acima e `docs/pipeline.md` ("as oito etapas em um slide").

---

## Como executar

**Passo a passo: [docs/COMO-EXECUTAR.md](docs/COMO-EXECUTAR.md).** Copie [`.env.example`](.env.example) para `.env.local` com suas credenciais locais (`.env.local` nunca vai para o GitHub):

```bash
pip install -r requirements.txt
# dados em data/raw/ (ver data/raw/README.md) ou o .env.local do Neon

python src/etl/main.py                                    # Camada 1 (opcional): CSV + Open-Meteo -> Mongo -> PySpark -> Neon
PYTHONPATH=src python -m pipeline.extracao.externas       # APIs externas: InfoDengue, Open-Meteo, IBGE, INMET
python main.py                                            # Camada 2: Neon (ou planilhas) -> SQLite Gold
streamlit run streamlit_app.py                            # Camada 3: Dashboard + Assistente IA
python src/mcp_server/servidor.py                         # Camada 4: Servidor MCP via stdio

python -m pytest -q                                       # suíte completa (pipeline, app e MCP)
python tests/conferencia_manual_indices.py                # IPO e IDO à mão
quarto render reports/relatorio-eda.qmd                   # relatório (R com dplyr, ggplot2, patchwork, sf)

# ou tudo via Docker (Python 3.12 + OpenJDK para PySpark, sem instalar localmente):
docker compose run --rm pipeline python -m pipeline.extracao.externas   # APIs externas (tela Contexto)
docker compose run --rm pipeline
docker compose up app                                     # http://localhost:8501
```

Todos os caminhos são relativos à raiz: um clone limpo roda sem ajuste.

**Entrar no app.** A tela de login tem o **modo visitante**: três botões, um por perspectiva
(gestor do Recife inteiro, gerente do DS VI, agente de Boa Viagem), que entram sem conta e sem
senha. Ele foi feito para ficar ligado no app publicado, para quem avalia o projeto:

- **só leitura:** não cria usuário e não grava nada no banco; as respostas em "Conferir na
  origem" ficam só na sessão e somem ao sair;
- **sem a página Usuários**, nem a saída do pipeline, nem o Neon no Assistente IA;
- **LGPD:** as armadilhas (que ficam em casas) aparecem no centro de um quadrado de ~110 m, sem
  o link do Google Maps; os exemplos de auditoria com coordenada original ficam ocultos; o
  Assistente IA consulta uma cópia em memória sem coordenadas, endereços nem auditoria;
- **cota única** de perguntas ao Assistente IA, somada entre todos os visitantes
  (`MIRAVEC_IA_LIMITE_VISITANTE`, padrão 20 por dia; `0` desliga o Assistente para visitantes).

Contas reais continuam pelo e-mail e senha (`python src/app/criar_usuarios.py --gestor ...`).
Para desligar o modo visitante: `MIRAVEC_DEMO=0`.

### Publicar no Streamlit Community Cloud

O banco do pipeline fica fora do git (LGPD), e o Cloud só enxerga o GitHub. Por isso, na
primeira visita (se faltar `data/processed/miravec.sqlite` e houver `DATABASE_URL`), o app gera
o SQLite localmente a partir do Neon (`src/app/preparo.py`) enquanto a pessoa faz login:

```bash
# 1. Na máquina local com data/raw/, suba todos os dados brutos e externos para o Neon:
PYTHONPATH=src python -m pipeline.extracao.neon carregar-tudo
PYTHONPATH=src python -m pipeline.extracao.externas --neon

# 2. Crie contas reais no Neon (ex.: gestor e avaliadores):
python src/app/criar_usuarios.py --gestor email@dominio "Nome"
```

Em **share.streamlit.io** (repositório `albertojr-ctrl/Projeto-grupo-1`, branch `main`, arquivo
`streamlit_app.py`, Python 3.12), adicione em **Settings → Secrets** `DATABASE_URL`,
`DATABASE_URL_UNPOOLED`, `DEEPSEEK_API_KEY`, `LLM_BASE_URL`, `MODELO`, `MIRAVEC_DEMO="1"`
(modo visitante ligado; `"0"` exige login com e-mail e senha), `MIRAVEC_IA_LIMITE_DIA="20"`
(cota diária de perguntas por conta) e `MIRAVEC_IA_LIMITE_VISITANTE="20"` (cota diária somada de
todos os visitantes; veja `docs/COMO-EXECUTAR.md`).

---

## Arquitetura em camadas

| Camada | Tecnologia | Responsabilidade | Entrada | Saída | Onde |
|---|---|---|---|---|---|
| 1 · Ingestão (Bronze → Silver) | Python / Prefect / MongoDB / PySpark | APIs públicas (**Open-Meteo** `chuva`, **InfoDengue** `casos_dengue`) e CSVs → JSON + MongoDB (bronze) → PySpark → SQLite + Neon (silver) | CSVs locais (`data/raw/etl/`) + Open-Meteo + InfoDengue | JSON, SQLite e `cadastro`, `monitoramento`, `chuva`, `casos_dengue` no Neon | `src/etl/` (`extract.py`, `transform.py`, `load.py`, `main.py`) |
| 2 · Preparação e análise (Gold) | Python / pandas / Shapely / NumPy | Limpeza, índices, cruzamento espacial, eficácia DiD, APIs externas, *Write-Audit-Publish* completo | Neon (ou `data/raw/`) + APIs | `miravec.sqlite` (37 tabelas) e CSVs | `src/pipeline/`, `main.py` |
| 3 · App com login + IA | Python / Streamlit / pydeck / Altair | Perfis, recorte no servidor, preparo automático via Neon, mapa, contexto, pendências, Assistente IA | `miravec.sqlite` + usuários no Neon | interface web | `src/app/`, `streamlit_app.py`, `docs/app.md` |
| 4 · Servidor MCP | Python / FastMCP / API da DeepSeek | Expõe ferramentas `@mcp.tool` em modo somente leitura + text-to-SQL | Neon (`NEON_LEITURA`) ou `miravec.sqlite` | respostas MCP (`stdio` / Inspector) | `src/mcp_server/`, `docs/mcp-agente.md` |
| EDA & Página estática | R (Quarto + ggplot2) / HTML + Vega-Lite | Relatório analítico e página única sem servidor | `data/processed/*.csv` | `reports/relatorio-eda.html`, `miravec_app.html` | `reports/`, `web/`, `notebooks/` |

## Backlog → evidência

| Épico | Situação | Evidência |
|---|---|---|
| Fundação técnica do repositório | feito | `data/raw`, `data/processed`, `src/pipeline`, `reports`; `.gitignore`; `requirements.txt` |
| Dicionário de dados do case | feito | `docs/dicionario-de-dados.md` (tipo, granularidade, unidade, tarefa por variável; fontes externas); `docs/inventario_edl.py` |
| Pipeline de preparação | feito, **em Python** (migrado de R/tidyverse para Python em 28/11/2026 com paridade verificada, item 41 de `DECISOES-DE-LIMPEZA.md`; R mantido no relatório Quarto) | `src/pipeline/`, `docs/pipeline.md`, `docs/DECISOES-DE-LIMPEZA.md`; IPO e IDO conferidos à mão |
| Análise exploratória e relatório Quarto | feito (em R) | `reports/relatorio-eda.qmd` e `.html` |
| Visualização exploratória em Python | feito | `notebooks/serie_ovitrampas.ipynb` |
| Página web de visualização | feito | `web/`, mapa em Vega-Lite validado no schema |
| Acessibilidade e rigor visual | feito | `docs/acessibilidade.md` |
| Validação com usuário real da GEVACZ | roteiro pronto; falta aplicar | `docs/validacao/roteiro-teste-gevacz.md` |

---

## Estrutura

```
.
├── .env.example             modelo de variáveis (Neon, MongoDB, DeepSeek)
├── main.py                  ponto de entrada do pipeline Gold (python main.py) e ETL (--etl)
├── streamlit_app.py         ponto de entrada do dashboard (streamlit run streamlit_app.py)
├── README.md                visão geral, arquitetura e execução
├── requirements.txt         pacotes de Python
├── pytest.ini               configuração do pytest (pythonpath = src .)
├── src/                     todo o código Python organizado em 4 camadas
│   ├── etl/                 Camada 1 — Bronze (JSON + MongoDB) -> PySpark -> Silver (SQLite + Neon)
│   │   ├── extract.py       CSVs locais (LGPD) + APIs Open-Meteo e InfoDengue
│   │   ├── transform.py     PySpark + fallback pandas + latitude_texto/longitude_texto + chuva/dengue
│   │   ├── load.py          gravação em JSON, MongoDB, SQLite e COPY no Neon
│   │   └── main.py          flow Prefect etl-ovitrampas
│   ├── pipeline/            Camada 2 — Silver/planilhas + 4 APIs -> Gold (SQLite/CSV)
│   │   ├── __main__.py      as 8 etapas, na ordem
│   │   ├── config.py        caminhos e regras numéricas
│   │   ├── util.py          chaves, coordenadas (7 formatos), datas, haversine
│   │   ├── extracao/        planilhas.py, neon.py (carregar / carregar-tudo), externas.py (APIs)
│   │   ├── tratamento.py    uma função por regra de limpeza
│   │   ├── analise/         indices.py, cobertura.py, mapa.py, eficacia.py, contexto.py
│   │   ├── qualidade.py     diagnóstico, 11 verificações, auditoria
│   │   ├── saidas.py        pontos do mapa do app, página web
│   │   └── carga.py         SHA-256, SQLite, catálogo
│   ├── app/                 Camada 3 — app com login e Assistente IA (Streamlit)
│   └── mcp_server/          Camada 4 — servidor MCP (FastMCP + BancoNeon/SQLite + AssistenteDeepSeek)
├── scripts/                 atalhos Windows (executar_windows.bat, abrir_app.bat)
├── web/                     modelos HTML da página e do mapa
├── reports/                 relatório Quarto (.qmd em R e .html)
├── notebooks/               notebook (matplotlib e seaborn)
├── tests/                   pipeline/ (fixtures das APIs), app/, mcp/, conferências, web/
├── docs/                    COMO-EXECUTAR, DECISOES-DE-LIMPEZA, arquitetura, pipeline, app, mcp-agente
├── data/raw/                planilhas da GEVACZ e respostas das APIs (não versionadas)
├── data/processed/          saída do pipeline (não versionada)
└── logs/                    um log por execução (não versionado)
```

## O que o pipeline produz

Em `data/processed/` (tudo também no `miravec.sqlite`):

| Arquivo | Conteúdo |
|---|---|
| `leituras_tidy.csv` | Uma linha por armadilha, ano e ciclo, de 2024 a 2026, com coordenada, origem e regras aplicadas |
| `cobertura_armadilhas.csv` | Distância até a EDL mais próxima e estado de cobertura |
| `pontos_edl.csv` | Cadastro de EDL unificado: coordenada (e de onde veio), data de instalação, ativa ou retirada |
| `indices_ciclo_ds.csv`, `indices_bairro.csv`, `indices_mes.csv` | IPO e IDO por ciclo e distrito, por bairro e por mês de coleta |
| `pontos_mapa.csv`, `grade_calor.csv` | O que o mapa do app desenha: faixa do IDO por armadilha e células de 500 m |
| `eficacia_*.csv`, `persistencia_pontos_quentes.csv` | Eficácia (coortes, sensibilidade, placebo, resumo) e persistência |
| `casos_semana.csv`, `clima_dia.csv`, `populacao_bairro.csv`, `contexto_*.csv` | Fontes externas tratadas e cruzadas com o IDO (quando baixadas) |
| `pendencias_leituras.csv`, `pendencias_edl.csv`, `pendencias_ovt_fora_do_recife.csv` | O que a GEVACZ precisa conferir ou completar |
| `auditoria/*.csv` | Valores alterados pelo tratamento, com original e regra |
| `catalogo.csv`, `manifesto_fontes.csv` | Catálogo das tabelas; SHA-256 das fontes da última execução boa |
| `miravec_app.html`, `mapa/` | Página web; GeoJSON (abrem no QGIS), ranking e mapa em Leaflet |

---

## Duas coisas que o código faz de propósito

**A série temporal usa a data de coleta, não o número do ciclo.** Os ciclos se sobrepõem (o
ciclo 1 de 2026 tem coletas de 26/01 a 25/03): agrupar por ciclo dá um gráfico enganoso.

**A cobertura tem três estados.** Coberta, descoberta e desconhecida: uma armadilha fora do
raio de toda EDL conhecida pode estar ao lado de uma estação que o mapa não enxerga. Chamá-la
de lacuna levaria a recomendar uma EDL onde já existe uma (itens 9 e 17 de
`DECISOES-DE-LIMPEZA.md`).

## Documentos

- [docs/racionalizacao.md](docs/racionalizacao.md) e [reports/racionalizacao-final.pdf](reports/racionalizacao-final.pdf): relatório completo de racionalização do Projeto Final (18 seções + Anexo A–E)
- [docs/README.md](docs/README.md): mapa da documentação e glossário
- [docs/mcp-agente.md](docs/mcp-agente.md): servidor MCP e Assistente IA no dashboard
- [docs/roteiro-slides-sr2.md](docs/roteiro-slides-sr2.md): roteiro técnico para apresentação da SR2 (Engenharia de Dados)
- [docs/DECISOES-DE-LIMPEZA.md](docs/DECISOES-DE-LIMPEZA.md): cada tratamento e por quê (itens numerados)
- [docs/REGISTRO-IA.md](docs/REGISTRO-IA.md): o que foi feito com IA, com qual ferramenta e como cada resultado foi conferido
- [docs/COMO-EXECUTAR.md](docs/COMO-EXECUTAR.md): passo a passo completo de execução
- `docs/dicionario-de-dados.md`, `docs/acessibilidade.md`, `docs/validacao/roteiro-teste-gevacz.md`
