# Projeto-grupo-1
Projeto do grupo 1 da turma de Banco de dados e IA, Faculdade Cesar School unidade Brum.

---

# MIRAVEC

Vigilância do *Aedes aegypti* no Recife, feita com a GEVACZ (Gerência de
Vigilância Ambiental e Controle de Zoonoses) da Prefeitura do Recife.

O MIRAVEC lê os dados que a GEVACZ já registra (direto do banco Neon, onde o
ETL-GEVACZ grava as leituras, ou das planilhas) e responde duas
perguntas: **onde instalar as próximas estações disseminadoras de
larvicida (EDLs)** e **se as que já existem reduziram os ovos do
mosquito**. O resultado é um app com seis telas, gerado por um pipeline em
R que roda de novo com um comando.

> **Para rodar:** siga o [COMO-EXECUTAR.md](COMO-EXECUTAR.md). Resumo no Windows: descompacte
> o `miravec-completo.zip`; para só ver, abra `miravec_app.html`; para gerar tudo, dois cliques
> em `executar_windows.bat`; para o dashboard, dois cliques em `abrir_dashboard.bat`.

---

## Prévia do protótipo (21/11/2026)

### O problema e o que o protótipo responde

A GEVACZ não consegue saber a tempo onde a infestação se concentra nem se
as EDLs funcionam. A problemática levantada na SR1 aponta três causas; o
protótipo ataca cada uma:

| Causa | Tela | O que ela mostra hoje |
|---|---|---|
| O dado chega atrasado | **Painel** | Mediana de 15 dias entre coleta e digitação; 48% das leituras passam de um ciclo; DS V, VII e VIII são os mais lentos |
| O IPO não diferencia áreas (98% das armadilhas têm ovos) | **Painel** e **Mapa** | O IDO como indicador principal, por mês, bairro e armadilha |
| As bases de EDL estão espalhadas e sem data | **Cadastro de EDLs** | 379 locais e 1.430 EDLs numa tabela só; 96% com coordenada, 54% com data de instalação |
| Pergunta 1: onde instalar | **Mapa de cobertura** | 84% das armadilhas têm EDL a até 500 m; 92 pontos de IDO alto estão descobertos; Boa Viagem lidera com 23 |
| Pergunta 2: as EDLs funcionaram? | **Eficácia das EDLs** | Ainda não há evidência: −5,5% no IDO a 500 m, mas o intervalo inclui zero e o efeito não cresce perto da estação |
| Confiança no dado | **Qualidade dos dados** | O caminho do dado, as 11 correções com efeito medido, 11 verificações, 46 testes unitários, a conferência com Python e a conferência do Neon com as planilhas |

Os números são da execução de 20/11/2026, com 152.513 leituras de
ovitrampa de 02/01/2024 a 15/07/2026 (2024 e 2025 nas planilhas antigas por
distrito, 2026 na planilha geral). O período do Painel e do Mapa são os
últimos 90 dias de coleta (17/04 a 15/07/2026); o gráfico do IDO compara
cada mês com o mesmo mês dos anos anteriores.

### Como o dado chega ao app

```mermaid
flowchart LR
  X["Planilhas da GEVACZ"] --> ETL["ETL-GEVACZ<br/>MongoDB → PySpark"]
  ETL --> N[("Neon Postgres<br/>monitoramento, cadastro")]
  N --> Z["R/00 Extração do Neon"]
  A["Cadastro de EDL<br/>e shapefiles"] --> S
  Z --> S["SHA-256 das fontes<br/>nada mudou? para"]
  S --> B["R/01 Limpeza"]
  B --> C["R/utils Padronização<br/>chaves, coordenadas, datas"]
  C --> D["R/02 Índices<br/>IDO, IPO, atraso"]
  D --> E["R/03 Cobertura<br/>distância à EDL"]
  E --> F["R/04 Verificações"]
  F --> G["R/05 Mapa · R/06 Eficácia"]
  G --> H["R/07 App<br/>miravec_app.html"]
  G --> K["R/08 Carga<br/>SQLite, auditoria, log"]
  X -.-> P["referencia/python<br/>mesma lógica, escrita à parte"]
  X -.-> Q["tests/comparar_neon_planilhas.R<br/>Neon = planilhas?"]
  N -.-> Q
  P -.-> T["tests/comparar_py_r.R<br/>31 métricas"]
  H -.-> T
  U["tests/testthat<br/>46 testes unitários"] -.-> C
```

