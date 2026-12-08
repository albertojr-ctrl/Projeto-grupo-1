# O pipeline, etapa por etapa

Um pacote Python, `src/pipeline/` (executado da raiz via `python main.py`), com um arquivo
por etapa. Cada arquivo começa com um texto que diz o que a etapa faz e por quê; cada regra
de tratamento é uma função com o nome da regra. O porquê de cada regra está em
`DECISOES-DE-LIMPEZA.md` (citado como "item N").

```bash
python main.py                                          # Neon se houver .env.local; senão, planilhas
python main.py --fonte neon                             # tudo do banco; se o banco falhar, PARA
python main.py --fonte planilhas                        # tudo de data/raw/ (sem internet)
python main.py --forcar                                 # roda mesmo que nada tenha mudado
python main.py --sem-externas                           # sem InfoDengue, Open-Meteo, IBGE e INMET

PYTHONPATH=src python -m pipeline.extracao.externas     # baixa as fontes externas (precisa de internet)
PYTHONPATH=src python -m pipeline.extracao.neon testar  # confere a ligação com o Neon
PYTHONPATH=src python -m pipeline.extracao.neon carregar # leva cadastro de EDL e shapefiles ao Neon
PYTHONPATH=src python -m pipeline.extracao.neon carregar-tudo  # leva também ovitrampas e histórico
```

Tempo: cerca de 20 segundos (o pipeline em R levava uns 3 minutos). Cada execução grava
`logs/pipeline_<data>.log` com tudo o que aparece na tela.

---

## As oito etapas, para explicar em um slide

```
 1 Extração    Neon (ou planilhas) + respostas guardadas das APIs      extracao/
 2 Tratamento  chaves, coordenadas, datas, contagens, cadastro de EDL  tratamento.py
 3 Índices     IPO, IDO e tempo do processo                            analise/indices.py
 4 Cobertura   distância de cada armadilha à EDL mais próxima          analise/cobertura.py
 5 Mapa        pontos quentes, onde instalar, persistência, calor      analise/mapa.py
 6 Eficácia    diferença em diferenças, raio e placebo                 analise/eficacia.py
 7 Contexto    casos, chuva e população ao lado do IDO                 analise/contexto.py
 8 Carga       verificações, auditoria, SQLite, CSV, página, manifesto qualidade.py, carga.py, saidas.py
```

Todas as regras numéricas (raio de 500 m, janela de 90 dias, tolerância de 60 dias...) estão em
**`src/pipeline/config.py`**, num lugar só. Mudar um número ali muda o resultado: registre o motivo.

## Arquivos (`src/pipeline/`)

| Arquivo | Papel | Funções principais |
|---|---|---|
| `__main__.py` | Orquestra as 8 etapas e o log | `main` |
| `config.py` | Caminhos e todas as regras numéricas | — |
| `util.py` | Regras pequenas usadas por todos | `normalizar_id_ovt`, `ler_coordenada` (7 formatos), `ler_par_flex`, `como_data`, `ler_data_instalacao`, `chave_bairro`, `distancia_m` (haversine) |
| `extracao/planilhas.py` | Lê `data/raw/` | `ler_leituras_2026`, `ler_leituras_historicas`, `ler_georreferencia`, `ler_abas_edl`, `ler_camadas` |
| `extracao/neon.py` | Lê o Neon; carrega cadastros no Neon | `extrair`, `extrair_cadastros`, `carregar_cadastros`, `testar` |
| `extracao/externas.py` | Baixa e lê InfoDengue, Open-Meteo, IBGE, INMET | `baixar`, `carregar`, `ler_infodengue`, `ler_openmeteo`, `ler_ibge_bairros`, `ler_inmet_json`, `ler_inmet_csv` |
| `tratamento.py` | Uma função por regra de limpeza | `corrigir_ano_coleta`, `remover_duplicadas`, `limpar_contagens`, `validar_datas_processo`, `preparar_geo`, `preparar_edl`, `completar_coord_shapefile`, `pendencias_leituras` |
| `analise/indices.py` | IPO, IDO e atraso | `calcular_indices`, `serie_mensal`, `resumir_latencia` |
| `analise/cobertura.py` | Ovitrampa × EDL | `calcular_cobertura`, `bairros_com_edl_oculta`, `confiabilidade_por_ds` |
| `analise/mapa.py` | Ponto quente, ranking, persistência, calor, GeoJSON | `armadilhas_no_periodo`, `prioridade_bairros`, `persistencia`, `fora_do_recife`, `grade_calor`, `gerar_mapa` |
| `analise/eficacia.py` | As EDLs funcionaram? | `grupos`, `somas_por_coorte`, `efeito_por_coorte`, `efeito_geral`, `bootstrap`, `analisar` |
| `analise/contexto.py` | Dados externos ao lado do IDO | `serie_semanal`, `defasagens`, `por_bairro` |
| `qualidade.py` | Diagnóstico, 11 verificações, auditoria | `diagnosticar_*`, `verificar`, `auditoria` |
| `saidas.py` | Pontos do mapa do app e página web | `pontos_mapa`, `gerar_pagina` |
| `carga.py` | SHA-256, SQLite, catálogo | `impressao_digital`, `nada_mudou`, `gravar_banco`, `catalogo` |

