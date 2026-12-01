"""Classe AssistenteGPT (Aula 11): gera SQL somente leitura e explica resultados em português."""

from __future__ import annotations

import os
from typing import Any

MODELO_PADRAO = "gpt-6-luna"


class AssistenteGPT:
    """Encapsula chamadas à API da OpenAI para text-to-SQL e explicação em linguagem natural."""

    def __init__(
        self,
        chave_api: str,
        modelo: str | None = None,
        base_url: str | None = None,
        cliente: Any = None,
    ):
        if cliente is None:
            from openai import OpenAI

            url = base_url if base_url is not None else (os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL"))
            self.cliente = OpenAI(api_key=chave_api, base_url=url) if url else OpenAI(api_key=chave_api)
        else:
            self.cliente = cliente
        self.modelo = modelo or os.getenv("MODELO") or MODELO_PADRAO

    def perguntar(self, instrucao: str, pergunta: str) -> str:
        """Envia uma pergunta ao GPT e devolve o texto da resposta."""
        resposta = self.cliente.chat.completions.create(
            model=self.modelo,
            messages=[
                {"role": "system", "content": instrucao},
                {"role": "user", "content": pergunta},
            ],
        )
        return (resposta.choices[0].message.content or "").strip()

    def gerar_sql(
        self,
        pergunta: str,
        esquema: str,
        dialeto: str = "PostgreSQL",
        recorte: str = "Recife inteiro",
    ) -> str:
        """Transforma uma pergunta em português em um único comando SELECT."""
        instrucao = (
            f"Você é especialista em {dialeto} trabalhando com dados de vigilância do Aedes aegypti "
            f"(MIRAVEC / GEVACZ Recife, recorte: {recorte}).\n"
            "Glossário: ovitrampa (OVT) = armadilha de ovos; EDL = estação disseminadora de larvicida; "
            "IPO = positivas / examinadas * 100; IDO = ovos / positivas; ponto quente = armadilha no "
            "quartil mais alto do IDO nos últimos 90 dias.\n"
            "Com base exclusivamente nas tabelas abaixo, escreva UM comando SELECT que responda à pergunta.\n"
            "Use LIMIT quando a pergunta não pedir uma agregação única. "
            "Responda somente com o SQL, sem explicações e sem blocos ```.\n\n"
            f"Tabelas:\n{esquema}"
        )
        sql = self.perguntar(instrucao, pergunta)
        return sql.replace("```sql", "").replace("```SQL", "").replace("```", "").strip()

    def explicar_resultado(
        self, pergunta: str, dados: Any, recorte: str = "Recife inteiro"
    ) -> str:
        """Escreve uma resposta amigável em português a partir dos dados retornados pelo banco."""
        instrucao = (
            f"Responda à pergunta do usuário em português do Brasil, de forma curta e objetiva "
            f"(recorte: {recorte}), usando apenas os dados fornecidos. "
            "Se os dados estiverem vazios, diga claramente que não houve registros para essa consulta."
        )
        return self.perguntar(instrucao, f"Pergunta: {pergunta}\nDados: {dados}")