### Boas práticas de engenharia de dados

| Prática | Como aparece no projeto | Onde |
|---|---|---|
| Extração de banco na nuvem | Leituras e coordenadas lidas do Postgres do Neon, onde o ETL-GEVACZ grava a camada Silver; conexão direta, só as colunas usadas, credencial fora do código (`.env.local`) | `R/00_neon.R`, `testar_neon.R` |
| Fonte conferida contra a origem | O que vem do Neon é comparado leitura a leitura com as planilhas: 152.512 de 152.513 leituras e 2.658 de 2.658 coordenadas iguais | `tests/comparar_neon_planilhas.R` |
| Reprodutível com um comando | `Rscript executar_pipeline.R` refaz tudo, com caminhos relativos | `executar_pipeline.R`, `instalar_pacotes.R` |
| Dado bruto separado e intocado | Entrada em `data/raw/`, saída em `data/processed/`; nenhum dado da GEVACZ vai para o git | `.gitignore`, `data/raw/README.md` |
| Histórico | Lê as planilhas antigas de 2024 e 2025 (uma por distrito, uma aba por bairro, ciclos em colunas) e junta com 2026 no mesmo formato | `ler_leituras_historicas()` em `R/01_ingestao.R` |
| Execução incremental | SHA-256 de cada planilha, shapefile e arquivo de código; se nada mudou, o pipeline avisa e para (`--forcar` roda mesmo assim) | `impressao_digital()` em `R/08_carga.R` |
| Carga em banco | 18 tabelas num SQLite, trocadas dentro de uma transação, com índices; as tabelas `execucoes` e `fontes` guardam o histórico de cada carga | `data/processed/miravec.sqlite`, `gravar_banco()` |
| Auditoria valor a valor | Cada data, chave e coordenada que o tratamento mudou, com o valor original, o tratado e a regra | `data/processed/auditoria/*.csv` |
| Log de execução | Tudo o que sai na tela, com avisos e erros na hora em que aconteceram | `logs/pipeline_<data>.log` |
| Validação a cada execução | 11 regras conferidas toda vez (uma leitura por armadilha e ciclo, nenhuma data no futuro, coordenada no Recife...) | `verificar()` em `R/04_diagnostico.R` |
| Testes unitários | 46 verificações das regras de limpeza e de cálculo (coordenadas, datas, correção do ano, contagens, IDO, efeito) | `tests/testthat/`, `tests/rodar_testes.R` |
| Conferência independente | A mesma lógica reescrita em Python; 31 métricas comparadas, todas iguais, incluindo as 121.058 leituras de 2024 e 2025 uma a uma | `referencia/python/`, `tests/comparar_py_r.R` |
| Rastreabilidade | Cada leitura guarda o arquivo e a aba de origem; cada EDL, a origem da coordenada e a anotação original | coluna `fonte`, `pontos_edl.csv` |
| Decisões registradas | 30 decisões de limpeza, cada uma com o porquê e o efeito medido | `DECISOES-DE-LIMPEZA.md` |
| Parâmetros num lugar só | Raio da EDL, janelas da eficácia e do mapa são constantes nomeadas | `RAIO_PADRAO_M`, `JANELA_MAPA_DIAS`, `R/06_eficacia.R` |
| Diagnóstico visível | A aba **Qualidade dos dados** mostra ao usuário o que foi corrigido e o que falta | `R/07_app.R` |

