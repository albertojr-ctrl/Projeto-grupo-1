# Como manter o repositório

Regras para quem for mudar o código, pessoa ou assistente de IA. O objetivo é que o
repositório sempre rode do zero e que nenhum dado da GEVACZ nem senha vá parar no GitHub.

---

## 1. Estrutura

```
miravec/
├── README.md                 o que é o projeto e onde está cada coisa
├── main.py                   ponto de entrada do pipeline (python main.py) e do ETL (--etl)
├── streamlit_app.py          ponto de entrada do app (streamlit run streamlit_app.py)
├── requirements.txt          pacotes de Python
├── Dockerfile                ambiente reprodutível (Python 3.12 + Java para o PySpark)
├── docker-compose.yml        pipeline e app pelo Docker
├── .env.example              modelo do .env.local (que nunca vai para o git)
├── src/
│   ├── etl/                  camada 1: CSV e Open-Meteo → MongoDB (bronze) → PySpark → Neon
│   ├── pipeline/             camada 2: as 8 etapas, regras em config.py
│   │   └── extracao/         planilhas, Neon (e carregador de cadastros), APIs externas
│   ├── app/                  camada 3: app com login (Streamlit)
│   └── mcp_server/           camada 4: servidor MCP e Assistente IA
├── scripts/                  executar_windows.bat e abrir_app.bat (dois cliques no Windows)
├── reports/                  relatório Quarto (.qmd e .html), o único código em R
├── notebooks/                notebook em Python
├── web/                      modelos HTML da página web e do mapa
├── tests/                    pytest (pipeline, app e MCP), conferências, testes da página web
├── docs/                     COMO-EXECUTAR, DECISOES-DE-LIMPEZA, arquitetura, pipeline, app, roadmap
└── data/                     só data/raw/README.md vai para o git
```

## 2. O que nunca vai para o git

| O quê | Por quê | Proteção |
|---|---|---|
| `data/raw/*` (planilhas e shapefiles da GEVACZ; respostas das APIs em `data/raw/externas/`) | Dado do parceiro, com endereços | `.gitignore` |
| `data/processed/`, `data/app/` | Gerados; `data/app` tem os hashes das senhas | `.gitignore` |
| `.env`, `.env.local` | Senha do banco | `.gitignore` |
| `logs/` | Podem ter caminhos e nomes de arquivo | `.gitignore` |
| `node_modules/`, `__pycache__/`, `.pytest_cache/` | Gerados | `.gitignore` |

Antes de cada commit: `git status` e confira que nenhum desses aparece. Se um segredo for
commitado por engano, **troque a senha no Neon** (apagar o commit não basta).

## 3. Checklist antes de enviar uma mudança

```bash
python -m pytest -q                       # 102 testes passando sem dados nem rede (60 pipeline, 26 app, 16 MCP)
python main.py --forcar                   # as 11 verificações passam?
python tests/conferencia_manual_indices.py   # se mexeu em cálculo: IPO e IDO à mão
python tests/comparar_neon_planilhas.py      # se mexeu na leitura do Neon
```

E na documentação:

- regra de tratamento nova ou mudada → item novo em `DECISOES-DE-LIMPEZA.md`;
- tabela ou coluna nova → `docs/dicionario-de-dados.md` e `CATALOGO` em `src/pipeline/carga.py`;
- página ou perfil novo no app → `docs/app.md`;
- como rodar mudou → `COMO-EXECUTAR.md`.

## 4. Ramos e commits

- `main` sempre roda. Cada mudança num ramo (`feat/login-por-codigo`,
  `fix/bairro-neon`) e entra por pull request.
- Mensagem de commit em português, no imperativo, dizendo o efeito:
  `Corrige bairro das leituras antigas vindas do Neon (5.986 leituras)`.
- Pull request com: o que mudou, como foi testado, número antes e depois quando muda resultado.

## 5. Automação (GitHub Actions)

1. **Ativo — testes a cada push e pull request:** [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) instala as dependências e roda `python -m pytest -q` automaticamente (não precisa das planilhas nem de rede; os testes que precisam são pulados).
2. **Próximo passo — pipeline agendado:** uma vez por dia, com o `DATABASE_URL` nos segredos do repositório: `PYTHONPATH=src python -m pipeline.extracao.externas --neon` e depois `python main.py --fonte neon`.

## 6. Versões

- Python 3.10 ou mais novo; `requirements.txt`.
- Só para o relatório: R 4.2+ com dplyr, tidyr, ggplot2, readr, scales, patchwork, sf e o
  Quarto.
- Bibliotecas JavaScript da página web com versão fixa no HTML (vega 5.30.0, vega-lite 5.21.0,
  vega-embed 6.26.0).
