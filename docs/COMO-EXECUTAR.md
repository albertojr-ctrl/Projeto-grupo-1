# Como executar o MIRAVEC

Este guia é para quem nunca rodou um projeto em Python (ou quer subir tudo via Docker). Escolha o que você quer fazer:

| Quero... | Precisa instalar | Tempo | Vá para |
|---|---|---|---|
| **Entrar no app com login + Assistente IA** (gestor, gerente de distrito, agente de campo) | Python 3.10+ (ou Docker) | 5 minutos | Partes 1 e 4 |
| Ver a página web e o relatório | Nada | 1 minuto | Parte 0 |
| Gerar tudo de novo a partir dos dados (Camada 2 Gold) | Python 3.10+ | 5 min na 1ª vez, menos de 1 min depois | Partes 1 e 2 |
| Rodar o ETL Bronze → Silver (MongoDB + PySpark + Prefect) ou ler do Neon | Python, Java 17+ e `.env.local` | 5 minutos | Parte 3 |
| Rodar o Servidor MCP (Aula 11) | Python 3.10+ e `.env.local` | 2 minutos | Parte 5 |
| **Rodar tudo em Docker** (sem instalar Python nem Java) | Docker Desktop | 5 minutos | Parte 6 |

Tudo é em Python, menos o relatório Quarto, que é em R e já vem pronto em `reports/relatorio-eda.html`.

> **Os dados da GEVACZ não são públicos.** As planilhas e CSVs (LGPD) não sobem para o GitHub:
> circulam apenas dentro do grupo e com os professores. Nunca faça commit de `.env.local`,
> `data/raw/` ou `data/app/`.

---

## Parte 0. Ver a página web e o relatório (sem instalar nada)

1. Descompacte o pacote do projeto (ou clone o repositório).
2. Abra a pasta do projeto e dê dois cliques em:
   - **`data/processed/miravec_app.html`** (gerado após a Parte 2): mapa de cobertura, eficácia, cadastro de EDLs e qualidade dos dados.
   - **`reports/relatorio-eda.html`**: o relatório de análise exploratória.

---

## Parte 1. Prepare o Python e o ambiente virtual (uma vez só)

**Instale o Python 3.10 ou mais novo:** abra <https://www.python.org/downloads/>, baixe e instale.
**No Windows, marque "Add python.exe to PATH" na primeira tela do instalador.**

Na raiz do repositório, crie e ative o ambiente virtual e instale as dependências:

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**Mac / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Se for rodar sem o banco Neon, confira se as planilhas da GEVACZ estão em `data/raw/`:

```
Projeto-grupo-1/
├── main.py                       ← ponto de entrada do pipeline Gold
├── streamlit_app.py              ← ponto de entrada do app com login
├── scripts/
│   ├── executar_windows.bat      ← parte 2 (dois cliques no Windows)
│   └── abrir_app.bat             ← parte 4 (dois cliques no Windows)
└── data/
    └── raw/
        ├── TOTAL DE EDL POR DS.xlsx
        ├── Georreferenciamento OVT 2026 ATUALIZAÇÃO.xlsx
        ├── PLANILHA GERAL OVT 2026 ... .xlsx
        ├── OVITRAMPAS 2024/            ← 8 planilhas .xls (opcional)
        ├── OVITRAMPAS 2025/            ← 8 planilhas .xls (opcional)
        ├── ESTAÇÕES DISSEMINADORAS shapefile/
        └── BASE Distritos sanitários shapefile/
```

---

## Parte 2. Rode o pipeline Gold (`main.py`)

"Rodar o pipeline" é extrair os dados da GEVACZ (do Neon ou de `data/raw/`), limpar, calcular os índices, cruzar com casos, chuva e população, e gravar `data/processed/miravec.sqlite`.

**Windows (dois cliques):**
1. Abra a pasta `scripts/` e dê dois cliques em **`scripts/executar_windows.bat`**.
2. Se o Windows exibir alerta do SmartScreen, clique em **Mais informações** → **Executar assim mesmo**.
3. Ele instala o que falta, atualiza as APIs externas e roda `python main.py`.

