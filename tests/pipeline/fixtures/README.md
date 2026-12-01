# Respostas de exemplo das fontes externas

Usadas por `tests/pipeline/test_externas.py`, para testar os leitores sem rede.

| Arquivo | O que é |
|---|---|
| `infodengue_dengue.json` | Três semanas reais (SE 202601 a 202603, Recife), consultadas em 28/11/2026, com os campos de clima omitidos |
| `openmeteo_historico.json`, `openmeteo_previsao.json` | Formato documentado da API do Open-Meteo; valores ilustrativos |
| `inmet_A301_2026.json` | Formato da API do INMET (uma linha por hora, valores em texto); valores ilustrativos |
| `INMET_NE_PE_A301_RECIFE_2026.CSV` | Formato do CSV anual do portal do INMET; valores ilustrativos |
| `ibge_bairros_basico.zip` | Colunas do arquivo "basico" de Agregados por bairro do Censo 2022; valores ilustrativos |

Valores ilustrativos não são dado: servem só para conferir que o leitor entende o formato.
