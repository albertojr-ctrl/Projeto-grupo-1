"""auth.py -- login, perfis e permissoes do app do MIRAVEC.

Regras de seguranca:
  * senha guardada so como hash bcrypt (custo 12); nunca em texto;
  * a mesma mensagem para e-mail inexistente e senha errada, e o mesmo tempo
    de resposta (compara contra um hash falso), para nao revelar quem tem conta;
  * 5 falhas seguidas bloqueiam o e-mail por 15 minutos;
  * senha criada pelo gestor e provisoria: o usuario troca no primeiro acesso;
  * o recorte de dados (distrito, bairros) e aplicado no servidor, a partir do
    perfil gravado no banco, nunca a partir do que a tela envia;
  * o modo visitante entra por botao, sem conta e sem senha, e so le: nao cria
    usuario, nao grava nada no banco da GEVACZ, nao ve a pagina de usuarios e
    recebe as armadilhas em posicao aproximada (LGPD). Por isso pode ficar ligado
    no app publicado. MIRAVEC_DEMO=0 desliga o acesso;
  * as contas @miravec.demo que existirem (criar_usuarios.py --demo) sao
    compartilhadas: ninguem consegue troca-las, redefini-las ou desativa-las.
"""

from __future__ import annotations

import os
import secrets
import string
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import bcrypt

from armazenamento import Armazenamento, agora

PERFIS = {
    "gestor": "Gestor da GEVACZ",
    "gerente_ds": "Gerente de distrito",
    "agente": "Agente de campo",
}
DISTRITOS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]

TENTATIVAS_MAX = 5
BLOQUEIO_MIN = 15
SENHA_MIN = 8
_HASH_FALSO = bcrypt.hashpw(b"nao-existe", bcrypt.gensalt(12))

DOMINIO_DEMO = "@miravec.demo"
CONTAS_DEMO = [
    ("gestor@miravec.demo", "Gestor (demonstração)", "gestor", None, None),
    ("gerente.ds6@miravec.demo", "Gerente do DS VI (demonstração)", "gerente_ds", "VI", None),
    ("agente.boaviagem@miravec.demo", "Agente de Boa Viagem (demonstração)", "agente", "VI", ["BOA VIAGEM"]),
]


class ContaDeDemonstracao(ValueError):
    """Acao que mudaria uma conta de demonstracao e trancaria quem vem depois."""


@dataclass(frozen=True)
class Usuario:
    email: str
    nome: str
    perfil: str
    ds: str | None = None
    bairros: tuple[str, ...] = field(default_factory=tuple)
    trocar_senha: bool = False
    visitante: bool = False     # modo visitante: sem conta, so leitura, nada gravado

    @property
    def perfil_nome(self) -> str:
        return PERFIS[self.perfil]

    @property
    def area(self) -> str:
        if self.perfil == "gestor":
            return "Recife inteiro"
        if self.perfil == "gerente_ds":
            return f"DS {self.ds}"
        return ", ".join(b.title() for b in self.bairros) or "nenhum bairro atribuído"


class ErroLogin(Exception):
    pass


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt(12)).decode("ascii")


def validar_senha_nova(senha: str) -> str | None:
    """Devolve a mensagem de erro, ou None se a senha serve."""
    if len(senha) < SENHA_MIN:
        return f"A senha precisa de pelo menos {SENHA_MIN} caracteres."
    if senha.isdigit() or senha.isalpha():
        return "Misture letras e números."
    return None


def senha_provisoria() -> str:
    alfabeto = string.ascii_letters + string.digits
    while True:
        s = "".join(secrets.choice(alfabeto) for _ in range(12))
        if validar_senha_nova(s) is None:
            return s


def _normalizar_email(email: str) -> str:
    return email.strip().lower()


def _de_linha(r: dict) -> Usuario:
    bairros = tuple(b for b in (r.get("bairros") or "").split(";") if b)
    return Usuario(email=r["email"], nome=r["nome"], perfil=r["perfil"], ds=r.get("ds"),
                   bairros=bairros, trocar_senha=bool(r.get("trocar_senha")))