### Boas práticas de visualização

| Prática | Exemplo na tela |
|---|---|
| O título diz a conclusão, não o nome do gráfico | "Em jun/26, o IDO ficou 21% abaixo de jun/25 (220 contra 279)" |
| Dado sazonal comparado com a mesma estação | O gráfico do IDO tem um traço por ano, de janeiro a dezembro: 2026 em azul, 2024 e 2025 em cinza |
| Resumo antes do detalhe | Cada tela abre com quatro números, depois o gráfico, depois a tabela |
| Cor com significado fixo | Azul é EDL e "dentro do esperado"; laranja é infestação e alerta. A rampa do IDO, quatro tons de laranja do claro ao escuro, foi validada para daltonismo nos dois temas |
| Valor escrito no gráfico, detalhe ao passar o mouse | Rótulos nas barras e no último ponto; o resto na dica flutuante |
| Dado incompleto aparece como incompleto | Mês incompleto com ponto vazado e linha tracejada; armadilha de cobertura desconhecida com contorno cinza |
| A incerteza aparece | Intervalo de 95% e teste com três raios na Eficácia |
| Telas ligadas | O nome de um bairro no Painel abre o Mapa já aproximado nele |
| Funciona para todos | Tema claro e escuro, celular (360 px) a monitor largo (1920 px), navegação por teclado; axe-core sem violações WCAG 2.2 AA e Lighthouse 100 nas seis telas (`docs/acessibilidade.md`) |
| A ideia central numa frase, no topo | "84% das ovitrampas já têm uma EDL a até 500 m, mas os dados ainda não mostram que as EDLs reduziram os ovos...", montada com os números do próprio arquivo |

### Limites desta versão

- **Raio de alcance da EDL:** 500 m é premissa a confirmar com a GEVACZ. A
  250 m, a cobertura cai de 84% para 41%; o mapa tem um controle para
  mostrar isso.
- **Eficácia:** as coletas de 2026 vão só até 15/07, então cada instalação
  tem só seis semanas de acompanhamento depois da espera. Faltam também as
  datas de instalação de 175 locais.
- **Histórico:** as armadilhas de 2024 e 2025 usam a coordenada do
  georreferenciamento de 2026, pelo mesmo código. 278 códigos que só
  aparecem nos anos antigos ficam sem coordenada.
- **Fonte:** leituras e coordenadas vêm do Neon; o cadastro de EDL e os
  shapefiles ainda vêm das planilhas, porque o ETL-GEVACZ não os carrega.
  Para o Neon ter todas as coordenadas, o ETL precisa da correção em
  `integracao/etl-gevacz/`.

### Roteiro da demonstração (5 minutos)

1. **Painel:** "o dado chega com 15 dias de atraso; DS V, VII e VIII
   passam de um ciclo". Troque o distrito no seletor.
2. **Mapa:** mostre Boa Viagem no ranking e mova o raio de 500 para
   250 m: a banca vê a premissa mudar o resultado.
3. **Eficácia:** leia o quadro de conclusão e aponte o gráfico dos três
   raios: "se fosse a EDL, a queda seria maior perto dela".
4. **Cadastro:** filtre "Ativas sem data de instalação": "é isto que
   pedimos à GEVACZ".
5. **Qualidade dos dados:** "nenhum número foi digitado à mão; o pipeline
   corrige, verifica e confere com uma segunda implementação".

---

## Como executar

**Passo a passo para quem nunca usou R: [COMO-EXECUTAR.md](COMO-EXECUTAR.md).**
No Windows, depois de instalar o R e colocar os dados em `data/raw/`,
basta dar dois cliques em `executar_windows.bat`.

Resumo para quem já usa R, a partir da raiz do repositório:

