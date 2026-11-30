# MIRAVEC

Vigilância do *Aedes aegypti* no Recife, feita com a GEVACZ (Gerência de Vigilância Ambiental
e Controle de Zoonoses) da Prefeitura do Recife.

O MIRAVEC lê os dados que a GEVACZ já registra (do banco Neon, onde o ETL-GEVACZ grava as
leituras, ou das planilhas), cruza com dados públicos de casos, chuva e população, e responde
duas perguntas: **onde instalar as próximas estações disseminadoras de larvicida (EDLs)** e
**se as que já existem reduziram os ovos do mosquito**.

| Peça | O que é | Como abrir |
|---|---|---|
| **App com login + Assistente IA** (o produto) | Cada pessoa da GEVACZ entra com e-mail e senha e vê só o seu trabalho: o **gestor** vê o Recife e administra os usuários; o **gerente de distrito**, o seu DS; o **agente de campo**, as armadilhas dos seus bairros. Inclui Mapa, mapa de calor, onde instalar, contexto, pendências e **Assistente IA** (text-to-SQL somente leitura) | `abrir_app.bat` ou `streamlit run app/miravec_app.py` |
| **Servidor MCP** | Servidor FastMCP (`@mcp.tool`) + OpenAI sobre o Neon ou `miravec.sqlite` em modo somente leitura | `python -m mcp_server.servidor` ou `fastmcp dev inspector mcp_server/servidor.py` |
| **Pipeline em Python** | Extrai, limpa, calcula, cruza e grava tudo com auditoria, em 8 etapas | `executar_windows.bat` ou `python -m pipeline` |
| **Relatório Quarto** | A análise exploratória escrita, com 7 gráficos em ggplot2 (o único código em R) | `reports/relatorio-eda.html` |
| **Página web** | Resultado numa página só, sem login, para apresentar | `data/processed/miravec_app.html` |

O dashboard em Power BI foi **arquivado em 28/11/2026** (`bi/ARQUIVADO.md`).

> **Para rodar:** siga o [COMO-EXECUTAR.md](COMO-EXECUTAR.md). No Windows: dois cliques em
> `executar_windows.bat` (gera tudo) e depois em `abrir_app.bat`.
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
| Confiança no dado | Página web (Qualidade); app (Conferir na origem) | 11 correções com efeito medido, 11 verificações com trava Write-Audit-Publish, 62 testes (50 do pipeline + 12 do app), conta à mão, Neon conferido com as planilhas |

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
  subgraph PY["python -m pipeline"]
    P1 --> P2["2 Tratamento"] --> P3["3 Índices"] --> P4["4 Cobertura"]
    P4 --> P5["5 Mapa"] --> P6["6 Eficácia"] --> P7["7 Contexto"] --> P8["8 Carga"]
  end
  P8 --> DB[("miravec.sqlite")]
  DB --> APP["App com login"]
  P8 --> CSV["CSV"] --> REL["Relatório Quarto (R)"]
  P8 --> WEB["Página web"]
