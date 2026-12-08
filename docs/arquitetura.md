# Arquitetura do MIRAVEC

Como as peças se ligam, de onde vem cada dado e para onde ele vai. Para rodar, veja
[COMO-EXECUTAR.md](COMO-EXECUTAR.md). Para o detalhe de cada etapa, [pipeline.md](pipeline.md),
[app.md](app.md) e [mcp-agente.md](mcp-agente.md).

---

## 1. O problema e as duas perguntas

A GEVACZ (Gerência de Vigilância Ambiental e Controle de Zoonoses do Recife) monitora o
*Aedes aegypti* com cerca de 3.000 **ovitrampas** (armadilhas de ovos) e instala **EDLs**
(estações disseminadoras de larvicida). Ela não consegue saber a tempo onde a infestação se
concentra nem se as EDLs funcionam, por três causas:

1. o dado chega um ciclo atrasado (mediana de 15 dias da coleta à digitação);
2. o índice oficial, o IPO (% de armadilhas positivas), fica entre 97% e 99% e não separa área
   nenhuma;
3. o cadastro de EDL está em oito planilhas, uma por distrito, e quase metade sem data de
   instalação.

O MIRAVEC responde duas perguntas com o dado que a GEVACZ já registra:

- **Onde instalar as próximas EDLs?** Onde há muito ovo (IDO alto) e nenhuma EDL por perto.
- **As EDLs instaladas funcionaram?** Diferença em diferenças, com teste placebo.

## 2. Visão geral

```mermaid
flowchart LR
  subgraph Origem["Planilhas da GEVACZ"]
    P1["Leituras de ovitrampa<br/>2024, 2025 (8 por ano) e 2026"]
    P2["Georreferenciamento<br/>das ovitrampas"]
    P3["Cadastro de EDL<br/>(8 abas) + shapefiles"]
  end
  subgraph ETL["Camada 1 — ETL (Prefect + PySpark)<br/>src/etl/"]
    M[("MongoDB Atlas<br/>bronze")]
    T["transform.py<br/>PySpark"]
  end
  subgraph Neon["Neon (Postgres na nuvem)"]
    S[("monitoramento<br/>cadastro")]
    B[("miravec_planilha_edl<br/>miravec_shapefiles")]
    U[("miravec_usuarios<br/>miravec_acessos<br/>miravec_conferencias")]
    X[("miravec_externas")]
  end
  subgraph APIs["Fontes públicas"]
    A1["InfoDengue · Open-Meteo<br/>IBGE · INMET A301"]
  end
  subgraph Pipeline["Pipeline em Python (src/pipeline/)"]
    R1["1 extração"] --> R2["2 tratamento"] --> R3["3 índices"] --> R4["4 cobertura"]
    R4 --> R5["5 mapa"] --> R6["6 eficácia"] --> R7["7 contexto"] --> R8["8 carga"]
  end
  P1 --> M
  P2 --> M
  M --> T --> S
  P3 -- "pipeline.extracao.neon carregar" --> B
  A1 -- "pipeline.extracao.externas" --> X
  S --> R1
  B --> R1
  X --> R1
  R8 --> DB[("data/processed/<br/>miravec.sqlite")]
  DB --> APP["App com login + IA<br/>src/app/ (Streamlit)"]
  DB --> MCP["Servidor MCP<br/>src/mcp_server/"]
  U <--> APP
  R8 --> REL["Relatório Quarto<br/>reports/"]
  R8 --> WEB["Página web<br/>miravec_app.html"]
```

| Peça | Linguagem | Onde está | O que faz |
|---|---|---|---|
| **ETL-GEVACZ** | Python, PySpark, Prefect | `src/etl/` (origem: `GabrielRicardoA/ETL-GEVACZ`) | Leva leituras, georreferenciamento e APIs para o MongoDB (bronze) e, tipados, para o Neon (silver) |
| **Carregador de cadastros** | Python | `src/pipeline/extracao/neon.py` (`carregar`) | Leva o que o ETL não carrega (cadastro de EDL e shapefiles) para o Neon, sem limpeza |
| **Extrator das fontes externas** | Python | `src/pipeline/extracao/externas.py` | Baixa InfoDengue, Open-Meteo, IBGE e INMET e guarda a resposta bruta, com SHA-256 |
| **Pipeline** | Python | `src/pipeline/` (`python main.py`) | Lê do Neon (ou das planilhas), limpa, calcula, cruza com as fontes externas e grava o resultado num SQLite, com auditoria |
| **App com login + IA** | Python, Streamlit | `src/app/`, `streamlit_app.py` | O produto: cada perfil (gestor, gerente de distrito, agente) entra e vê as tarefas do seu recorte |
| **Servidor MCP e Assistente IA** | Python, FastMCP, DeepSeek | `src/mcp_server/` | Expõe 5 ferramentas `@mcp.tool` em modo somente leitura e alimenta o Assistente IA no app |
| **Relatório** | R, Quarto | `reports/relatorio-eda.qmd` | A análise exploratória escrita, com 7 gráficos; lê os CSV do pipeline (único código em R) |
| **Notebook** | Python | `notebooks/` | Visualização exploratória da série |
| **Página web** | HTML, Vega-Lite | `web/app_template.html` | Página estática com o mapa; gerada pelo pipeline |

