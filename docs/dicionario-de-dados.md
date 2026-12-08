# Dicionário de dados do MIRAVEC

Bases da GEVACZ usadas pelo pipeline, variável por variável: tipo, granularidade, unidade e
domínio, nulos e a tarefa analítica que cada uma serve. Números da execução de 20/11/2026.

Classificação de tipo (Munzner): **quantitativo** (conta ou mede), **ordinal** (tem ordem,
sem distância fixa), **nominal** (só rótulo) e **temporal** (data). Granularidade espacial:
**armadilha** (ponto) < **bairro** < **distrito sanitário (DS)** < **município**. Granularidade
temporal: **dia** < **ciclo** (15 dias, 24 por ano) < **mês** < **ano**.

---

## 1. Inventário das bases

| Base | Arquivo em `data/raw/` (ou tabela no Neon) | Grão e chave | Período e tamanho |
|---|---|---|---|
| Leituras de ovitrampa 2026 | `PLANILHA GERAL OVT 2026 ...xlsx` (Neon: `monitoramento`, `ano = 2026`) | armadilha × ciclo; chave `ano + ciclo + id_ovt` | 26/01 a 15/07/2026; 31.455 leituras, 2.871 armadilhas, ciclos 1 a 12 |
| Leituras de ovitrampa 2024 e 2025 | `OVITRAMPAS 2024/` e `OVITRAMPAS 2025/`, uma `.xls` por DS, uma aba por bairro (Neon: `monitoramento`, `ano < 2026`) | armadilha × ciclo, em **formato largo** (ciclos em colunas); o pipeline passa para longo | 2024: 60.344 leituras, 2.518 armadilhas; 2025: 60.714 leituras, 2.538 armadilhas; 24 ciclos por ano |
| Georreferenciamento | `Georreferenciamento OVT 2026 ATUALIZAÇÃO.xlsx`, uma aba por DS (Neon: `cadastro`) | armadilha; chave `id_ovt` | 2.872 linhas; 2.658 com coordenada válida no Recife |
| Cadastro de EDL | `TOTAL DE EDL POR DS.xlsx`, uma aba por DS | local de EDL (ponto estratégico); chave criada `id_edl` (`DS3-014`) | 379 locais ativos, 1.430 EDLs; 6 locais retirados |
| Pontos de EDL georreferenciados | `ESTAÇÕES DISSEMINADORAS shapefile/` (8 shapefiles) | ponto | completa 155 coordenadas que faltam no cadastro |
| Bairros e distritos | `BASE Distritos sanitários shapefile/` | polígono de bairro | 95 polígonos de bairro |

A base final é **tidy e em formato longo**: `data/processed/leituras_tidy.csv` tem uma linha
por armadilha, ano e ciclo, e uma variável por coluna (152.513 linhas). As planilhas de 2024
e 2025, que têm os ciclos lado a lado, são passadas para esse formato na ingestão.

---

## 2. Leituras de ovitrampa (`leituras_tidy.csv`)

