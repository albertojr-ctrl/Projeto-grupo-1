# Como manter o repositório

Regras para quem for mudar o código, pessoa ou assistente de IA. O objetivo é que o
repositório sempre rode do zero e que nenhum dado da GEVACZ nem senha vá parar no GitHub.

---

## 1. Estrutura

```
miravec/
├── README.md                 o que é o projeto e onde está cada coisa
├── COMO-EXECUTAR.md          passo a passo para rodar (para quem não programa)
├── CLAUDE.md                 instruções para assistentes de IA que forem editar o repositório
├── DECISOES-DE-LIMPEZA.md    cada regra de tratamento: problema, decisão, efeito (itens numerados)
├── REGISTRO-IA.md            o que foi feito com IA e como foi conferido
├── executar_windows.bat      roda o pipeline com dois cliques (Windows)
├── abrir_app.bat             abre o app com dois cliques (Windows)
├── pipeline/                 o pipeline em Python: python -m pipeline (8 etapas, config.py)
│   └── extracao/             planilhas, Neon (e carregador de cadastros), APIs externas
├── app/                      app com login (Streamlit)
├── reports/                  relatório Quarto (.qmd e .html), o único código em R
├── notebooks/                notebook em Python
├── web/                      modelos HTML da página web e do mapa
├── tests/                    pytest (pipeline e app), conferências, testes da página web
├── docs/                     arquitetura, pipeline, app, dicionário, acessibilidade, roadmap
├── integracao/etl-gevacz/    o que o MIRAVEC precisa do ETL (correção e defeitos conhecidos)
├── bi/                       Power BI (ARQUIVADO em 28/11/2026)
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
python -m pytest -q                       # 46 testes do pipeline e 12 do app, sem dados nem rede
python -m pipeline --forcar               # as 11 verificações passam?
python tests/conferencia_manual_indices.py   # se mexeu em cálculo: IPO e IDO à mão
python tests/comparar_neon_planilhas.py      # se mexeu na leitura do Neon
```

E na documentação:

- regra de tratamento nova ou mudada → item novo em `DECISOES-DE-LIMPEZA.md`;
- tabela ou coluna nova → `docs/dicionario-de-dados.md` e `CATALOGO` em `pipeline/carga.py`;
- página ou perfil novo no app → `docs/app.md`;
- mudança feita com IA → entrada em `REGISTRO-IA.md`;
- como rodar mudou → `COMO-EXECUTAR.md`.

## 4. Ramos e commits

- `main` sempre roda. Cada mudança num ramo (`feat/login-por-codigo`,
  `fix/bairro-neon`) e entra por pull request.
- Mensagem de commit em português, no imperativo, dizendo o efeito:
  `Corrige bairro das leituras antigas vindas do Neon (5.986 leituras)`.
- Pull request com: o que mudou, como foi testado, número antes e depois quando muda resultado.

## 5. Automação sugerida (GitHub Actions)

1. **Testes a cada push:** instalar o Python e rodar `python -m pytest -q` (não precisam das
   planilhas nem de rede; os que precisam são pulados).
2. **Pipeline agendado** (quando o app estiver hospedado): uma vez por dia, com o
   `DATABASE_URL` nos segredos do repositório: `python -m pipeline.extracao.externas --neon`
   e depois `python -m pipeline --fonte neon`.

## 6. Versões

- Python 3.10 ou mais novo; `requirements.txt`.
- Só para o relatório: R 4.2+ com dplyr, tidyr, ggplot2, readr, scales, patchwork, sf e o
  Quarto.
- Bibliotecas JavaScript da página web com versão fixa no HTML (vega 5.30.0, vega-lite 5.21.0,
  vega-embed 6.26.0).