---

## Etapa 1. Extração

**Fonte.** Com `--fonte neon` (ou sem opção e com `DATABASE_URL` no `.env.local`), tudo vem do
banco: leituras e coordenadas gravadas pelo ETL-GEVACZ (`monitoramento`, `cadastro`) e o
cadastro de EDL e os shapefiles gravados pelo carregador (`miravec_planilha_edl`,
`miravec_shapefiles`). Se o banco falhar, o pipeline **para**: nunca troca de fonte sozinho.
Com `--fonte planilhas`, tudo vem de `data/raw/`.

**Mesma forma para as duas fontes.** Cada célula vira texto pela mesma regra
(`planilhas.celula`: data → número de série do Excel, `12.0` → `"12"`, espaços das pontas
removidos), então a limpeza da etapa 2 não sabe nem precisa saber de onde o dado veio.

**Impressão digital.** `carga.impressao_digital` calcula o SHA-256 de cada entrada (planilhas,
tabelas do Neon, respostas das APIs) e de cada arquivo de código. Se tudo é igual ao do
`manifesto_fontes.csv` da última execução boa e não houve `--forcar`, o pipeline termina aí.

**Fontes externas** (ver a seção própria abaixo): lidas do que foi guardado, nunca da API.

## Etapa 2. Tratamento

| Regra | Função | Efeito na base de 28/11/2026 | Item |
|---|---|---|---|
| Planilhas antigas em formato largo (um bloco de colunas por ciclo) viram uma linha por armadilha e ciclo | `planilhas.ler_leituras_historicas` | 121.058 leituras de 2024 e 2025 | 23 |
| Cabeçalho achado pelo conteúdo, não pela posição | `planilhas.achar_cabecalho` | aguenta linhas em branco e títulos acima da tabela | 5, 30 |
| Código da armadilha padronizado (`BVG 6001`, `ROS/2001` → `BVG6001`, `ROS2001`) | `util.normalizar_id_ovt` | 365 armadilhas a mais casam com a coordenada | 1, 25 |
| OBS das planilhas antigas só com os códigos da legenda | `limpar_obs_historica` | — | 26 |
| Ano da coleta corrigido pelo ciclo (esperada = 15/jan + 15,2 dias × (ciclo − 1); tolerância 60 dias; dia e mês nunca mudam) | `corrigir_ano_coleta` | 12.334 corrigidas, 157 descartadas | 24 |
| Mesma armadilha repetida no mesmo ciclo: fica a que tem contagem | `remover_duplicadas` | 14 | 26 |
| Contagem que é data do Excel (> 10.000) ou o número do código | `limpar_contagens` | 7 | 30 |
| Leitura ou digitação antes da coleta vira vazia | `validar_datas_processo` | 63 | 35 |
| Coordenadas: 7 formatos, sinal reaplicado, fora do Recife vira vazia | `util.ler_coordenada`, `preparar_geo` | 2.658 de 2.871 armadilhas com coordenada | 2–4, 18 |
| Cadastro de EDL: 8 abas unificadas, coordenada completada pelo shapefile, data de instalação lida do texto livre | `preparar_edl`, `completar_coord_shapefile`, `util.ler_data_instalacao` | 385 locais, 1.430 EDLs ativas, 155 coordenadas do shapefile | 14–16, 19 |
| Examinada = tem contagem; positiva = contagem > 0; F/E/R/D não entram no denominador | `classificar_leituras` | 143.368 examinadas | 6 |

