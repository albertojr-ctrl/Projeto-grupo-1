# Instruções para assistentes de IA neste repositório

O MIRAVEC é o projeto do Grupo 1 (CESAR School, 2026.2) com a GEVACZ, a vigilância ambiental
do Recife: ovitrampas × estações disseminadoras de larvicida (EDL). Leia antes de mudar algo.

## Comece por aqui

1. `docs/README.md`: o mapa da documentação.
2. `docs/arquitetura.md`: as peças e o caminho do dado.
3. O documento da parte que vai mudar: `docs/pipeline.md` (pipeline) ou `docs/app.md` (app).
4. `DECISOES-DE-LIMPEZA.md`: antes de mexer numa regra de tratamento, leia o item dela.

## Regras

- **Idioma:** tudo em português do Brasil (código comentado, documentação, mensagens, commits).
- **Linguagem:** pipeline e app em Python. R só em `reports/relatorio-eda.qmd`, que lê os CSV
  de `data/processed/`. Não reintroduzir pipeline em R.
- **Dados:** nunca commitar `data/raw/`, `data/processed/`, `data/app/`, `.env`, `.env.local`,
  `logs/`. Nunca pedir nem mostrar a senha do banco.
- **Fonte dos dados:** a extração oficial é do Neon (`--fonte neon`). Não reintroduzir troca
  silenciosa para planilhas.
- **Fontes externas:** o pipeline lê a resposta guardada (`data/raw/externas/` ou
  `miravec_externas`), nunca a API. Fonte nova = extrator em `pipeline/extracao/externas.py`,
  leitor que recebe bytes, resposta de exemplo em `tests/pipeline/fixtures/` e teste.
- **Números:** nenhum número digitado à mão em relatório, app ou documentação de resultado sem
  dizer a data da execução de onde veio. Títulos de gráfico calculados.
- **Regra nova de tratamento:** função no módulo da etapa (`pipeline/tratamento.py` e afins),
  número em `pipeline/config.py`, teste em `tests/pipeline/`, valor original na auditoria
  (`qualidade.auditoria`), item novo em `DECISOES-DE-LIMPEZA.md`.
- **App:** todo dado passa por `dados.recortar()`; toda página nova entra em
  `auth.PAGINAS_POR_PERFIL`; senha só como hash; teste em `tests/app/`.
- **Antes de terminar:** `python -m pytest -q` e, se mexeu no pipeline,
  `python -m pipeline --forcar` com as 11 verificações passando.
- **Registro:** toda mudança feita com IA ganha uma entrada em `REGISTRO-IA.md` (pedido, o que
  foi feito, como foi conferido, o que ficou de fora).
- **Power BI:** arquivado em 28/11/2026 (`bi/`). Não evoluir sem pedido do grupo.

## Comandos

```bash
python -m pipeline [--fonte neon|planilhas] [--forcar] [--sem-externas]
python -m pipeline.extracao.externas [--neon]   # baixa InfoDengue, Open-Meteo, IBGE, INMET
python -m pytest -q
streamlit run app/miravec_app.py
python -m pipeline.extracao.neon carregar       # quando chegar cadastro de EDL ou shapefile novo
python -m pipeline.extracao.neon testar
python tests/conferencia_manual_indices.py
```

## O que está pendente

`docs/roadmap.md`, em ordem: publicar o app, login por código no e-mail, mais funções
(laboratório, ponto de apoio), chuva por bairro e mapa por setor censitário, LGPD.