```bash
# 1. coloque as planilhas e as duas pastas de shapefile em data/raw/
#    (ver data/raw/README.md)

# 2. instale os pacotes que faltarem (pode repetir sem problema)
Rscript instalar_pacotes.R          # ou, versões idênticas: Rscript -e 'renv::restore()'
pip install -r requirements.txt     # Python: referência, notebook e conferências

# 3. (recomendado) ligue ao Neon: `neon deploy` cria o .env.local; confira com
Rscript testar_neon.R

# 4. gere tudo (lê do Neon se houver .env.local; senão, das planilhas)
Rscript executar_pipeline.R         # sem mudança nenhuma, avisa e para; --forcar roda mesmo assim

# 5. camadas de análise
python tests/conferencia_manual_indices.py                    # conta manual de amostra
quarto render reports/relatorio-eda.qmd                       # relatório Quarto (HTML)
jupyter nbconvert --to notebook --execute --inplace notebooks/serie_ovitrampas.ipynb

# 6. testes
Rscript tests/rodar_testes.R                                  # 46 testes unitários
cd tests/web && npm install && node validar_vegalite.js && node auditar_acessibilidade.js && cd ../..

# 7. (opcional) conferências com outras fontes
python referencia/python/constroi_base.py && python referencia/python/analise_cobertura.py \
  && python referencia/python/analise_eficacia.py
Rscript executar_pipeline.R --fonte planilhas --forcar && Rscript tests/comparar_py_r.R
Rscript tests/comparar_neon_planilhas.R
```

O produto sai em `data/processed/miravec_app.html`: abra no navegador. São
seis telas, nas abas do topo: **Painel**, **Mapa de cobertura**, **Distância e
ovos**, **Eficácia das EDLs**, **Cadastro de EDLs** e **Qualidade dos dados**.
A página precisa de
internet só para carregar o Vega-Lite do mapa; os dados vão embutidos.

Todos os caminhos do código são relativos à raiz do repositório. Não há
caminho absoluto em nenhum script: um clone limpo roda sem ajuste manual.

**Bibliotecas da página web, com versão travada** (mudar só junto com este
README e `web/app_template.html`):

| Biblioteca | Versão | Endereço |
|---|---|---|
| Vega | 5.30.0 | `https://cdn.jsdelivr.net/npm/vega@5.30.0/build/vega.min.js` |
| Vega-Lite | 5.21.0 | `https://cdn.jsdelivr.net/npm/vega-lite@5.21.0/build/vega-lite.min.js` |
| Vega-Embed | 6.26.0 | `https://cdn.jsdelivr.net/npm/vega-embed@6.26.0/build/vega-embed.min.js` |

A especificação do mapa é validada contra o schema oficial do Vega-Lite
5.21.0 por `tests/web/validar_vegalite.js` (resultado em
`tests/web/validacao_vegalite.txt`).

---

## Rodar em contêiner (reprodutibilidade)

O `renv.lock` declara **R 4.3.3**. Em uma máquina com outra versão, o
`renv::restore()` cai para compilação de fonte e falha onde não há compilador —
é o caso de Windows sem Rtools. O contêiner existe para isso: ele fixa a mesma
4.3.3 do lock, e aí o "clone limpo roda sem ajuste manual" vale em qualquer
máquina.

```bash
docker build -t miravec .
docker run --rm -v "$PWD/data:/app/data" miravec
```

As planilhas da GEVACZ não são versionadas (ver `data/raw/README.md`), então
entram pelo volume: coloque-as em `data/raw/` antes de rodar. A saída aparece em
`data/processed/` na máquina de quem rodou, inclusive o `miravec_app.html`.

Quem avalia sem ter as planilhas consegue construir a imagem e verificar o
ambiente, mas não executar o pipeline até o fim: o dado é da GEVACZ e a
liberação é dela.

---

## Publicar o app

O app é um arquivo HTML único, com os dados embutidos — não precisa de servidor,
banco nem contêiner para ser aberto. Para dar um endereço a quem vai validar,
basta servi-lo como arquivo estático:

```bash
cp data/processed/miravec_app.html docs/index.html
```

