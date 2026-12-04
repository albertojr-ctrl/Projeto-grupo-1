"""auth.py -- login, perfis e permissoes do app do MIRAVEC.

Regras de seguranca:
  * senha guardada so como hash bcrypt (custo 12); nunca em texto;
  * a mesma mensagem para e-mail inexistente e senha errada, e o mesmo tempo
    de resposta (compara contra um hash falso), para nao revelar quem tem conta;
  * 5 falhas seguidas bloqueiam o e-mail por 15 minutos;
  * senha criada pelo gestor e provisoria: o usuario troca no primeiro acesso;
  * o recorte de dados (distrito, bairros) e aplicado no servidor, a partir do
    perfil gravado no banco, nunca a partir do que a tela envia;
  * as tres contas de demonstracao (@miravec.demo) entram por botao, sem senha,
    e ninguem consegue troca-las, redefini-las ou desativa-las: assim a primeira
    pessoa a entrar nao tranca as outras. MIRAVEC_DEMO=0 desliga o acesso.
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


# --- Acesso de demonstracao ---------------------------------------------------

def demo_ligado() -> bool:
    return os.environ.get("MIRAVEC_DEMO", "1").strip() not in ("0", "false", "nao", "não")


def eh_demo(email: str | None) -> bool:
    return bool(email) and _normalizar_email(email).endswith(DOMINIO_DEMO)


def garantir_demo(banco: Armazenamento) -> None:
    """Cria as contas de demonstracao que faltarem e destrava as que existirem.

    No Streamlit Cloud o disco e temporario: a cada reinicio o SQLite de usuarios
    volta vazio, e e isto que devolve as contas. A senha e aleatoria e ninguem a
    conhece; essas contas so entram pelo botao, com entrar_demo()."""
    if not demo_ligado():
        return
    for email, nome, perfil, ds, bairros in CONTAS_DEMO:
        if banco.consultar("SELECT 1 FROM miravec_usuarios WHERE email = ?", (email,)):
            banco.executar("UPDATE miravec_usuarios SET ativo = 1, trocar_senha = 0 WHERE email = ?", (email,))
        else:
            criar_usuario(banco, email, nome, perfil, ds, bairros, senha=senha_provisoria(),
                          criado_por="acesso de demonstração", trocar=False)


def entrar_demo(banco: Armazenamento, email: str) -> Usuario:
    if not demo_ligado() or not eh_demo(email):
        raise ErroLogin("Acesso de demonstração desligado.")
    garantir_demo(banco)
    r = banco.consultar("SELECT * FROM miravec_usuarios WHERE email = ?", (_normalizar_email(email),))
    if not r:
        raise ErroLogin("Conta de demonstração não encontrada.")
    banco.executar("INSERT INTO miravec_acessos VALUES (?, ?, ?)", (email, agora(), "sucesso-demo"))
    banco.executar("UPDATE miravec_usuarios SET ultimo_login = ? WHERE email = ?", (agora(), email))
    return _de_linha(r[0])


# --- Cota diária do Assistente IA ---------------------------------------------

LIMITE_IA_DIA_PADRAO = 20
EVENTO_IA = "ia_pergunta"


def limite_ia_dia() -> int:
    bruto = os.environ.get("MIRAVEC_IA_LIMITE_DIA", str(LIMITE_IA_DIA_PADRAO)).strip()
    try:
        v = int(bruto)
        return v if v >= 0 else LIMITE_IA_DIA_PADRAO
    except ValueError:
        return LIMITE_IA_DIA_PADRAO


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


def pode_ver(usuario: Usuario, pagina: str) -> bool:
    return pagina in PAGINAS_POR_PERFIL[usuario.perfil]