| Campo original → tratado | Significado | Tipo | Granularidade | Unidade, domínio e nulos | Tarefa analítica |
|---|---|---|---|---|---|
| `Ano` → `ano` | Ano do calendário de ciclos | Ordinal | ano | 2024 a 2026 | Comparar o mesmo mês entre anos (sazonalidade) |
| `CICLOS` (ou "CICLO n" no cabeçalho de 2024 e 2025) → `ciclo` | Ciclo quinzenal do calendário oficial | Ordinal | ciclo | 1 a 24; nunca nulo | Ordenar no tempo; chave com `ano` e `id_ovt` |
| `DS` (ou nome do arquivo) → `ds` | Distrito sanitário | Nominal | distrito | I a VIII | Filtrar e comparar distritos |
| `BAIRRO` → `bairro` | Bairro da armadilha | Nominal | bairro | 115 grafias; maiúsculas | Agrupar e ranquear bairros |
| `BAIRRO_AREA` (ou nome da aba) → `bairro_area` | Subárea de trabalho do agente | Nominal | sub-bairro | Igual ao bairro na maioria | Nenhuma (contexto) |
| `ID_OVT` → `id_ovt_cru`, `id_ovt` | Código da armadilha: letras do bairro + 4 dígitos | Nominal | armadilha | `REC1001`; espaços, barra e caixa normalizados; nunca nulo | Chave com o georreferenciamento |
| `DT_COLETA` → `dt_coleta` | Data em que a palheta saiu do campo | Temporal | dia | 02/01/2024 a 15/07/2026; ano corrigido em 12.491 casos; 157 descartadas | Eixo do tempo; janelas da eficácia |
| `DT_ENTREGA_APOIO`, `DT_ENTREGA_LAB` | Chegada ao apoio e ao laboratório | Temporal | dia | Só 2026 | Etapas do atraso (não usadas no app) |
| `DT_LEITURA` → `dt_leitura` | Leitura em laboratório | Temporal | dia | Só 2026 | Etapas do atraso |
| `DT_DIG` → `dt_dig` | Digitação na planilha | Temporal | dia | Só 2026; não existe nas planilhas antigas | Atraso coleta → digitação (Causa 1) |
| `DT_ENVIO_DS` → `dt_envio_ds` | Envio do resultado ao distrito | Temporal | dia | Só 2026; preenchido em 44% | Contexto |
| `NM_TEC_LAB` | Técnico do laboratório | Nominal | pessoa | Dado pessoal: não sai do pipeline | Nenhuma |
| `AGENTE / MATRICULA` | Agente de campo | Nominal | pessoa | Dado pessoal: não sai do pipeline | Nenhuma |
| `QT` | Provável número do quarteirão | Nominal | quarteirão | Significado não confirmado pela GEVACZ | Nenhuma (fora de todo cálculo) |
| `N_OVOS` → `n_ovos` | Ovos de *Aedes* contados na palheta | Quantitativo discreto | armadilha × ciclo | ovos, 0 a ~4.700; vazio continua vazio (nunca vira zero); acima de 10.000 ou igual ao número do código vira vazio (7 casos) | Numerador do IDO; define positiva |
| `OBS` → `obs` | Situação da armadilha | Nominal | armadilha × ciclo | F fechado, E extraviada, R recusado, D desocupado, REC recuperada; 138.678 vazios (sem ocorrência) | Explica a leitura sem contagem |
| (derivado) `examinada` | Leitura com contagem de ovos | Nominal (sim/não) | armadilha × ciclo | `!is.na(n_ovos)` | Denominador do IPO |
| (derivado) `positiva` | Examinada com pelo menos 1 ovo | Nominal (sim/não) | armadilha × ciclo | `n_ovos > 0` | Numerador do IPO; denominador do IDO |
| (derivado) `regra_data`, `regra_ovos` | Regra que o tratamento aplicou | Nominal | leitura | original, ano corrigido, descartada | Auditoria |
| (derivado) `fonte` | Arquivo e aba de origem (ou linha no Neon) | Nominal | leitura | sempre preenchido | Rastreabilidade |
| (junção) `lat`, `lon` | Coordenada da armadilha | Quantitativo contínuo | armadilha | graus decimais WGS 84; vazia em 491 armadilhas (278 só existem em 2024 e 2025) | Mapa e distância à EDL |

**Pendente com a GEVACZ.** A palheta recuperada (`REC`, 5.709 leituras) pode estar contada
no ciclo da coleta e no ciclo em que foi recuperada. O pipeline ainda não trata esse caso:
é o pedido nº 6 da AV1.

---

## 3. Georreferenciamento (`cadastro` no Neon)

| Campo | Significado | Tipo | Granularidade | Domínio e nulos | Tarefa |
|---|---|---|---|---|---|
| `BAIRRO` | Bairro | Nominal | bairro | grafia livre por DS | Agrupar |
| `ID OVT` | Código da armadilha | Nominal | armadilha | chave | Junção com as leituras |
| `LATITUDE`, `LONGITUDE` | Posição | Quantitativo contínuo | armadilha | sete formatos (item 3 de `DECISOES-DE-LIMPEZA.md`); 214 sem coordenada válida | Mapa e cobertura |
| `ENDEREÇO` | Logradouro | Nominal | armadilha | texto livre | Nenhuma |
| `QT`, `AGENTE/MATRÍCULA`, `DATA` | Quarteirão, agente, data do cadastro | Nominal / temporal | armadilha | — | Nenhuma |