```

As 8 etapas são 8 arquivos em `pipeline/`; todas as regras numéricas estão em
`pipeline/config.py`. Detalhe e efeito de cada regra: [docs/pipeline.md](docs/pipeline.md).

## Fontes externas

| Fonte | Para quê |
|---|---|
| **InfoDengue** (Fiocruz/FGV) | Casos de dengue, chikungunya e zika por semana no Recife |
| **Open-Meteo** (CC BY 4.0) | Chuva e temperatura diárias, histórico e previsão de 16 dias |
| **IBGE, Censo 2022** | População por bairro: armadilhas e EDLs por 10 mil habitantes |
| **INMET, estação A301** | Chuva medida no Recife, para conferir o Open-Meteo |

`python -m pipeline.extracao.externas` baixa e guarda a resposta **bruta** com SHA-256; o
pipeline lê o que foi guardado, nunca a API, para o resultado ser reproduzível.

## Boas práticas de engenharia de dados

| Prática | Como aparece no projeto | Onde |
|---|---|---|
| Extração do banco | Com `--fonte neon` **todo** dado vem do Postgres do Neon: leituras do ETL-GEVACZ, cadastro de EDL e shapefiles da camada bruta, respostas das APIs. Só as colunas usadas; credencial fora do código | `pipeline/extracao/neon.py` |
| Sem troca silenciosa de fonte | Se o Neon foi escolhido e falha, o pipeline para com a causa | `pipeline/__main__.py` |
| Camada bruta no banco | Cadastro de EDL célula a célula, shapefiles com atributos em JSON e geometria em WKT, respostas das APIs em bytes, tudo com SHA-256; ida e volta conferidas antes de gravar | `extracao/neon.py carregar`, `extracao/externas.py` |
| Camadas e catálogo | Bruto (Neon) → tratado → analítico → controle; cada tabela com camada, grão, descrição e linhas | `catalogo.csv`, tabela `catalogo` |
| Uma função por regra | Cada regra de limpeza tem nome, guarda o valor original e tem item em `DECISOES-DE-LIMPEZA.md` | `pipeline/tratamento.py` |
| Parâmetros num lugar só | Raio, janelas, tolerâncias e limites | `pipeline/config.py` |
| Execução incremental | SHA-256 de cada entrada e do código; se nada mudou, avisa e para | `pipeline/carga.py` |
| Carga segura | Banco gravado numa cópia e trocado no fim; `execucoes` e `fontes` guardam o histórico | `data/processed/miravec.sqlite` |
| Auditoria valor a valor | Cada data, contagem, chave e coordenada alterada, com original, tratado e regra | `data/processed/auditoria/` |
| Validação a cada execução | 11 regras com trava Write-Audit-Publish: bloqueia publicação de `miravec.sqlite` e manifesto se alguma regra falhar | `pipeline/qualidade.py`, `pipeline/__main__.py` |
| Testes | 50 do pipeline (regras, leitores das APIs com respostas de exemplo, ida e volta pelo banco) e 12 do app, sem dados nem rede | `tests/` |
| Conferência independente | IPO e IDO de 5 recortes recalculados à mão nas células; a versão em Python deu as mesmas tabelas que a antiga em R | `tests/conferencia_manual_indices.py`, item 41 |
| Fonte conferida contra a origem | Neon × planilhas, leitura a leitura | `tests/comparar_neon_planilhas.py` |
| Pendências devolvidas à origem | 288 leituras para a GEVACZ conferir, respondidas pelo agente no app | `pendencias_leituras`, `app/` |
| Robustez da análise | Placebo da eficácia e persistência dos pontos quentes (48% já eram quentes um ano antes, contra 25% ao acaso) | `pipeline/eficacia.py`, `pipeline/mapa.py` |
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
2. **Gestor, Mapa:** os pontos quentes sem EDL com contorno preto; troque para o mapa de calor.
3. **Gestor, Onde instalar:** "Boa Viagem lidera com 23"; baixe a lista.
4. **Gestor, Contexto:** o IDO semanal ao lado dos casos de dengue e da chuva; "o IDO antecipa
   os casos?" (a tabela de defasagem), com o aviso de que é associação.
5. **Gerente do DS VI:** o mesmo, só do seu distrito; sem Usuários no menu.
6. **Agente de Boa Viagem:** Minha área e Mapa do bairro; responda uma pendência.

No **relatório**: o IPO sem variação, a sazonalidade do IDO, a eficácia com o placebo. Para
explicar o pipeline: o diagrama acima e `docs/pipeline.md` ("as oito etapas em um slide").

---

## Como executar

**Passo a passo: [COMO-EXECUTAR.md](COMO-EXECUTAR.md).** Resumo, a partir da raiz:

```bash
pip install -r requirements.txt
# dados em data/raw/ (ver data/raw/README.md) ou o .env.local do Neon

python -m pipeline.extracao.externas       # casos, chuva, população (precisa de internet)
python -m pipeline                         # Neon se houver .env.local; senão, planilhas
python app/criar_usuarios.py --demo        # só na primeira vez
streamlit run app/miravec_app.py

