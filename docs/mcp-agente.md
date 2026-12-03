# Servidor MCP e Assistente IA do MIRAVEC

Seguindo a **Aula 11** (*FastMCP + Neon/PostgreSQL*), o MIRAVEC expõe seus dados por meio de um servidor MCP em [`src/mcp_server/`](../src/mcp_server/) usando a API da **DeepSeek** (`deepseek-v4.1-flash-1017`) como modelo padrão, integrado ao dashboard Streamlit na página **Assistente IA**.

## Estrutura (espelhando a Aula 11)

- **`src/mcp_server/banco.py`** — Camada de dados **somente leitura** (veja [Segurança](#segurança-o-que-garante-a-leitura)):
  - `BancoNeon`: conecta ao PostgreSQL (Neon) só com um papel de leitura (`NEON_LEITURA`), cada consulta como comando preparado numa transação somente leitura, com 15 s no máximo.
  - `BancoComLimite(BancoNeon)`: herança + polimorfismo que limita `consultar()` a no máximo `limite` linhas (padrão `50`).
  - `BancoSQLite`, `BancoSQLiteComLimite` e `BancoRecortadoSQLite`: mesma interface sobre `data/processed/miravec.sqlite` (`?mode=ro`, `PRAGMA query_only = ON` e um autorizador que só deixa ler) com isolamento por perfil (`gerente_ds` e `agente`) no dashboard.
- **`src/mcp_server/assistente.py`** — Classe `AssistenteDeepSeek`:
  - Chama a API REST da DeepSeek (`POST /chat/completions`) direto, com a biblioteca padrão do Python (`urllib`), sem o SDK da OpenAI.
  - Modelo padrão `deepseek-v4.1-flash-1017` (configurável via `MODELO` no `.env.local`); endereço da API em `DEEPSEEK_BASE_URL` ou `LLM_BASE_URL` (padrão `https://api.deepseek.com`).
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
# Opcional: o MCP e o Assistente IA leem o Neon em vez do SQLite local,
# SÓ com o papel de leitura (seção abaixo). Sem esta linha, os dois usam o miravec.sqlite.
# NEON_LEITURA="postgresql://miravec_leitura:senha@host.neon.tech/neondb?sslmode=require"

DEEPSEEK_API_KEY="sk-..."
LLM_BASE_URL="https://api.deepseek.com"
MODELO="deepseek-v4.1-flash-1017"
```

*(A chave também pode ficar em `DEEPSEEK`. Se `DEEPSEEK_BASE_URL` e `LLM_BASE_URL` estiverem definidas, vale a primeira.)*

## Neon: criar o papel de leitura

O `DATABASE_URL` do `.env.local` é do dono do banco: ele escreve em tudo e lê
`miravec_usuarios` (os hashes das senhas). Por isso o MCP e o Assistente IA **não** usam
essa URL. Eles usam um papel que só lê, criado uma vez no **SQL Editor** do Neon. Não crie o
papel pela tela de *Roles*, porque os papéis criados ali entram no grupo `neon_superuser`,
que tem privilégios amplos.

```sql
-- 1. O papel (troque a senha por uma longa e aleatória)
CREATE ROLE miravec_leitura WITH LOGIN PASSWORD 'troque-por-uma-senha-longa';

-- 2. Pode ler as tabelas do schema public...
GRANT USAGE ON SCHEMA public TO miravec_leitura;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO miravec_leitura;

-- 3. ...menos as de login (rode depois que o app já criou essas tabelas no Neon)
REVOKE SELECT ON miravec_usuarios, miravec_acessos FROM miravec_leitura;

-- 4. Trava extra: toda transação desse papel é somente leitura
ALTER ROLE miravec_leitura SET default_transaction_read_only = on;
```

Depois, no `.env.local`, `NEON_LEITURA` com o mesmo host do `DATABASE_URL_UNPOOLED`, trocando
usuário e senha pelos do papel novo.

**Tabela nova no Neon** (por exemplo, depois de uma carga do ETL): rode os passos 2 e 3 de
novo. Até lá, o papel não enxerga a tabela nova. Isso é de propósito: nenhuma tabela fica
legível para a IA sem alguém liberar.

## Segurança: o que garante a leitura

O SQL que chega ao banco é escrito pela IA ou digitado na caixa "Testar comando SQL" do app.
Por isso, quem garante a leitura é o banco, não o texto do SQL:

| Onde | Trava | O que ela impede |
|---|---|---|
| Neon | O MIRAVEC confere os privilégios do papel antes de usar a URL e a recusa se o papel puder alterar alguma tabela, ler as tabelas de login ou for superusuário | Usar por engano a URL do dono do banco |
| Neon | Cada consulta vai como comando preparado (`prepare=True`), que o Postgres recusa se tiver mais de um comando | `SET TRANSACTION READ WRITE; DELETE ...`, que passaria pela transação somente leitura |
| Neon | Transação somente leitura e `statement_timeout` de 15 s | Escrita num comando só; consulta que trava o banco |
| SQLite | Autorizador (`sqlite3.set_authorizer`) que só deixa ler | `ATTACH` de outro arquivo (o agente lendo o banco inteiro ou os hashes de `data/app/`), `PRAGMA query_only = OFF`, `VACUUM INTO`, escrita, leitura de `miravec_usuarios` e `miravec_acessos` |

Os testes estão em `tests/mcp/`. O teste com um Postgres de verdade roda com
`MIRAVEC_TESTE_PG` definida, como o teste de bloqueio do app.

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
