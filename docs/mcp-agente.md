# Servidor MCP e Assistente IA do MIRAVEC

Seguindo o padrão da Aula 11 (*FastMCP + Neon/PostgreSQL + OpenAI*), o MIRAVEC expõe seus dados tratados por meio de um servidor MCP em Python (`mcp_server/`) e os integra diretamente ao painel Streamlit na página **Assistente IA** (`app/miravec_app.py`).

## Arquitetura

- **`mcp_server/banco.py`** — Camada de dados **somente leitura** e orientada a objetos:
  - `BancoNeon`: conecta ao PostgreSQL (Neon) com `conexao.read_only = True` e consultas parametrizadas (`%s`). Oculta tabelas sensíveis (`miravec_usuarios`, `miravec_acessos`).
  - `BancoComLimite(BancoNeon)`: herança + polimorfismo que limita `consultar()` a no máximo `limite` linhas (padrão `50`).
  - `BancoSQLite` e `BancoSQLiteComLimite`: mesma interface polimórfica sobre `data/processed/miravec.sqlite` com URI `?mode=ro` e `PRAGMA query_only = ON`.
  - `BancoRecortadoSQLite`: usado pelo dashboard Streamlit para garantir isolamento por perfil no servidor — `gerente_ds` só consulta seu distrito e `agente` só consulta seus bairros, mesmo que um comando SQL omita `WHERE`.
- **`mcp_server/assistente.py`** — Classe `AssistenteGPT`:
  - Lê `MODELO` do ambiente/`.env.local` (padrão `gpt-6-luna`).
  - `gerar_sql()` envia o esquema atualizado das tabelas + glossário do domínio (OVT, EDL, IPO, IDO, ponto quente) e limpa blocos Markdown.
  - `explicar_resultado()` responde em português usando apenas os dados retornados pelo banco.
- **`mcp_server/servidor.py`** — Servidor `FastMCP` com 5 ferramentas `@mcp.tool`:
  1. `listar_tabelas() -> list[str]`
  2. `descrever_tabela(tabela: str) -> list[dict]`
  3. `contar_linhas(tabela: str) -> int` (valida o nome contra `listar_tabelas()` antes de consultar, evitando SQL Injection)
  4. `executar_select(sql: str) -> list[dict]`
  5. `perguntar_ao_banco(pergunta: str) -> dict`

## Variáveis de ambiente (`.env.local` — nunca commitar)

```env
# Opcional para o servidor MCP ler o Neon em vez do SQLite local:
NEON=postgresql://usuario:senha@host.neon.tech/neondb?sslmode=require

# Necessário para geração de SQL e respostas em linguagem natural:
GPT=sk-...
MODELO=gpt-6-luna
# Opcional para provedores compatíveis com a API OpenAI (ex.: DeepSeek):
# LLM_BASE_URL=https://api.deepseek.com
# MODELO=deepseek-chat
```

> Sem a chave `GPT`, a página **Assistente IA** do dashboard continua funcionando no modo **Explorar ferramentas MCP (somente leitura)** para listar tabelas, inspecionar colunas e testar consultas `SELECT` (ou demonstrar o bloqueio de `DELETE`/`DROP`).

## Como rodar e testar

- **Pelo dashboard Streamlit:**
  ```powershell
  .\.venv\Scripts\streamlit.exe run app/miravec_app.py
  ```
  Acesse o menu **Assistente IA** após o login.

- **Pelo cliente de teste (terminal):**
  ```powershell
  .\.venv\Scripts\python.exe -m mcp_server.cliente_teste
  ```

- **Pelo MCP Inspector (navegador):**
  ```powershell
  .\.venv\Scripts\fastmcp.exe dev inspector mcp_server/servidor.py
  ```

- **Conectar no Claude Desktop ou VS Code (`stdio`):**
  ```json
  {
    "mcpServers": {
      "miravec-mcp": {
        "command": "C:\\caminho\\do\\projeto\\.venv\\Scripts\\python.exe",
        "args": ["-m", "mcp_server.servidor"]
      }
    }
  }
  ```