**Sai:** a base tidy (152.513 leituras, uma por armadilha e ciclo, com coordenada), o
georreferenciamento, os pontos de EDL e os polígonos dos bairros.

## Etapa 3. Índices

- **IPO** = positivas ÷ examinadas × 100
- **IDO** = ovos ÷ positivas (sem o fator ×100, pendente de confirmação com a GEVACZ)

Sempre soma ÷ soma dentro do recorte, nunca média de taxas. A série mensal usa a data de
coleta, não o número do ciclo (item 7). O tempo do processo mede coleta → leitura → digitação
→ envio; valores negativos ou acima de 400 dias ficam de fora. Mediana coleta → digitação:
15 dias, um ciclo inteiro.

## Etapa 4. Cobertura

Não há chave comum entre ovitrampas e EDLs: a junção é **espacial**. A distância de cada
armadilha a cada EDL ativa com coordenada sai de uma conta só (matriz de haversine em numpy).
Três estados (itens 9 e 17):

- **coberta**: há EDL a até 500 m;
- **desconhecida**: não há EDL visível no raio, mas o bairro tem EDL sem coordenada;
- **descoberta**: nenhum dos dois.

## Etapa 5. Mapa

- `armadilhas_no_periodo`: IDO de cada armadilha nos últimos 90 dias de coleta.
  **Ponto quente** = quartil mais alto desse IDO. **Prioridade** = ponto quente descoberto.
- `fora_do_recife`: armadilha a mais de 100 m dos polígonos dos bairros (há pontos no mar) sai
  do mapa e vai para `pendencias_ovt_fora_do_recife.csv` (10).
- `prioridade_bairros`: o "onde instalar primeiro" (Boa Viagem à frente, com 23).
- `persistencia`: 48% dos pontos quentes de hoje já eram quentes um ano antes (ao acaso, 25%).
- `grade_calor`: **mapa de calor** em células quadradas de 500 m (coordenadas UTM), com o IDO
  das armadilhas de cada célula. Célula com menos de 3 armadilhas não é pintada: uma
  armadilha sozinha não descreve uma área. A grade é fixa, então dá para comparar períodos.
- `pontos_mapa` (em `saidas.py`): cada armadilha com a faixa do IDO em quartis e as EDLs
  ativas; é o que o app desenha.

## Etapa 6. Eficácia das EDLs

```
tratadas = armadilhas cuja EDL mais antiga no raio foi instalada na data d
controle = armadilhas sem EDL no raio (nem EDL oculta no bairro)
antes    = d − 42 a d − 1;   depois = d + 28 a d + 69   (o larvicida age na geração seguinte)
efeito   = (IDO tratadas depois / antes) ÷ (IDO controle depois / antes) − 1
```

Dividir pela variação do controle desconta a sazonalidade. Efeito geral: média das coortes no
log, pesada pelas armadilhas tratadas. Intervalo de 95% por bootstrap de armadilhas (1.000
réplicas, semente fixa). Sensibilidade a 250, 350 e 500 m. **Placebo**: a mesma conta um ano
antes da instalação, que deveria dar zero.

Resultado de 28/11/2026: −5,5% a 500 m, intervalo de −14,8% a +4,8%; placebo +5,8%, intervalo
com zero; o efeito não cresce perto da EDL. Conclusão: **ainda não dá para afirmar o efeito**.

## Etapa 7. Contexto (fontes externas)

| Tabela | O que é |
|---|---|
| `casos_semana` | Casos de dengue, chikungunya e zika no Recife por semana epidemiológica (InfoDengue) |
| `clima_dia` | Chuva e temperatura por dia: Open-Meteo (histórico e previsão de 16 dias) e INMET A301 (medido) |
| `populacao_bairro` | População residente por bairro (IBGE, Censo 2022) |
| `contexto_semana` | Por semana: IDO, IPO, casos e chuva lado a lado |
| `contexto_defasagem` | Correlação de Spearman do IDO com os casos k semanas depois e com a chuva k semanas antes (k = 0 a 8) |
| `contexto_bairro` | O ranking "onde instalar" com população: armadilhas e EDLs por 10 mil habitantes |

Cuidados (o app repete): correlação não é causa, porque chuva, ovos e casos sobem juntos na
estação chuvosa; o Open-Meteo é uma grade de cerca de 10 km, então a chuva é a da cidade, não
a do bairro; o INMET A301 serve para conferir o Open-Meteo.