Com isso, GitHub Pages servindo a pasta `/docs` do `main` publica o app. Um
serviço de aplicação (Render e parecidos) também funciona, mas como **site
estático**: um *web service* para um arquivo HTML adiciona processo sem
adicionar nada, e no plano gratuito ainda hiberna, fazendo o primeiro visitante
esperar.

**Antes de publicar, confirme com a GEVACZ.** A tela Cadastro traz nome e
logradouro de 385 imóveis sob vigilância vetorial (`SAMU, Rua Dom Bosco, 687`, e
assim por diante). É dado operacional da gerência, e a decisão de deixá-lo numa
URL pública e indexável é dela, não do grupo.

---

## Arquitetura em camadas

O backlog define uma tecnologia por camada. Cada camada lê a saída da anterior,
nunca a planilha bruta, e o **ponto de passagem** entre elas é um arquivo com
formato fixo.

| Camada | Tecnologia | Responsabilidade | Entrada (ponto de passagem) | Saída | Onde |
|---|---|---|---|---|---|
| Extração | Python / PySpark (ETL-GEVACZ) | Planilhas → MongoDB (bronze) → Neon (silver) | planilhas da GEVACZ | tabelas `monitoramento` e `cadastro` no Neon | repositório do ETL; correção em `integracao/etl-gevacz/` |
| Preparação | R / tidyverse | Limpeza, índices, cruzamento espacial, eficácia, verificações | Neon (ou `data/raw/`) | `data/processed/leituras_tidy.csv` (tidy, longo) e demais tabelas; `miravec.sqlite` | `R/`, `executar_pipeline.R` |
| Análise exploratória | R / Quarto + ggplot2 | Relatório de EDA, 7 gráficos, pergunta, limitações | `data/processed/*.csv` | `reports/relatorio-eda.html` | `reports/` |
| Visualização exploratória | Python / matplotlib + seaborn | Série das ovitrampas, formato longo, conferência de observações | `data/processed/leituras_tidy.csv` | `reports/figuras_python/*.png` | `notebooks/` |
| Dashboard | Power BI (PBIP: TMDL + PBIR) / DAX | Modelo estrela, 77 medidas explícitas, 13 páginas com uma mensagem cada (todas as visualizações do relatório, do notebook e do app, inclusive o cadastro de EDL e a qualidade do dado), IBCS | `data/processed/bi/*.csv` | `bi/MIRAVEC.pbip` (abre no Power BI Desktop) | `bi/`, gerado por `bi/gerar_pbip.py` |
| Entrega web | Vega-Lite (mapa) + HTML/SVG | As seis telas do app | JSON embutido pelo `R/07_app.R` | `data/processed/miravec_app.html` | `web/`, `R/07_app.R` |

---

## Backlog → evidência

Onde cada épico do backlog do Notion está atendido. O status no Notion ainda
mostra "Not Started" e precisa ser atualizado pelo grupo.