**Windows (PowerShell):**

```powershell
$env:PYTHONPATH = "src"
python -m pipeline.extracao.externas      # casos, chuva e população (precisa de internet)
python main.py                            # usa Neon se houver .env.local; senão, planilhas
```

**Mac / Linux:**

```bash
PYTHONPATH=src python -m pipeline.extracao.externas
python main.py
```

### Confira o resultado

- As **11 verificações** devem dizer **passou**. Se alguma disser **FALHOU**, a trava *Write-Audit-Publish* bloqueia a publicação de `miravec.sqlite` e preserva o banco anterior.
- `"inconclusivo"` sobre a eficácia é o resultado esperado com os dados atuais, não um erro.

### Rodar de novo sem mudar nada

Se nenhum dado e nenhum arquivo de código mudou desde a última execução, o pipeline avisa e para (execução incremental por SHA-256). Para forçar a reexecução:

```bash
python main.py --forcar
```

---

## Parte 3. Banco Neon e ETL Bronze → Silver (Engenharia de Dados)

Copie `.env.example` para `.env.local` na raiz do projeto e preencha suas credenciais (`DATABASE_URL`, `MONGODB_uri`, `DEEPSEEK_API_KEY` — nunca faça commit do `.env.local`).

### 3A. Camada 1 — ETL Bronze (MongoDB) → PySpark → Silver (Neon)

Requer Java 17+ instalado e as dependências extras do ETL:

```bash
python -m pip install pyspark pymongo sqlalchemy prefect certifi requests
```

Coloque `cadastro_2026.csv` e `monitoramento.csv` em `data/raw/etl/` e execute:

```bash
python src/etl/main.py            # execução única (flow Prefect)
python src/etl/main.py --serve    # agendamento diário às 06:00 (Prefect .serve() + Cron)
```

*(Para acompanhar no painel do Prefect, rode `prefect server start` em outro terminal e abra `http://127.0.0.1:4200`.)*

### 3B. Camada 2 — Ler tudo do banco Neon

**Windows (PowerShell):** troque `PYTHONPATH=src` por `$env:PYTHONPATH = "src";` antes dos comandos `python -m pipeline...`.

1. **Testar conexão:**
   ```bash
   PYTHONPATH=src python -m pipeline.extracao.neon testar
   ```
2. **Carregar as planilhas para o Neon (com os arquivos em `data/raw/`):**
   ```bash
   # Sobe ovitrampas (monitoramento + cadastro), cadastro de EDL e shapefiles de uma vez:
   PYTHONPATH=src python -m pipeline.extracao.neon carregar-tudo

   # Ou apenas o cadastro de EDL e shapefiles (quando o ETL já carregou monitoramento/cadastro):
   PYTHONPATH=src python -m pipeline.extracao.neon carregar
   ```
3. **Baixar fontes externas e salvar no Neon:**
   ```bash
   PYTHONPATH=src python -m pipeline.extracao.externas --neon
   ```
4. **Rodar o pipeline Gold lendo tudo do Neon:**
   ```bash
   python main.py --fonte neon
   ```

Se o banco falhar, o pipeline **para** e informa o motivo (nunca troca silenciosamente para planilhas). Para rodar offline de propósito:

```bash
python main.py --fonte planilhas
```

Para conferir linha a linha que o Neon bate com as planilhas:

```bash
python tests/comparar_neon_planilhas.py
```

---

## Parte 4. App com login, perfis e Assistente IA (Streamlit)

| Perfil | Vê | Páginas |
|---|---|---|
| Gestor da GEVACZ | O Recife inteiro | Visão geral, Mapa, Distância e ovos, Onde instalar, Eficácia das EDLs, Cadastro de EDLs, Contexto, Conferir na origem, Qualidade dos dados, **Assistente IA**, **Usuários** |
| Gerente de distrito | Só o seu DS | Visão geral, Mapa, Distância e ovos, Onde instalar, Eficácia das EDLs, Cadastro de EDLs, Contexto, Conferir na origem, Qualidade dos dados, **Assistente IA** |
| Agente de campo | Só os seus bairros | Minha área, Mapa, Cadastro de EDLs, Conferir na origem, **Assistente IA** |

