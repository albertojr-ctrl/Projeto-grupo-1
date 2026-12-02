"""Assistente DeepSeek para geração de SQL e interpretação de dados do MIRAVEC."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODELO_PADRAO = "deepseek-v4.1-flash-1017"
URL_DEEPSEEK = "https://api.deepseek.com"


class AssistenteDeepSeek:
    """Chama diretamente a API REST da DeepSeek para gerar SQL e explicar resultados."""

    def __init__(self, chave_api, modelo=None, base_url=None, enviar=None):
        self.chave_api = chave_api
        self.modelo = modelo or os.getenv("MODELO") or MODELO_PADRAO
        origem = (base_url or os.getenv("DEEPSEEK_BASE_URL") or os.getenv("LLM_BASE_URL") or URL_DEEPSEEK).rstrip("/")
        self.url_chat = origem if origem.endswith("/chat/completions") else f"{origem}/chat/completions"
        self._enviar = enviar or self._requisitar_deepseek

    def _requisitar_deepseek(self, corpo: dict) -> dict:
        dados = json.dumps(corpo).encode("utf-8")
        req = Request(
            self.url_chat,
            data=dados,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.chave_api}",
            },
        )
        try:
            with urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            detalhe = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Erro HTTP {e.code} na API DeepSeek: {detalhe}") from e
        except URLError as e:
            raise RuntimeError(f"Falha ao conectar à API DeepSeek: {e.reason}") from e

    def perguntar(self, instrucao, pergunta):
        """Envia uma pergunta à API DeepSeek e devolve o texto da resposta."""
        corpo = {
            "model": self.modelo,
            "messages": [
                {"role": "system", "content": instrucao},
                {"role": "user", "content": pergunta},
            ],
        }
        resposta = self._enviar(corpo)
        return (resposta["choices"][0]["message"]["content"] or "").strip()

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