| Épico | Situação | Evidência |
|---|---|---|
| Fundação técnica do repositório | feito | pastas `data/raw`, `data/processed`, `R`, `reports`; `.gitignore`; `renv.lock`; `REGISTRO-IA.md`; teste de clone limpo com o zip |
| Dicionário de dados do case | feito | `docs/dicionario-de-dados.md` (tipo, granularidade, unidade, tarefa por variável; os 8 distritos comparados; anomalias com exemplo; chave de junção); `docs/inventario_edl.R` |
| Pipeline de preparação em R e tidyverse | feito | `R/`, `executar_pipeline.R`, `DECISOES-DE-LIMPEZA.md`; IPO e IDO conferidos à mão em 5 recortes (`tests/conferencia_manual_indices.py`) |
| Análise exploratória e relatório Quarto | feito | `reports/relatorio-eda.qmd` e `.html`: pergunta declarada, 7 gráficos em ggplot2 (1 multivariado), ficha de tarefa, marca e canal por gráfico, limitações, verificação da IA |
| Visualização exploratória em Python | feito | `notebooks/serie_ovitrampas.ipynb`: formato longo declarado e verificado, só interface orientada a objeto, conferência de observações |
| Dashboard de BI | projeto pronto; falta abrir e conferir no Power BI Desktop | `bi/MIRAVEC.pbip` com modelo em TMDL (10 tabelas, 6 relações, calendário marcado, 77 medidas com DIVIDE e inteligência temporal) e 13 páginas em PBIR, uma por visualização do projeto (títulos dinâmicos, cores IBCS adaptadas, interações justificadas); JSON validado no schema oficial (`tests/web/validacao_pbir.txt`); `bi/GUIA-POWERBI.md` com valores de conferência |
| Página web de visualização | feito | mapa em Vega-Lite validado no schema; CDN travado (acima); 360 a 1920 px; ideia central no topo; interações justificadas (abaixo) |
| Acessibilidade e rigor visual | feito | `docs/acessibilidade.md`: paleta, simulação de daltonismo, contraste medido, redundância, Cleveland-McGill, teclado; `docs/acessibilidade/` com axe e Lighthouse |
| Validação com usuário real da GEVACZ | roteiro pronto; falta aplicar | `docs/validacao/roteiro-teste-gevacz.md` (teste de 5 segundos, área prioritária, fichas, achados → correções) |
| Documentação e instrumentos de imersão | fora do repositório | CSD, mapa de empatia, personas, SWOT, Google Sites e validação com o prof. Victor ficam com o grupo |

### Interações do app e o que cada uma acrescenta

| Interação | O que responde que o gráfico estático não responde |
|---|---|
| Seletor de distrito (Painel e Mapa) | Cada gerente de DS vê o próprio território, com os números e o título recalculados |
| Controle do raio de alcance (Mapa) | Mostra quanto a resposta depende da premissa de 500 m: a 250 m a cobertura cai de 84% para 41% |
| Camadas e "Só pontos quentes" (Mapa) | Tira o excesso de pontos para ver só onde instalar |
| Ranking "Onde instalar primeiro" (Mapa) | Um toque aproxima o mapa no bairro: passa de "qual bairro" para "onde dentro dele" |
| Nome do bairro no Painel | Abre o Mapa já aproximado no bairro |
| Dica ao passar o mouse | Mostra a base de cada número (positivas e examinadas, distância à EDL mais próxima) |
| Filtros do Cadastro | Lista o que a GEVACZ precisa completar (por exemplo, ativas sem data de instalação) |

---

## Estrutura

```
.
├── COMO-EXECUTAR.md         guia passo a passo
├── executar_windows.bat     dois cliques no Windows: gera e abre o app
├── abrir_dashboard.bat      dois cliques no Windows: abre o dashboard no Power BI
├── instalar_pacotes.R       instala os pacotes de R que faltarem
├── requirements.txt         pacotes de Python
├── renv.lock                versões exatas dos pacotes de R (setup_renv.R gera)
├── executar_pipeline.R      ponto de entrada (--fonte neon|planilhas, --forcar)
├── testar_neon.R            confere a ligação com o banco Neon
├── R/
│   ├── utils.R              funções de apoio e regras de coordenada
│   ├── 00_neon.R            extração do banco Neon (Postgres)
│   ├── 01_ingestao.R        leitura das bases (2024 a 2026, georreferenciamento, EDL)
│   ├── 02_indices.R         IPO, IDO e latência do processo
│   ├── 03_cobertura.R       cruzamento espacial ovitrampa × EDL
│   ├── 04_diagnostico.R     relatório de qualidade e verificações
│   ├── 05_mapa.R            camadas GeoJSON do mapa
│   ├── 06_eficacia.R        as EDLs funcionaram? (diferença-em-diferenças)
│   ├── 07_app.R             app MIRAVEC: as seis telas
│   ├── 08_carga.R           SHA-256 das fontes, auditoria e banco SQLite
│   └── 09_bi.R              modelo estrela para o Power BI
├── web/app_template.html    app (HTML + Vega-Lite); o pipeline injeta os dados
├── reports/                 relatório Quarto (.qmd e .html) e figuras do notebook
├── notebooks/               notebook Python (matplotlib e seaborn)
├── bi/                      projeto do Power BI (MIRAVEC.pbip), medidas DAX e guia
├── docs/                    dicionário de dados, acessibilidade, roteiro de validação
├── integracao/etl-gevacz/   correção do ETL para guardar o texto da coordenada
├── data/
│   ├── raw/                 planilhas da GEVACZ (não versionadas)
│   └── processed/           saída do pipeline (não versionada)
├── logs/                    um log por execução (não versionado)
├── referencia/python/       implementação de referência em Python
├── tests/
│   ├── testthat/            testes unitários (rodar_testes.R)
│   ├── conferencia_manual_indices.py  IPO e IDO contra conta manual
│   ├── comparar_py_r.R      R contra a referência em Python
│   ├── comparar_neon_planilhas.R      Neon contra as planilhas
│   └── web/                 schema do Vega-Lite, axe e Lighthouse
├── REGISTRO-IA.md           registro de uso de IA
└── DECISOES-DE-LIMPEZA.md   cada tratamento e sua justificativa
```

