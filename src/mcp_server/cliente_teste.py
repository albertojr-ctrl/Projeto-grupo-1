"""Cliente de teste no terminal para o servidor MCP do MIRAVEC (Aula 11)."""

from __future__ import annotations

import asyncio

from fastmcp import Client

try:
    from .servidor import mcp
except ImportError:
    from servidor import mcp


async def main() -> None:
    async with Client(mcp) as cliente:
        ferramentas = await cliente.list_tools()
        print("Ferramentas disponíveis:")
        for ferramenta in ferramentas:
            print(f" - {ferramenta.name}: {ferramenta.description}")

        tabelas = await cliente.call_tool("listar_tabelas", {})
        print("\nTabelas:", tabelas.data)

        pergunta = input("\nFaça uma pergunta sobre o banco (ou Enter para sair): ").strip()
        if pergunta:
            resultado = await cliente.call_tool("perguntar_ao_banco", {"pergunta": pergunta})
            print("\nSQL gerado:", resultado.data["sql"])
            print("Resposta:", resultado.data["resposta"])


if __name__ == "__main__":
    asyncio.run(main())