python -m pytest -q                        # 62 testes
python tests/conferencia_manual_indices.py # IPO e IDO à mão
quarto render reports/relatorio-eda.qmd    # relatório (R com dplyr, ggplot2, patchwork, sf)
```

Todos os caminhos são relativos à raiz: um clone limpo roda sem ajuste.

---

## Arquitetura em camadas

| Camada | Tecnologia | Responsabilidade | Entrada | Saída | Onde |
|---|---|---|---|---|---|
| Extração | Python / PySpark (ETL-GEVACZ) | Planilhas → MongoDB (bronze) → Neon (silver) | planilhas da GEVACZ | `monitoramento`, `cadastro` no Neon | repositório do ETL; correção em `integracao/etl-gevacz/` |
| Preparação e análise | Python / pandas | Limpeza, índices, cruzamento espacial, eficácia, contexto, verificações | Neon (ou `data/raw/`) | `miravec.sqlite` e CSV em `data/processed/` | `pipeline/` |
| Análise exploratória | R / Quarto + ggplot2 | Relatório de EDA, 7 gráficos, pergunta, limitações | `data/processed/*.csv` | `reports/relatorio-eda.html` | `reports/` |
| Visualização exploratória | Python / matplotlib + seaborn | Série das ovitrampas, formato longo | `leituras_tidy.csv` | `reports/figuras_python/*.png` | `notebooks/` |
| App com login | Python / Streamlit + pydeck + Altair | Perfis, recorte no servidor, mapa, contexto, pendências | `miravec.sqlite` + usuários no Neon | o app | `app/`, `docs/app.md` |
| Página web | HTML + Vega-Lite | Resultado numa página, sem servidor | JSON embutido por `pipeline/saidas.py` | `miravec_app.html` | `web/` |
| Dashboard (arquivado) | Power BI / DAX | Arquivado em 28/11/2026 | — | — | `bi/ARQUIVADO.md` |

## Backlog → evidência

O status no Notion precisa ser atualizado pelo grupo.

| Épico | Situação | Evidência |
|---|---|---|
| Fundação técnica do repositório | feito | `data/raw`, `data/processed`, `pipeline`, `reports`; `.gitignore`; `requirements.txt`; `REGISTRO-IA.md` |
| Dicionário de dados do case | feito | `docs/dicionario-de-dados.md` (tipo, granularidade, unidade, tarefa por variável; fontes externas); `docs/inventario_edl.py` |
| Pipeline de preparação | feito, **em Python** (o backlog pede R e tidyverse; decisão do grupo em 28/11/2026, item 41; combinar com o professor) | `pipeline/`, `docs/pipeline.md`, `DECISOES-DE-LIMPEZA.md`; IPO e IDO conferidos à mão |
| Análise exploratória e relatório Quarto | feito (em R) | `reports/relatorio-eda.qmd` e `.html` |
| Visualização exploratória em Python | feito | `notebooks/serie_ovitrampas.ipynb` |
| Dashboard de BI | arquivado em 28/11/2026 (`bi/ARQUIVADO.md`) | o que existe fica como histórico |
| Página web de visualização | feito | `web/`, mapa em Vega-Lite validado no schema |
| Acessibilidade e rigor visual | feito | `docs/acessibilidade.md` |
| Validação com usuário real da GEVACZ | roteiro pronto; falta aplicar | `docs/validacao/roteiro-teste-gevacz.md` |

---

## Estrutura

```
.
├── COMO-EXECUTAR.md, README.md, CLAUDE.md, DECISOES-DE-LIMPEZA.md, REGISTRO-IA.md
├── executar_windows.bat     dois cliques: baixa as fontes externas, roda o pipeline, abre a página
├── abrir_app.bat            dois cliques: abre o app com login
├── requirements.txt         pacotes de Python
├── pipeline/                python -m pipeline
│   ├── __main__.py          as 8 etapas, na ordem
│   ├── config.py            caminhos e todas as regras numéricas
│   ├── util.py              chaves, coordenadas (7 formatos), datas, haversine
│   ├── extracao/            planilhas.py, neon.py (e carregador), externas.py (APIs)
│   ├── tratamento.py        uma função por regra de limpeza
│   ├── indices.py           IPO, IDO, tempo do processo
│   ├── cobertura.py         ovitrampa × EDL
│   ├── mapa.py              ponto quente, ranking, persistência, mapa de calor, GeoJSON
│   ├── eficacia.py          diferença em diferenças, raio, placebo
│   ├── contexto.py          casos, chuva e população ao lado do IDO
│   ├── qualidade.py         diagnóstico, 11 verificações, auditoria
│   ├── saidas.py            pontos do mapa do app, página web
│   └── carga.py             SHA-256, SQLite, catálogo
├── app/                     app com login e Assistente IA (Streamlit)
├── mcp_server/              servidor MCP (FastMCP + BancoNeon/BancoSQLite + AssistenteGPT)
├── web/                     modelos HTML da página e do mapa
├── reports/                 relatório Quarto (.qmd em R e .html)
├── notebooks/               notebook (matplotlib e seaborn)
├── tests/                   pipeline/ (com fixtures das APIs), app/, conferências, web/
├── docs/                    arquitetura, pipeline, app, dicionário, acessibilidade, roadmap
├── integracao/etl-gevacz/   correção do ETL para guardar o texto da coordenada
├── bi/                      Power BI (ARQUIVADO)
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

- [docs/README.md](docs/README.md): mapa da documentação e glossário
- [docs/mcp-agente.md](docs/mcp-agente.md): servidor MCP e Assistente IA no dashboard
- [docs/roteiro-slides-sr2.md](docs/roteiro-slides-sr2.md): roteiro técnico para apresentação da SR2 (Engenharia de Dados)
- `DECISOES-DE-LIMPEZA.md`: cada tratamento e por quê (45 itens)
- `REGISTRO-IA.md`: uso de IA no desenvolvimento e como foi conferido
- `docs/dicionario-de-dados.md`, `docs/acessibilidade.md`, `docs/validacao/roteiro-teste-gevacz.md`
