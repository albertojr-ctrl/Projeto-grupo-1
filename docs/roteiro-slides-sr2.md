# Roteiro Técnico de Slides — SR2 (Engenharia de Dados)

**Disciplina:** Projetos 2 · Engenharia de Dados (CESAR School, 2026.2)  
**Parceiro:** GEVACZ — Gerência de Vigilância Ambiental e Controle de Zoonoses (Recife)  
**Data da entrega:** 05/12/2026 · **Base dos números:** execução real de 29/11/2026 (`logs/pipeline_20261129_080957.log`)

---

## 1. Visão Geral e Proposta de Arquitetura (Slides 1–3)

- **Dor operacional:** a GEVACZ já coleta dados desde 2018, mas cruza ovitrampas (OVTs), estações disseminadoras de larvicida (EDLs) e histórico manualmente em planilhas desconexas, com mediana de **15 dias** entre coleta e digitação.
- **Arquitetura de 4 camadas** (`docs/arquitetura.md`, `src/pipeline/carga.py`):
  1. **Bruto (`Neon` / `data/raw`):** `monitoramento`, `cadastro`, `miravec_planilha_edl` (formato longo célula a célula), `miravec_shapefiles` (atributos JSON + geometria WKT), `miravec_externas` (respostas brutas das APIs com SHA-256). Nada é alterado na ingestão.
  2. **Tratado (`miravec.sqlite`):** `leituras` (152.513 linhas), `armadilhas` (2.871), `pontos_edl` (385 locais), `cobertura` (2.658), `casos_semana` (309), `clima_dia` (1.074), `populacao_bairro` (94).
  3. **Analítico (`miravec.sqlite`):** `indices_*`, `prioridade_bairros` (82), `grade_calor` (532 células de 500 m), `eficacia_*` (18 coortes), `contexto_semana` (151), `contexto_defasagem` (18), `contexto_bairro` (82).
  4. **Controle (`miravec.sqlite`):** `verificacoes` (11 regras), `pendencias_leituras` (288 devolvidas à GEVACZ), 6 tabelas `auditoria_*`, `execucoes`, `fontes`, `fontes_externas` e `catalogo` (37 tabelas).

---

## 2. Desafios de Ingestão, Limpeza e Linhagem (Slides 4–7)

- **Extração determinística (`src/pipeline/extracao/`):**
  - Integração com ETL externo (PySpark/MongoDB → Neon silver) com diagnóstico e correção documentada dos defeitos do ETL (`DECISOES-DE-LIMPEZA.md`, itens 28 e 29), preservando `latitude_texto` e `longitude_texto` para não perder **256 armadilhas** no cast numérico do ETL.
  - Leitor unificado por célula (`celula()`) garantindo que a limpeza produza o mesmo resultado vindo do Neon ou das planilhas locais.
- **Normalização e auditoria valor a valor (`src/pipeline/tratamento.py`, `DECISOES-DE-LIMPEZA.md`):**
  - **Chaves (`normalizar_id_ovt`):** remove espaços, traços e barras (`REC 1001` = `REC1001`; `ROS/2001` = `ROS2001`), recuperando **+365 armadilhas** no cruzamento (de 2.506 para 2.871 casadas).
  - **Datas (`corrigir_ano_coleta`, `validar_datas_processo`):** **12.334 datas** corrigidas pelo ciclo quinzenal esperado, **157** descartadas e **63** datas de leitura/digitação anteriores à coleta esvaziadas — sempre gravando `*_original` na tabela `auditoria_*`.
  - **Coordenadas (`ler_coordenada`, `completar_coord_shapefile`):** unifica **7 formatos diferentes** de escrita em graus decimais (`2.658/2.871` armadilhas válidas) e completa **155 locais de EDL** a partir dos shapefiles UTM (SIRGAS 2000 / EPSG:31985).

---

## 3. Qualidade de Dados e Governança (Slides 8–9)

- **Execução incremental por hash (`src/pipeline/carga.py`):** SHA-256 de todas as entradas brutas + arquivos de código (`src/pipeline/*.py`, `web/*.html`). Se nada mudou, pula o reprocessamento.
- **Write-Audit-Publish (`src/pipeline/__main__.py`, `src/pipeline/qualidade.py`):**
  - **11 verificações automáticas** (limites geográficos `LIM_LAT` e `LIM_LON` do Recife, unicidade por `ano × ciclo × id_ovt`, cobertura de coordenadas > 80% medida sobre as **leituras**, todos os 8 distritos presentes, zero datas futuras).
  - Se qualquer verificação falhar, os CSVs de auditoria e diagnóstico são gravados, mas a publicação de `miravec.sqlite` e `manifesto_fontes.csv` é **bloqueada** (código de saída 1).
- **Confiabilidade independente:**
  - 102 testes passando sem dados nem rede (60 do pipeline, 26 do app e 16 do MCP) + 3 condicionais (`pytest -q`).
  - Conferência matemática à mão em 5 recortes diretos das planilhas (5/5 idênticos).
  - Reconciliação Neon × planilhas (152.512 de 152.513 linhas idênticas).

---

## 4. Integração de Fontes Externas Reais (Slides 10–12)

Padrão de engenharia adotado (`src/pipeline/extracao/externas.py`, `src/pipeline/analise/contexto.py`): **extração desacoplada da transformação**. O extrator baixa as respostas brutas da rede, calcula SHA-256 e grava em `data/raw/externas/` (e `miravec_externas` no Neon); o pipeline lê exclusivamente o artefato guardado, garantindo reprodutibilidade e testes offline via fixtures.

