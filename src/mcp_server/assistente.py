"""Assistente DeepSeek para geração de SQL e interpretação de dados do MIRAVEC."""

import os
# A API oficial da DeepSeek segue o protocolo OpenAI; usa-se o SDK openai com base_url=URL_DEEPSEEK
from openai import OpenAI

MODELO_PADRAO = "deepseek-v4.1-flash-1017"
URL_DEEPSEEK = "https://api.deepseek.com"


class AssistenteDeepSeek:
    """Usa a API da DeepSeek (protocolo compatível OpenAI) para gerar SQL e explicar resultados."""

    def __init__(self, chave_api, modelo=None, base_url=None, cliente=None):
        self.modelo = modelo or os.getenv("MODELO") or MODELO_PADRAO
        if cliente is not None:
            self.cliente = cliente
            return
        if base_url is None:
            base_url = os.getenv("LLM_BASE_URL") or (URL_DEEPSEEK if "deepseek" in self.modelo.lower() else None)
        self.cliente = OpenAI(api_key=chave_api, base_url=base_url) if base_url else OpenAI(api_key=chave_api)

    def perguntar(self, instrucao, pergunta):
        """Envia uma pergunta ao modelo e devolve o texto da resposta."""
        resposta = self.cliente.chat.completions.create(
            model=self.modelo,
            messages=[
                {"role": "system", "content": instrucao},
                {"role": "user", "content": pergunta},
            ],
        )
        return (resposta.choices[0].message.content or "").strip()

    def gerar_sql(self, pergunta, esquema, dialeto="PostgreSQL", recorte="Recife inteiro"):
        """Transforma uma pergunta em português em um único comando SELECT."""
        instrucao = (
            f"Você é especialista em {dialeto} nos dados do MIRAVEC (GEVACZ Recife, recorte: {recorte}). "
            "Glossário: ovitrampa (OVT) = armadilha de ovos; EDL = estação disseminadora de larvicida; "
            "IPO = positivas / examinadas * 100; IDO = ovos / positivas; ponto quente = quartil mais alto do IDO.\n"
            "Com base nas tabelas abaixo, escreva UM comando SELECT que responda à pergunta. "
            "Responda somente com o SQL, sem explicações e sem ```.\n\n"
            f"Tabelas:\n{esquema}"
        )
        sql = self.perguntar(instrucao, pergunta)
        return sql.replace("```sql", "").replace("```SQL", "").replace("```", "").strip()

    def explicar_resultado(self, pergunta, dados, recorte="Recife inteiro"):
        """Escreve uma resposta curta em português usando apenas os dados retornados pelo banco."""
        instrucao = (
            f"Responda à pergunta do usuário em português do Brasil, de forma curta e objetiva "
            f"(recorte: {recorte}), usando apenas os dados fornecidos. "
            "Se os dados estiverem vazios, diga claramente que não houve registros."
        )
        return self.perguntar(instrucao, f"Pergunta: {pergunta}\nDados: {dados}")