**Windows (dois cliques):** rode a Parte 2 antes e clique em **`scripts/abrir_app.bat`**.

**Terminal (Windows, Mac ou Linux):**

```bash
streamlit run streamlit_app.py
```

**Para entrar:** a tela de login tem o **modo visitante**, com três botões que entram sem conta e
sem senha, um por perspectiva (gestor do Recife inteiro, gerente do DS VI, agente de Boa Viagem).
É só leitura (nada é gravado no banco), não mostra a página Usuários e põe as armadilhas em
posição aproximada (LGPD), por isso pode ficar ligado no app publicado (`MIRAVEC_DEMO=1`, o padrão).
Contas reais (e-mail e senha) são criadas pelo gestor ou via
`python src/app/criar_usuarios.py --gestor email@x.gov.br "Nome"`. Use `MIRAVEC_DEMO=0` para tirar
o modo visitante e exigir login com e-mail e senha.

**Onde ficam os usuários:** com `.env.local` (ou Secrets do Streamlit), no **Neon**; sem ele, em `data/app/miravec_app.sqlite`.

### Publicar no Streamlit Community Cloud

O banco `data/processed/miravec.sqlite` não vai para o GitHub (LGPD). No **Streamlit Community Cloud**,
o app gera esse SQLite automaticamente na primeira visita a partir do Neon (`src/app/preparo.py`),
enquanto a pessoa faz login:

1. No computador local com `data/raw/`, suba todos os dados brutos e externos para o Neon:
   ```bash
   PYTHONPATH=src python -m pipeline.extracao.neon carregar-tudo
   PYTHONPATH=src python -m pipeline.extracao.externas --neon
   ```
2. Crie as contas reais com senha no Neon para o grupo e avaliadores:
   ```bash
   python src/app/criar_usuarios.py --gestor email@dominio "Nome"
   ```
3. Em **share.streamlit.io** (repositório `albertojr-ctrl/Projeto-grupo-1`, branch `main`, arquivo `streamlit_app.py`, Python 3.12), cole em **Settings → Secrets**:
   ```toml
   DATABASE_URL = "postgresql://usuario:senha@host-pooler.neon.tech/neondb?sslmode=require"
   DATABASE_URL_UNPOOLED = "postgresql://usuario:senha@host.neon.tech/neondb?sslmode=require"
   DEEPSEEK_API_KEY = "sk-..."
   LLM_BASE_URL = "https://api.deepseek.com"
   MODELO = "deepseek-v4.1-flash-1017"
   MIRAVEC_DEMO = "1"                 # modo visitante para quem avalia; "0" exige conta
   MIRAVEC_IA_LIMITE_DIA = "20"       # perguntas por dia de cada conta
   MIRAVEC_IA_LIMITE_VISITANTE = "20" # perguntas por dia de todos os visitantes somados; "0" desliga
   ```
4. Na primeira visita (ou após o app hibernar), o topo da tela exibe o avanço das 8 etapas e o SQLite fica pronto automaticamente após passar pelas 11 verificações (*Write-Audit-Publish*). Cada conta tem cota diária configurável de perguntas no Assistente IA (`MIRAVEC_IA_LIMITE_DIA`); os visitantes dividem uma cota só (`MIRAVEC_IA_LIMITE_VISITANTE`), para que o link público não gaste a chave do DeepSeek.

---

## Parte 5. Servidor MCP (FastMCP + DeepSeek)

O servidor MCP expõe 5 ferramentas `@mcp.tool` em modo **somente leitura** sobre o Neon (só com o papel de leitura, `NEON_LEITURA`) ou `data/processed/miravec.sqlite` (detalhes em `docs/mcp-agente.md`):