| Fonte | O que trouxe na execução real (29/11/2026) | Achado / Uso analítico |
|---|---|---|
| **InfoDengue (Fiocruz/FGV)** | Dengue (`93.234 B`), Chikungunya (`92.404 B`), Zika (`4.164 B`) — `309` linhas semanais | Correlação de Spearman do IDO com casos **4 semanas depois: r = 0,41** (65 semanas analisadas) |
| **Open-Meteo (ERA5 + Forecast)** | Histórico diário desde 2024 (`35.442 B`) + previsão 16 dias (`968 B`) — `1.074` dias | Chuva **3 semanas antes** correlaciona com o IDO (**r = 0,52**, 64 semanas), alinhado ao ciclo biológico do *Aedes* |
| **IBGE Censo 2022** | Agregados por bairro (`724.481 B`, `94` bairros do Recife) | Normalização per capita: Boa Viagem (125.805 hab.) tem **1,35 EDLs / 10 mil hab.**; Alto José do Pinho (27.335 hab/km², IDO 303,3) tem **0,0 EDLs / 10 mil hab.** |
| **INMET A301 (Recife)** | API retornou `0 bytes` sem `INMET_TOKEN` | Falha isolada com aviso no log sem derrubar o pipeline; leitor de CSV anual do portal já implementado e testado como contingência |

---

## 5. Rigor Estatístico: Evolução do Modelo DiD (Slides 13–15)

Para responder *"As EDLs estão funcionando?"*, o pipeline aplica **Diferença em Diferenças (DiD)** por coorte de data de instalação (42 dias antes vs. 42 dias depois com defasagem de 28 dias) e **bootstrap por cluster de armadilha (1.000 réplicas)**.

Durante a auditoria pré-SR2, corrigimos dois vieses metodológicos relevantes (`src/pipeline/analise/eficacia.py`):

1. **Painel balanceado por coorte:** antes, armadilhas inseridas só em 2026 entravam na janela "depois" das coortes da virada 2025→2026 sem existir no "antes" (ex.: salto de 2 para 16 tratadas na coorte de 15/04/2026). Agora só entram armadilhas observadas nas duas janelas.
2. **Controle fixo na sensibilidade ao raio:** antes, ao testar o raio de 250 m, armadilhas entre 250 m e 500 m (sob influência da EDL) eram reclassificadas como "controle" (inflando o controle de 397 para 1.401). Agora o controle permanece fixo fora de 500 m.

| Métrica | Modelo Anterior | Modelo Corrigido (29/11/2026) |
|---|---|---|
| **Efeito geral a 500 m** | −5,5% (IC95%: −14,8% a +4,8% · 535 tratadas) | **−7,2%** (IC95%: **−15,8% a +3,0%** · 471 tratadas) |
| **Sensibilidade a 250 m** | +6,9% (1.401 controles contaminados) | **−2,4%** (397 controles fixos) |
| **Sensibilidade a 350 m** | −1,0% (904 controles) | **−7,1%** (397 controles fixos) |
| **Placebo (1 ano antes)** | +5,8% (IC95% inclui zero) | **+6,7%** (IC95%: −2,9% a +18,5%, inclui zero) |

**Mensagem-chave para a banca:** o resultado segue **inconclusivo** não por falha do modelo, mas por um gargalo real de dados na origem exposto pelo próprio MIRAVEC: **175 locais de EDL sem data de instalação** ficam de fora da inferência causal, além da mediana de **15 dias** de atraso na digitação e da ausência de georreferenciamento em 36 EDLs concentradas nos DS II e VIII.

---

## 6. Decisões de Arquitetura para Defender para o Professor (Slides 16–18)

- **Migração do pipeline R → Python (28/11/2026):**
  - Tempo de execução caiu de **~3 min para 12,7 s** (cálculo matricial com `numpy` e escrita atômica em SQLite).
  - **Paridade 100% verificada** arquivo por arquivo contra a versão em R (`DECISOES-DE-LIMPEZA.md`, item 41).
  - Unificou o idioma de ponta a ponta (ingestão Neon + pipeline + app Streamlit + testes `pytest`), mantendo o **R no relatório Quarto** (`reports/relatorio-eda.qmd`), que consome os CSVs tratados.
- **App Streamlit como produto (`src/app/miravec_app.py`):**
  - Autenticação (`bcrypt`), isolamento de escopo no servidor (`dados.recortar()`) para 3 perfis (Gestor, Gerente de DS, Agente de Campo), fluxo bidirecional de conferência das **288 pendências** na origem, modo visitante somente leitura com posição aproximada (~110 m, LGPD, `MIRAVEC_DEMO=1`) e **Assistente IA** com servidor MCP e cota diária (`src/mcp_server/`).
- **Próximos passos pós-SR2 (`docs/roadmap.md`):**
  1. Gravar a camada analítica no Neon (`miravec_saida`) e adicionar cache/pushdown SQL no app para hospedagem em nuvem.
  2. Obter `INMET_TOKEN` (ou CSV anual) e rodar `PYTHONPATH=src python -m pipeline.extracao.externas --neon` no ambiente com `.env.local`.
  3. Cobrar da GEVACZ as 175 datas de instalação das EDLs e as coordenadas faltantes dos DS II e VIII.