---

## O que o pipeline produz

Em `data/processed/`:

| Arquivo | Conteúdo |
|---|---|
| `leituras_tidy.csv` | Uma linha por armadilha, ano e ciclo, de 2024 a 2026, com coordenada, arquivo de origem e a regra aplicada à data |
| `miravec.sqlite` | Todas as tabelas abaixo num banco só, mais `execucoes`, `fontes` e as tabelas de auditoria |
| `auditoria/*.csv` | Valores alterados pelo tratamento: `datas_coleta`, `contagens_ovos`, `chaves_ovt`, `coordenadas_ovt`, `edl` |
| `manifesto_fontes.csv` | SHA-256 de cada fonte e arquivo de código na última execução bem sucedida |
| `cobertura_armadilhas.csv` | Distância até a EDL mais próxima e estado de cobertura |
| `pontos_edl.csv` | Cadastro de EDL: um local por linha, com coordenada, origem da coordenada, data de instalação e situação (ativa ou retirada) |
| `pendencias_edl.csv` | Locais de EDL sem coordenada ou sem data de instalação, para a GEVACZ completar |
| `pendencias_ovt_fora_do_recife.csv` | Armadilhas com coordenada fora do município |
| `indices_ciclo_ds.csv` | IPO e IDO por ano, ciclo e distrito |
| `indices_bairro.csv` | IPO e IDO por bairro |
| `indices_mes.csv` | Série mensal pela data real de coleta |
| `confiabilidade_ds.csv` | Quanto do parque de EDLs está visível em cada distrito |
| `bi/*.csv` | Modelo estrela do Power BI: `fato_leituras`, `dim_calendario`, `dim_armadilha`, `dim_distrito`, `dim_edl`, e as tabelas soltas `pontos_mapa`, `eficacia_coortes` e `eficacia_sensibilidade` |
| `inventario_edl_distritos.csv` | Comparação das bases de EDL dos oito distritos (`docs/inventario_edl.R`) |
| `conferencia_*.csv` | Resultados das conferências: manual, Python, Neon e observações do notebook |

Em `data/processed/mapa/`:

| Arquivo | Conteúdo |
|---|---|
| `mapa_cobertura.html` | Versão anterior do mapa, numa página só, em Leaflet; o mapa oficial é o do app, em Vega-Lite |
| `ovt.geojson` | Armadilhas da janela, com IDO, distância à EDL e prioridade |
| `edl.geojson` | Locais com EDL ativa |
| `bairros.geojson` | Polígonos dos bairros, com o distrito |
| `prioridade_bairros.csv` | Bairros ordenados pelo número de pontos quentes descobertos |