```bash
python src/mcp_server/servidor.py                          # transporte stdio
fastmcp dev inspector src/mcp_server/servidor.py           # interface visual no navegador
PYTHONPATH=src python -m mcp_server.cliente_teste          # cliente de teste no terminal
```

---

## Parte 6. Executar com Docker (reprodutível em qualquer aparelho)

Com Docker Desktop instalado, você não precisa instalar Python nem Java localmente. As planilhas da GEVACZ entram via volume (`./data:/app/data`) e as credenciais opcionais via `--env-file .env.local`:

```bash
# Construir a imagem (Python 3.12 + OpenJDK + dependências das 4 camadas)
docker build -t miravec .

# Rodar a suíte de testes dentro do contêiner (sem precisar de dados)
docker run --rm miravec python -m pytest -q

# Rodar o pipeline Gold com planilhas em ./data/raw/
docker compose run --rm pipeline

# Subir o dashboard Streamlit em http://localhost:8501
docker compose up app
```

Para rodar com o banco Neon via Docker:

```bash
docker run --rm --env-file .env.local -v "$PWD/data:/app/data" miravec python main.py --fonte neon
docker run --rm --env-file .env.local -p 8501:8501 -v "$PWD/data:/app/data" miravec streamlit run streamlit_app.py --server.address=0.0.0.0
```

*(No PowerShell do Windows, troque `"$PWD/data:/app/data"` por `"${PWD}/data:/app/data"`.)*

---

## Testes, relatório e notebook

| O quê | Comando | Resultado esperado |
|---|---|---|
| Suíte completa (pipeline, externas, app e MCP) | `python -m pytest -q` | Todos passando (`1` precisa do pipeline rodado e `2` de `MIRAVEC_TESTE_PG`) |
| Conta manual do IPO e do IDO | `python tests/conferencia_manual_indices.py` | `5 de 5 recortes iguais` |
| Acessibilidade da paleta (contraste + daltonismo) | `python docs/acessibilidade/medir_cores.py` | ΔE > 11,7 em todas as simulações |
| Relatório Quarto (R) | `quarto render reports/relatorio-eda.qmd` | `reports/relatorio-eda.html` |
| Notebook Python | `jupyter nbconvert --to notebook --execute --inplace notebooks/serie_ovitrampas.ipynb` | gráficos em `reports/figuras_python/` |

---

## Se der erro

| Mensagem | O que fazer |
|---|---|
| `O Python nao foi encontrado` | Instale o Python marcando "Add python.exe to PATH" e reinicie o terminal. |
| `As planilhas da GEVACZ nao estao em data\raw\` | Coloque os `.xlsx` direto em `data/raw/`, não numa subpasta (veja `data/raw/README.md`). |
| `No module named 'pipeline'` ou `No module named ...` | Ative o `.venv`, rode `python -m pip install -r requirements.txt` e use `python main.py` (ou defina `PYTHONPATH=src` ao usar `python -m pipeline...`). |
| `AVISO infodengue` / `AVISO inmet` | Sem internet ou API fora do ar / pedindo `INMET_TOKEN`. O pipeline segue sem essa fonte. |
| `PUBLICAÇÃO BLOQUEADA (Write-Audit-Publish)` | Alguma das 11 verificações falhou; confira o log em `logs/` e os CSVs em `data/processed/auditoria/`. |
| `Nem os dados nem o código mudaram` | Não é erro (execução incremental). Use `python main.py --forcar` para gerar de novo. |
| `Não foi possível ler do Neon` | Teste com `PYTHONPATH=src python -m pipeline.extracao.neon testar` ou rode offline com `python main.py --fonte planilhas`. |
| `O Neon tem as leituras do ETL, mas não o cadastro de EDL` | Rode uma vez `PYTHONPATH=src python -m pipeline.extracao.neon carregar`. |
| `A página Contexto do app está vazia` | Rode `PYTHONPATH=src python -m pipeline.extracao.externas` e depois `python main.py --forcar`. |