---

## 4. Cadastro de EDL (`pontos_edl.csv`)

| Campo original → tratado | Significado | Tipo | Granularidade | Domínio e nulos | Tarefa |
|---|---|---|---|---|---|
| (criado) `id_edl` | Código único do local | Nominal | local | `DS<n>-<nnn>` | Chave do cadastro |
| `Nº` | Número da linha na planilha | Ordinal | local | não confiável (repete, falta) | Nenhuma: o pipeline ignora |
| `RESP. PELO PE` | Responsável pelo ponto estratégico | Nominal | local | — | Contexto |
| `TIPO PE.` → `tipo_pe` | Tipo de local (cemitério, borracharia...) | Nominal | local | 35 vazios | Filtro do cadastro |
| `NOME FANTASIA/COMERCIAL` → `nome_pe` | Nome do local | Nominal | local | — | Casamento com o shapefile |
| `LOGRADOURO`, `BAIRRO` | Endereço | Nominal | local | — | Casamento; EDL oculta no bairro |
| `COORDENADAS` (e colunas vizinhas) → `lat`, `lon`, `coord_fonte` | Posição | Quantitativo contínuo | local | 213 da planilha, 155 do shapefile, 17 sem | Cobertura |
| `QUANT. DE EDL REAL` → `qt_edl` | EDLs instaladas no local | Quantitativo discreto | local | 1 a ~20 | Total de EDLs |
| `QUANT. DE EDL IDEAL` (DS II, III e IV) | Quantidade planejada | Quantitativo discreto | local | só 3 distritos | Nenhuma |
| `TAMANHO` | Área do local | Quantitativo | local | texto livre ("21.387m2") | Nenhuma |
| `DATA INSTALAÇÃO` (só DS VII) e anotações → `data_instalacao`, `data_precisao` | Quando a EDL foi instalada | Temporal | local | 204 de 379 locais; precisão dia ou mês | Coortes da eficácia |
| (derivado) `status` | Ativa ou retirada | Nominal | local | linhas abaixo do TOTAL = retirada | Só ativas entram na cobertura |

### Comparação dos oito distritos

Gerada por `python docs/inventario_edl.py` (saída em `data/processed/inventario_edl_distritos.csv`).
Em todos os distritos o cabeçalho está na linha 5 e a aba termina numa linha TOTAL.

| DS | Colunas | Colunas a mais | Formatos de coordenada na planilha | Locais ativos | Coordenada: planilha / shapefile / sem | Com data |
|---|---|---|---|---|---|---|
| I | 10 | — | decimal (26), sem separador (10), notação científica (6), área no lugar da coordenada (4) | 46 | 42 / 4 / 0 | 24 |
| II | 11 | EDL ideal | notação científica (21), espaço no lugar do ponto (13), vazio (15) | 52 | 36 / 11 / 5 | 28 |
| III | 11 | EDL ideal | decimal (8), vazio (33) | 41 | 8 / 32 / 1 | 32 |
| IV | 11 | EDL ideal | decimal (23), vazio (30) | 53 | 23 / 30 / 0 | 38 |
| V | 10 | — | grau-minuto-segundo (14), sem separador (15), espaço no lugar do ponto (6), vazio (26) | 61 | 32 / 28 / 1 | 42 |
| VI | 10 | — | grau-minuto-segundo (10), sem separador (8), vazio (17) | 37 | 20 / 17 / 0 | 10 |
| VII | 11 | data de instalação | notação científica (16), vazio (16) | 34 | 18 / 16 / 0 | 16 |
| VIII | 10 | — | sem separador (11), decimal (6), outros (13), vazio (25) | 55 | 30 / 17 / 8 | 14 |

