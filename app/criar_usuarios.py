"""criar_usuarios.py -- cria o primeiro gestor (e, se quiser, usuarios de demonstracao).

    python app/criar_usuarios.py --gestor gestor@recife.pe.gov.br "Nome do Gestor"
    python app/criar_usuarios.py --demo

O primeiro gestor sai com uma senha provisoria, mostrada uma vez so; ele troca
no primeiro acesso e cria os outros usuarios pela pagina "Usuarios" do app.

--demo cria tres contas de exemplo, uma por perfil, todas com a mesma senha
provisoria impressa no fim (cada uma troca no primeiro acesso). Use so para
apresentar; desative-as depois pela pagina "Usuarios".
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import auth  # noqa: E402
from armazenamento import Armazenamento  # noqa: E402

DEMO = [
    ("gestor@miravec.demo", "Gestor (demonstração)", "gestor", None, None),
    ("gerente.ds6@miravec.demo", "Gerente do DS VI (demonstração)", "gerente_ds", "VI", None),
    ("agente.boaviagem@miravec.demo", "Agente de Boa Viagem (demonstração)", "agente", "VI", ["BOA VIAGEM"]),
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gestor", nargs=2, metavar=("EMAIL", "NOME"), help="cria um gestor")
    p.add_argument("--demo", action="store_true", help="cria as tres contas de demonstracao")
    a = p.parse_args()
    if not a.gestor and not a.demo:
        p.print_help()
        sys.exit(1)

    banco = Armazenamento()
    print(f"Usuarios gravados em: {banco.onde}\n")
    if a.gestor:
        try:
            senha = auth.criar_usuario(banco, a.gestor[0], a.gestor[1], "gestor", criado_por="criar_usuarios.py")
            print(f"Gestor criado: {a.gestor[0]}\nSenha provisoria (mostrada so agora): {senha}\n")
        except ValueError as e:
            print(f"Nao criado: {e}")
    if a.demo:
        senha = auth.senha_provisoria()
        for email, nome, perfil, ds, bairros in DEMO:
            try:
                auth.criar_usuario(banco, email, nome, perfil, ds, bairros, senha=senha,
                                   criado_por="criar_usuarios.py --demo")
                print(f"  {auth.PERFIS[perfil]:<22} {email}")
            except ValueError as e:
                print(f"  {email}: {e}")
        print(f"\nSenha provisoria das contas de demonstracao: {senha}")
        print("Cada conta troca a senha no primeiro acesso.")


if __name__ == "__main__":
    main()
