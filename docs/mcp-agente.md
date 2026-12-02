# Servidor MCP e Assistente IA do MIRAVEC

Seguindo a **Aula 11** (*FastMCP + Neon/PostgreSQL + SDK compatível com OpenAI*), o MIRAVEC expõe seus dados por meio de um servidor MCP em [`src/mcp_server/`](../src/mcp_server/) usando **DeepSeek** (`deepseek-v4.1-flash-1017`) como modelo padrão, integrado ao dashboard Streamlit na página **Assistente IA**.

## Estrutura (espelhando a Aula 11)

- **`src/mcp_server/banco.py`** — Camada de dados **somente leitura**:
  - `BancoNeon`: conecta ao PostgreSQL (Neon) com `conexao.read_only = True`, consultas parametrizadas (`%s`) e oculta tabelas de autenticação (`miravec_usuarios`, `miravec_acessos`).
  - `BancoComLimite(BancoNeon)`: herança + polimorfismo que limita `consultar()` a no máximo `limite` linhas (padrão `50`).
  - `BancoSQLite`, `BancoSQLiteComLimite` e `BancoRecortadoSQLite`: mesma interface sobre `data/processed/miravec.sqlite` (`?mode=ro` + `PRAGMA query_only = ON`) com isolamento por perfil (`gerente_ds` e `agente`) no dashboard.
- **`src/mcp_server/assistente.py`** — Classe `AssistenteGPT`:
  - Composição com `OpenAI(api_key=..., base_url="https://api.deepseek.com")`.
  - Modelo padrão `deepseek-v4.1-flash-1017` (configurável via `MODELO` no `.env.local`).
  - Métodos da Aula 11: `perguntar()`, `gerar_sql()` e `explicar_resultado()`.
- **`src/mcp_server/servidor.py`** — Servidor `FastMCP` com 5 ferramentas `@mcp.tool`:
  1. `listar_tabelas() -> list[str]`
  2. `descrever_tabela(tabela: str) -> list[dict]`
  3. `contar_linhas(tabela: str) -> int` (valida contra `listar_tabelas()` para evitar SQL Injection)
  4. `executar_select(sql: str) -> list[dict]`
  5. `perguntar_ao_banco(pergunta: str) -> dict`
- **`src/mcp_server/cliente_teste.py`** — Cliente de terminal com `fastmcp.Client(mcp)`.

## Variáveis no `.env.local` (nunca fazer commit)

```env
# Opcional para o servidor MCP ler o Neon em vez do SQLite local:
# NEON="postgresql://usuario:senha@host.neon.tech/neondb?sslmode=require"

DEEPSEEK_API_KEY="sk-..."
LLM_BASE_URL="https://api.deepseek.com"
MODELO="deepseek-v4.1-flash-1017"
```

*(Também aceita `GPT` / `OPENAI_API_KEY` caso queira trocar de provedor.)*

## Como rodar e testar

```powershell
# Pelo dashboard Streamlit:
streamlit run streamlit_app.py

# Pelo cliente de teste no terminal:
python src/mcp_server/cliente_teste.py

# Pelo MCP Inspector no navegador:
fastmcp dev inspector src/mcp_server/servidor.py

# Via stdio (Claude Desktop / VS Code):
python src/mcp_server/servidor.py
```