Nenhum distrito usa um formato só. Por isso o conversor de coordenadas trata os sete formatos
em vez de uma regra por distrito, e cada ponto convertido é conferido dentro do município.

---

## 5. Anomalias conhecidas, com exemplo

| Anomalia | Exemplo real | Tratamento |
|---|---|---|
| Coordenada sem separador decimal e sem sinal | `8067246` → −8,067246 | `ler_coordenada()`, item 3 de `DECISOES-DE-LIMPEZA.md` |
| Coordenada em notação científica | `8.02384E7` → −8,02384 | idem |
| Espaço no lugar do ponto | `8 0803258`, `8. 0194858` | idem |
| Grau, minuto e segundo | `8º4'52.59"S` | idem |
| Abas fragmentadas por bairro | `Planilha OVT DS-IV.xls`, uma aba por bairro | `ler_leituras_historicas()` |
| Cabeçalho em linha variável e incompleto | "DATA" em branco no ciclo 7 de Sítio dos Pintos | cabeçalho achado pelo conteúdo (item 30) |
| Ano digitado adiantado | coleta de dez/2024 gravada como dez/2025 | ano corrigido pela ordem do ciclo (item 24) |
| Código com barra | `ROS/2001` (DS II, 2024 e 2025) | barra removida (item 25) |
| Data ou código na coluna de ovos | 45.533 ovos; EM4012 com 4.012 | contagem vira vazia (item 30) |
| EDL retirada misturada às ativas | linhas abaixo do TOTAL | `status = retirada` (item 15) |

---

## 6. Chave de junção entre ovitrampas e EDLs

As duas bases **não têm chave em comum**: a junção é espacial e temporal.

- **Espacial:** distância de haversine entre a armadilha e cada EDL ativa, em metros, sobre
  coordenadas WGS 84. A armadilha é **coberta** se há EDL a até 500 m (raio padrão,
  `RAIO_PADRAO_M`), **descoberta** se não há, e **desconhecida** se o bairro tem EDL sem
  coordenada. 500 m vem do voo do *Aedes* que leva o larvicida; a eficácia testa também 250
  e 350 m.
- **Temporal:** o mapa usa as leituras dos últimos 90 dias de coleta. A eficácia usa a data
  de instalação: 42 dias antes, 28 dias de espera e 42 dias depois.
- **Granularidade da junção:** armadilha (ponto) × local de EDL (ponto), muitos para muitos;
  o resultado fica no grão da armadilha (`cobertura_armadilhas.csv`: distância à EDL mais
  próxima, quantas no raio).
- **Chave auxiliar:** `chave_bairro` (bairro normalizado) liga a armadilha às EDLs sem
  coordenada do mesmo bairro, para a classe "desconhecida".

## 7. Camada bruta no Neon e tabelas de controle

| Tabela | Onde | Grão | Colunas | Quem grava |
|---|---|---|---|---|
| `monitoramento` | Neon | célula de ciclo da planilha | arquivo, aba, linha, ano, ciclo, distrito, bairro, id_ovt, numero_ovos, observacao, data_campo, data_leitura, data_digitacao, data_envio_ds | ETL-GEVACZ |
| `cadastro` | Neon | armadilha | id_ovt, latitude, longitude (e latitude_texto, longitude_texto, com a correção do item 29 de `DECISOES-DE-LIMPEZA.md`) | ETL-GEVACZ |
| `miravec_planilha_edl` | Neon | célula preenchida | aba, linha, coluna, valor (texto, como na planilha) | `PYTHONPATH=src python -m pipeline.extracao.neon carregar` |
| `miravec_planilha_edl_abas` | Neon | aba | aba, n_linhas, n_colunas, arquivo | `PYTHONPATH=src python -m pipeline.extracao.neon carregar` |
| `miravec_shapefiles` | Neon | feição | grupo (edl, bairros), arquivo, ordem, atributos (JSON), wkt, crs | `PYTHONPATH=src python -m pipeline.extracao.neon carregar` |
| `miravec_cargas` | Neon | arquivo de origem | carregado_em, arquivo, sha256, bytes | `PYTHONPATH=src python -m pipeline.extracao.neon carregar` |
| `miravec_externas` | Neon | resposta de API | fonte, arquivo, url (sem token), baixado_em, sha256, bytes, licenca, conteudo (bytes) | `PYTHONPATH=src python -m pipeline.extracao.externas --neon` |
| `pendencias_leituras` | SQLite e CSV | leitura × motivo | fonte, ano, ciclo, ds, id_ovt, n_ovos, obs, datas, motivo | pipeline |
| `auditoria_datas_processo` | SQLite e CSV | leitura × campo | campo (dt_leitura ou dt_dig), valor_original, regra | pipeline |
| `catalogo` | SQLite e CSV | tabela | tabela, camada, grão, descrição, linhas | pipeline |