## 3. Camadas do dado

| Camada | Onde | Exemplos | Regra |
|---|---|---|---|
| **Bruto** | Neon | `monitoramento`, `cadastro` (do ETL); `miravec_planilha_edl`, `miravec_shapefiles` (do carregador); `miravec_externas` (respostas das APIs) | Como veio da origem; nada é corrigido |
| **Tratado** | SQLite | `leituras`, `armadilhas`, `pontos_edl`, `cobertura`, `casos_semana`, `clima_dia`, `populacao_bairro` | Uma linha por entidade, limpa, com chave padronizada |
| **Analítico** | SQLite | `indices_*`, `prioridade_bairros`, `pontos_mapa`, `grade_calor`, `eficacia_*`, `persistencia_pontos_quentes`, `contexto_*` | Indicadores e resultados prontos |
| **Controle** | SQLite | `auditoria_*`, `verificacoes`, `pendencias_leituras`, `execucoes`, `fontes`, `fontes_externas`, `catalogo` | Documentam o tratamento: o que mudou, por quê, de onde veio |
| **Operação** | Neon (ou SQLite local) | `miravec_usuarios`, `miravec_acessos`, `miravec_conferencias` | Escritas pelo app: contas, logins, respostas às pendências |

A lista completa, com grão e descrição, sai a cada execução em
`data/processed/catalogo.csv`. As colunas estão em `docs/dicionario-de-dados.md`.

## 4. Fontes: Neon ou planilhas

- `python main.py --fonte neon` lê **tudo** do banco; a pasta `data/raw` nem
  precisa existir. É o modo que atende o critério de Engenharia de Dados (extrair de banco,
  não de arquivo).
- `--fonte planilhas` lê `data/raw/` (modo sem internet).
- Sem opção: Neon se houver `DATABASE_URL` (no `.env.local`), senão planilhas.
- Com o Neon escolhido, qualquer falha **para** o pipeline; ele nunca troca de fonte sozinho.

As duas fontes dão o mesmo resultado (conferido arquivo a arquivo; as únicas diferenças são
duas leituras que o ETL grava errado).

## 5. Garantias que o projeto dá

| Garantia | Como | Onde |
|---|---|---|
| Nenhum número digitado à mão | Tudo é calculado a cada execução | `src/pipeline/__main__.py` |
| Só reprocessa o que mudou | SHA-256 de cada entrada (planilhas, Neon, APIs) e do código | `src/pipeline/carga.py` |
| Resultado reproduzível com dado externo | O pipeline lê a resposta guardada das APIs, nunca a API | `src/pipeline/extracao/externas.py` |
| Todo valor alterado tem rastro | Valor original, tratado e regra | `data/processed/auditoria/` |
| O resultado é verificado | 11 verificações a cada execução com trava *Write-Audit-Publish*: bloqueia publicação de `miravec.sqlite`, CSVs, mapa, página web e manifesto se alguma regra falhar | `src/pipeline/qualidade.py` |
| As regras estão testadas | 102 testes passando sem dados nem rede (60 do pipeline, 26 do app e 16 do MCP) + 3 condicionais | `tests/` |
| O cálculo é reproduzível por outra via | IPO e IDO recalculados à mão nas células das planilhas; a versão em Python deu as mesmas tabelas que a antiga em R | `tests/conferencia_manual_indices.py`, `DECISOES` item 41 |
| A análise resiste a teste | Placebo da eficácia; persistência dos pontos quentes | `src/pipeline/analise/eficacia.py`, `src/pipeline/analise/mapa.py` |
| O que é duvidoso volta à origem | 288 pendências com motivo, respondidas pelo app | `pendencias_leituras`, `src/app/` |
| Credencial fora do código | `.env.local`, fora do git | `.gitignore` |

## 6. Decisões que moldaram a arquitetura

Todas registradas, com o porquê, em `DECISOES-DE-LIMPEZA.md` (itens numerados). As principais:

| Decisão | Item |
|---|---|
| IDO (ovos por armadilha positiva) como indicador principal; IPO como contexto | 6 e dicionário, pergunta 1 |
| Série pela data de coleta, não pelo número do ciclo | 7, 21 |
| Junção ovitrampa × EDL por distância (não há chave comum); raio padrão 500 m; três estados de cobertura | 8, 9, 17 |
| Eficácia por diferença em diferenças, com defasagem de 28 dias | 22, 27 |
| Leituras de 2024 e 2025 das planilhas antigas; ano da coleta corrigido pelo ciclo (12.334 datas) | 23–26 |
| Leitura do Neon | 28, 29, 33 |
| Extração só do banco, sem troca silenciosa de fonte | 34 |
| Ordem das datas do processo; pendências devolvidas à origem | 35, 36 |
| Camadas e catálogo | 38 |
| App com login e perfis; recorte aplicado no servidor | 39 |
| Pipeline em Python, R só no relatório | 41 |
| Fontes externas lidas do bruto guardado; mapa de calor em grade de 500 m | 42, 43 |