Os GeoJSON abrem direto no QGIS.

---

## Duas coisas que o código faz de propósito

**A série temporal usa a data de coleta, não o número do ciclo.** Os ciclos
se sobrepõem muito no tempo: o ciclo 1 tem coletas de 26/01 a 25/03 e o
ciclo 4 de 10/03 a 20/05. Agrupar por ciclo e apresentar o resultado como
série temporal produz um gráfico enganoso.

**A cobertura tem três estados, não dois.** Coberta, descoberta e
desconhecida. Uma armadilha fora do raio de toda EDL conhecida pode estar
ao lado de uma estação que o mapa não enxerga. Chamá-la de lacuna levaria a
recomendar a instalação de uma EDL onde já existe uma. Com as coordenadas
completadas pelo shapefile, restam 38 EDLs ocultas, de bairro conhecido, e
o estado desconhecido passou a ser decidido por bairro (itens 16 e 17 de
`DECISOES-DE-LIMPEZA.md`).

---

## O mapa de cobertura

Ponto quente é a armadilha no quartil mais alto do IDO nas coletas dos
últimos 90 dias. Ele é **prioridade** quando está fora do raio de toda EDL
e o bairro não tem EDL sem coordenada. O ranking ordena os bairros pelo
número desses pontos.

Na execução de referência (coletas de 17/04 a 15/07/2026, raio de 500 m):
84% das armadilhas estão cobertas, 92 pontos quentes estão descobertos, e
Boa Viagem lidera com 23, seguida de Várzea (10) e Afogados (7).

O raio é o ponto mais sensível do resultado: a 250 m, a cobertura cai para
41%. Por isso a página tem um controle deslizante, e o item 8 de
`DECISOES-DE-LIMPEZA.md` registra a pergunta para a GEVACZ.

---

## A eficácia das EDLs

`R/06_eficacia.R` compara, para cada data de instalação, a variação do IDO
perto das novas estações com a variação nas áreas sem estação, no mesmo
período. A razão desconta a sazonalidade.

Resultado atual, com as bases de 2024 a 2026: inconclusivo. São 18 datas
de instalação e 535 armadilhas tratadas. A 500 m, o IDO cai 5,5% (intervalo
de −14,8% a +5,1%), mas o efeito não cresce perto da estação (a 250 m,
+6,9%). Antes de entrar o histórico eram 9 datas e −13,2%: as instalações de
novembro de 2025 a janeiro de 2026 ganharam o período "antes" e puxaram o
efeito para perto de zero. Os itens 22 e 27 de `DECISOES-DE-LIMPEZA.md`
detalham o desenho e o que a GEVACZ precisa fornecer.

Saídas: `eficacia_resumo.csv`, `eficacia_coortes.csv`,
`eficacia_sensibilidade.csv` e `eficacia_grupos.csv`.

---

## A pasta referencia/python

Opcional. O pipeline em R não depende dela. São os scripts que perfilaram
as bases antes de o pipeline existir, mantidos como implementação de
referência: `tests/comparar_py_r.R` confere a saída do R contra a deles,
em trinta e uma métricas. Esse método já encontrou seis defeitos que falhavam em
silêncio. Veja `referencia/python/README.md`.

---

## Documentos relacionados

- `DECISOES-DE-LIMPEZA.md` — cada tratamento aplicado e por quê
- `REGISTRO-IA.md` — uso de IA no desenvolvimento
- `docs/dicionario-de-dados.md` — cada variável das bases, com tipo, granularidade e tarefa
- `docs/acessibilidade.md` — paleta, contraste, daltonismo, teclado e auditorias
- `docs/validacao/roteiro-teste-gevacz.md` — teste com usuário da GEVACZ
- `reports/relatorio-eda.html` — relatório de análise exploratória
- `bi/GUIA-POWERBI.md` — como abrir o projeto do Power BI (`bi/MIRAVEC.pbip`) e conferir os números