def bloqueado(banco: Armazenamento, email: str) -> bool:
    """5 falhas desde o ultimo sucesso, dentro dos ultimos 15 minutos."""
    limite = (datetime.now(timezone.utc) - timedelta(minutes=BLOQUEIO_MIN)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    eventos = banco.consultar(
        "SELECT evento FROM miravec_acessos WHERE email = ? AND quando >= ? ORDER BY quando DESC",
        (email, limite))
    falhas = 0
    for e in eventos:
        if e["evento"] == "sucesso":
            break
        if e["evento"] == "falha":
            falhas += 1
    return falhas >= TENTATIVAS_MAX


def entrar(banco: Armazenamento, email: str, senha: str) -> Usuario:
    email = _normalizar_email(email)
    if bloqueado(banco, email):
        banco.executar("INSERT INTO miravec_acessos VALUES (?, ?, ?)", (email, agora(), "bloqueado"))
        raise ErroLogin(f"Muitas tentativas. Tente de novo em {BLOQUEIO_MIN} minutos.")
    linhas = banco.consultar("SELECT * FROM miravec_usuarios WHERE email = ?", (email,))
    r = linhas[0] if linhas else None
    hash_guardado = r["senha_hash"].encode("ascii") if r else _HASH_FALSO
    ok = bcrypt.checkpw(senha.encode("utf-8"), hash_guardado)
    if not (r and ok and r["ativo"]):
        banco.executar("INSERT INTO miravec_acessos VALUES (?, ?, ?)", (email, agora(), "falha"))
        raise ErroLogin("E-mail ou senha incorretos.")
    banco.executar("INSERT INTO miravec_acessos VALUES (?, ?, ?)", (email, agora(), "sucesso"))
    banco.executar("UPDATE miravec_usuarios SET ultimo_login = ? WHERE email = ?", (agora(), email))
    return _de_linha(r)


def recarregar(banco: Armazenamento, email: str) -> Usuario | None:
    """Le de novo do banco: se o gestor desativou ou mudou o perfil, vale na hora."""
    r = banco.consultar("SELECT * FROM miravec_usuarios WHERE email = ? AND ativo = 1", (email,))
    return _de_linha(r[0]) if r else None


def trocar_senha(banco: Armazenamento, email: str, atual: str, nova: str) -> None:
    if eh_demo(email):
        raise ErroLogin("A conta de demonstração não troca de senha: ela é compartilhada.")
    r = banco.consultar("SELECT senha_hash FROM miravec_usuarios WHERE email = ?", (email,))
    if not r or not bcrypt.checkpw(atual.encode("utf-8"), r[0]["senha_hash"].encode("ascii")):
        raise ErroLogin("A senha atual está errada.")
    erro = validar_senha_nova(nova)
    if erro:
        raise ErroLogin(erro)
    if nova == atual:
        raise ErroLogin("A senha nova precisa ser diferente da atual.")
    banco.executar("UPDATE miravec_usuarios SET senha_hash = ?, trocar_senha = 0 WHERE email = ?",
                   (hash_senha(nova), email))


def criar_usuario(banco: Armazenamento, email: str, nome: str, perfil: str,
                  ds: str | None = None, bairros: list[str] | None = None,
                  senha: str | None = None, criado_por: str | None = None,
                  trocar: bool = True) -> str:
    """Cria o usuario e devolve a senha (provisoria, se nao foi informada)."""
    email = _normalizar_email(email)
    if perfil not in PERFIS:
        raise ValueError(f"perfil invalido: {perfil}")
    if "@" not in email or not nome.strip():
        raise ValueError("Informe nome e e-mail válidos.")
    if perfil == "gerente_ds" and ds not in DISTRITOS:
        raise ValueError("O gerente de distrito precisa de um distrito.")
    if perfil == "agente" and not bairros:
        raise ValueError("O agente de campo precisa de pelo menos um bairro.")
    if banco.consultar("SELECT 1 FROM miravec_usuarios WHERE email = ?", (email,)):
        raise ValueError("Já existe um usuário com esse e-mail.")
    senha = senha or senha_provisoria()
    erro = validar_senha_nova(senha)
    if erro:
        raise ValueError(erro)
    banco.executar(
        "INSERT INTO miravec_usuarios (email, nome, perfil, ds, bairros, senha_hash, trocar_senha, "
        "ativo, criado_em, criado_por) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
        (email, nome.strip(), perfil,
         ds if perfil != "gestor" else None,
         ";".join(b.upper() for b in bairros) if perfil == "agente" and bairros else None,
         hash_senha(senha), 1 if trocar else 0, agora(), criado_por))
    return senha


def redefinir_senha(banco: Armazenamento, email: str) -> str:
    if eh_demo(email):
        raise ContaDeDemonstracao("A conta de demonstração não tem senha para redefinir.")
    senha = senha_provisoria()
    banco.executar("UPDATE miravec_usuarios SET senha_hash = ?, trocar_senha = 1 WHERE email = ?",
                   (hash_senha(senha), email))
    return senha


def definir_ativo(banco: Armazenamento, email: str, ativo: bool) -> None:
    if eh_demo(email) and not ativo:
        raise ContaDeDemonstracao("A conta de demonstração não pode ser desativada aqui; "
                                  "para tirar o acesso de demonstração, use MIRAVEC_DEMO=0.")
    banco.executar("UPDATE miravec_usuarios SET ativo = ? WHERE email = ?", (1 if ativo else 0, email))


def listar_usuarios(banco: Armazenamento) -> list[dict]:
    return banco.consultar(
        "SELECT email, nome, perfil, ds, bairros, ativo, trocar_senha, criado_em, ultimo_login "
        "FROM miravec_usuarios ORDER BY perfil, nome")


# --- Modo visitante -------------------------------------------------------------

def demo_ligado() -> bool:
    """O modo visitante. Ligado por padrao: MIRAVEC_DEMO=0 desliga."""
    return os.environ.get("MIRAVEC_DEMO", "1").strip().lower() not in ("0", "false", "nao", "não")


def eh_demo(email: str | None) -> bool:
    return bool(email) and _normalizar_email(email).endswith(DOMINIO_DEMO)


# Todos os visitantes usam este e-mail: e ele que conta a cota compartilhada do Assistente IA.
# Nao existe conta com ele no banco, e o dominio @miravec.demo nao recebe e-mail.
EMAIL_VISITANTE = "visitante" + DOMINIO_DEMO

# As tres perspectivas que o visitante pode escolher: os mesmos recortes dos perfis reais.
PERSPECTIVAS_VISITANTE = {
    "gestor": ("Gestor", "Recife inteiro", None, ()),
    "gerente_ds": ("Gerente", "DS VI", "VI", ()),
    "agente": ("Agente", "Boa Viagem", "VI", ("BOA VIAGEM",)),
}


def entrar_visitante(perfil: str) -> Usuario:
    """Entra sem conta. Nao le nem grava o banco de usuarios: o visitante so existe na sessao."""
    if not demo_ligado():
        raise ErroLogin("O modo visitante está desligado neste servidor.")
    if perfil not in PERSPECTIVAS_VISITANTE:
        raise ErroLogin("Perspectiva de visitante desconhecida.")
    papel, _, ds, bairros = PERSPECTIVAS_VISITANTE[perfil]
    return Usuario(email=EMAIL_VISITANTE, nome=f"Visitante ({papel.lower()})", perfil=perfil,
                   ds=ds, bairros=bairros, visitante=True)


# --- Cota diária do Assistente IA ---------------------------------------------

LIMITE_IA_DIA_PADRAO = 20
LIMITE_IA_VISITANTE_PADRAO = 20
EVENTO_IA = "ia_pergunta"


def _limite(variavel: str, padrao: int) -> int:
    bruto = os.environ.get(variavel, str(padrao)).strip()
    try:
        v = int(bruto)
        return v if v >= 0 else padrao
    except ValueError:
        return padrao


def limite_ia_dia() -> int:
    """Perguntas por dia de cada conta. 0 tira o limite."""
    return _limite("MIRAVEC_IA_LIMITE_DIA", LIMITE_IA_DIA_PADRAO)


def limite_ia_visitante() -> int:
    """Perguntas por dia de TODOS os visitantes somados. 0 desliga o Assistente para visitantes:
    sem conta, ninguem responde pelo custo, entao aqui zero nao pode significar "sem limite"."""
    return _limite("MIRAVEC_IA_LIMITE_VISITANTE", LIMITE_IA_VISITANTE_PADRAO)


def ia_liberada(usuario: Usuario) -> bool:
    return not usuario.visitante or limite_ia_visitante() > 0


def limite_ia(usuario: Usuario) -> int:
    """O limite que vale para este usuario: 0 = sem limite (so para quem tem conta)."""
    return limite_ia_visitante() if usuario.visitante else limite_ia_dia()


def uso_ia_hoje(banco: Armazenamento, email: str) -> int:
    inicio_dia = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00.000000Z")
    res = banco.consultar(
        "SELECT COUNT(*) AS total FROM miravec_acessos WHERE email = ? AND evento = ? AND quando >= ?",
        (_normalizar_email(email), EVENTO_IA, inicio_dia),
    )
    return int(res[0]["total"]) if res else 0


def registrar_uso_ia(banco: Armazenamento, email: str) -> None:
    banco.executar(
        "INSERT INTO miravec_acessos VALUES (?, ?, ?)",
        (_normalizar_email(email), agora(), EVENTO_IA),
    )


# --- O que cada perfil pode ver ------------------------------------------------

PAGINAS_POR_PERFIL = {
    "gestor":     ["visao", "mapa", "distancia", "instalar", "eficacia", "cadastro", "contexto", "pendencias", "qualidade", "assistente", "usuarios", "conta"],
    "gerente_ds": ["visao", "mapa", "distancia", "instalar", "eficacia", "cadastro", "contexto", "pendencias", "qualidade", "assistente", "conta"],
    "agente":     ["area", "mapa", "cadastro", "pendencias", "assistente", "conta"],
}


# Paginas que mudam o banco de usuarios: o visitante nao tem conta, entao nao as ve nunca.
PAGINAS_SO_COM_CONTA = {"usuarios"}


def paginas(usuario: Usuario) -> list[str]:
    return [p for p in PAGINAS_POR_PERFIL[usuario.perfil]
            if not (usuario.visitante and p in PAGINAS_SO_COM_CONTA)]


def pode_ver(usuario: Usuario, pagina: str) -> bool:
    return pagina in paginas(usuario)