Sem nada baixado, a etapa 7 é pulada e o resto do pipeline roda igual.

## Etapa 8. Carga

1. **Verificações** (`qualidade.verificar`): 11 regras (datas no futuro, uma leitura por
   armadilha e ciclo, coordenadas no Recife, oito distritos...). Se alguma falhar, o pipeline
   segue, avisa e **não** grava o manifesto.
2. **Auditoria** (`qualidade.auditoria`): cada valor que o tratamento mudou, com o original, o
   tratado e a regra (`data/processed/auditoria/`).
3. **CSV** em `data/processed/` (lidos pelo relatório Quarto e pelo notebook).
4. **Página web** (`saidas.gerar_pagina`): `data/processed/miravec_app.html`, autocontida.
5. **Banco** (`carga.gravar_banco`): tudo em `data/processed/miravec.sqlite`, gravado numa
   cópia e trocado no fim (o banco nunca fica pela metade); `execucoes` e `fontes` guardam o
   histórico. O app lê daqui.
6. **Catálogo** (`carga.catalogo`): camada (bruto, tratado, analítico, controle), grão e
   descrição de cada tabela.
7. **Manifesto**: só se as 11 verificações passaram.

---

## Fontes externas: como entram

```
PYTHONPATH=src python -m pipeline.extracao.externas [--inicio 2024-01-01] [--neon]
```

| Fonte | Endereço | Arquivo guardado |
|---|---|---|
| InfoDengue | `info.dengue.mat.br/api/alertcity?geocode=2611606&disease=…&format=json` | `infodengue/infodengue_<doença>.json` |
| Open-Meteo histórico | `archive-api.open-meteo.com/v1/archive` (centro do Recife, diário) | `openmeteo/openmeteo_historico.json` |
| Open-Meteo previsão | `api.open-meteo.com/v1/forecast` (16 dias) | `openmeteo/openmeteo_previsao.json` |
| IBGE | `ftp.ibge.gov.br/…/Agregados_por_Bairro_csv/` (arquivo "basico" mais novo) | `ibge/ibge_bairros_basico.zip` |
| INMET A301 | `apitempo.inmet.gov.br/estacao/…/A301` (com `INMET_TOKEN`, a rota com token) | `inmet/inmet_A301_<ano>.json` |

1. A resposta **bruta** vai para `data/raw/externas/` com SHA-256, data e licença em
   `manifesto.csv`; com `--neon`, também para a tabela `miravec_externas` do Neon.
2. O pipeline lê o que foi guardado (do Neon, com `--fonte neon`), nunca a API: o resultado é
   reproduzível e a impressão digital inclui essas respostas.
3. O CSV anual do portal do INMET (`INMET_NE_PE_A301_RECIFE_*.CSV`) também serve: basta pôr em
   `data/raw/externas/inmet/`.
4. Os leitores só recebem bytes; os testes usam respostas de exemplo em
   `tests/pipeline/fixtures/` (sem rede).

---

## Como mudar o pipeline sem quebrar

1. **Regra nova de limpeza**: uma função em `src/pipeline/tratamento.py` (ou no módulo da etapa), chamada
   em `src/pipeline/__main__.py`. Se ela muda valores, guarde o original numa coluna `*_original` e acrescente
   a auditoria em `qualidade.auditoria`.
2. **Número novo** (raio, janela, limite): em `src/pipeline/config.py`, com o motivo no comentário.
3. **Teste** em `tests/pipeline/` com um caso pequeno feito à mão:
   `python -m pytest tests -q`.
4. `python main.py --forcar` e confira que as 11 verificações passam.
5. `python tests/conferencia_manual_indices.py`: o IPO e o IDO de 5 recortes recalculados à
   mão nas células das planilhas.
6. Registre a decisão em `DECISOES-DE-LIMPEZA.md` (problema, decisão, efeito medido).
7. Se a regra afeta a leitura do Neon: `python tests/comparar_neon_planilhas.py`.
8. Tabela ou coluna nova: `docs/dicionario-de-dados.md` e `CATALOGO` em `src/pipeline/carga.py`.

O relatório Quarto (`reports/relatorio-eda.qmd`) é o único código em R: lê os CSV de
`data/processed/` e faz os gráficos com ggplot2.