**Regra de ordem das datas** (`validar_datas_processo()`): coleta ≤ leitura ≤ digitação. Data
de leitura ou de digitação anterior à coleta vira NA (63 em 2026); o original fica em
`dt_leitura_original` e `dt_dig_original` e na auditoria.

## 8. Fontes externas e tabelas de contexto

Baixadas por `PYTHONPATH=src python -m pipeline.extracao.externas`; o pipeline lê a resposta guardada.

| Fonte | Licença ou condição | Frequência | Grão | Cobertura |
|---|---|---|---|---|
| InfoDengue (`info.dengue.mat.br/api/alertcity`, geocódigo 2611606) | Dados abertos (Fiocruz/FGV); citar a fonte | Semanal (sai na semana seguinte; as últimas semanas são revistas) | semana epidemiológica × doença | Recife, 2024 em diante |
| Open-Meteo (`archive-api` e `api.open-meteo.com`) | CC BY 4.0 (ERA5/Copernicus); sem chave para uso não comercial | Diária (histórico com ~5 dias de atraso; previsão de 16 dias) | dia, grade de ~10 km | Um ponto: centro do Recife |
| IBGE, Censo 2022, Agregados por bairro (arquivo "basico") | Dados públicos | Censo (fixo) | bairro | Recife |
| INMET, estação automática A301 (`apitempo.inmet.gov.br`) | Dados públicos; a API pode pedir token | Horária, somada por dia (dia com menos de 20 horas fica sem total) | dia | Estação do Recife |

| Tabela | Grão | Colunas | Tarefa analítica |
|---|---|---|---|
| `casos_semana` | semana × doença | semana (domingo), se (AAAASS), doenca, casos, casos_est, incidencia_100k, nivel, rt | O IDO antecipa os casos? |
| `clima_dia` | dia × fonte | data, fonte (open-meteo, inmet A301), tipo (historico, previsao, medido), chuva_mm, temp_media, temp_max, temp_min | Sazonalidade; chuva prevista |
| `populacao_bairro` | bairro | cd_bairro, bairro (sem acento, maiúsculas), populacao, area_km2 | Taxa por habitante |
| `contexto_semana` | semana | examinadas, positivas, ovos, ipo, ido, casos_<doença>, casos_est_dengue, chuva_mm, temp_media, dias_clima | Comparar as séries |
| `contexto_defasagem` | defasagem × relação | defasagem_semanas (0 a 8), relacao, semanas, spearman | Achar a defasagem com mais associação |
| `contexto_bairro` | bairro | posicao, bairro, ds, populacao, densidade_hab_km2, armadilhas, armadilhas_por_10mil_hab, edls_ativas, edls_por_10mil_hab, ido, pontos_quentes_descobertos | Onde a vigilância vê pouco para tanta gente |
| `grade_calor` | célula de 500 m | celula, armadilhas, ovos, positivas, examinadas, quentes, prioridade, ds e bairro (os mais frequentes na célula), ido, ipo, valida (3+ armadilhas), lat/lon_min/max | Mapa de calor |
| `pontos_mapa` | armadilha ou EDL | id, tipo, ds, bairro, lat, lon, ido, classe_ordem, prioridade, classe | Mapa do app |
| `fontes_externas` | arquivo | fonte, arquivo, url, baixado_em, sha256, bytes, licenca | De onde veio cada número externo |
