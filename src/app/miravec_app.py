"""miravec_app.py -- app do MIRAVEC com login e perfis de usuario.

    streamlit run app/miravec_app.py

O produto do MIRAVEC: cada pessoa entra com o seu e-mail e ve so o seu trabalho,
no seu recorte. Os dados vem do pipeline (python -m pipeline).

    Gestor da GEVACZ      Recife inteiro: visao geral, mapa, onde instalar, contexto, pendencias, usuarios
    Gerente de distrito   o seu DS: visao geral, mapa, onde instalar, contexto, pendencias
    Agente de campo       os seus bairros: as armadilhas da area, o mapa e o que conferir na origem
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

_DIR_APP = Path(__file__).resolve().parent
_DIR_SRC = _DIR_APP.parent
if str(_DIR_APP) not in sys.path:
    sys.path.insert(0, str(_DIR_APP))
if str(_DIR_SRC) not in sys.path:
    sys.path.insert(0, str(_DIR_SRC))

import auth  # noqa: E402
import dados  # noqa: E402
import preparo  # noqa: E402
from armazenamento import Armazenamento, agora, ler_env_local  # noqa: E402
from mcp_server.assistente import MODELO_PADRAO, AssistenteDeepSeek  # noqa: E402
from mcp_server.banco import BancoComLimite, BancoRecortadoSQLite  # noqa: E402

INATIVIDADE_S = 30 * 60
STATUS = ["conferida: está certa na origem", "corrigida na planilha", "não consegui conferir"]

st.set_page_config(page_title="MIRAVEC", page_icon=":material/pest_control:", layout="wide")


@st.cache_resource
def banco() -> Armazenamento:
    return Armazenamento()


def usuario_atual() -> auth.Usuario | None:
    u = st.session_state.get("usuario")
    if not u:
        return None
    if time.time() - st.session_state.get("ultimo_uso", 0) > INATIVIDADE_S:
        sair("Sessão encerrada depois de 30 minutos sem uso. Entre de novo.")
        return None
    if u.visitante:
        # o visitante nao tem conta para reler; se o modo visitante foi desligado, sai
        if not auth.demo_ligado():
            sair("O modo visitante foi desligado neste servidor.")
            return None
    else:
        # perfil e ativo relidos do banco: desativar ou mudar o perfil vale na hora
        u = auth.recarregar(banco(), u.email)
        if not u:
            sair("Seu acesso foi desativado.")
            return None
    st.session_state.usuario = u
    st.session_state.ultimo_uso = time.time()
    return u


def sair(aviso: str | None = None) -> None:
    st.session_state.clear()
    if aviso:
        st.session_state.aviso = aviso


COLUNAS_CONFERENCIA = ["chave", "status", "nota", "email", "quando"]


def conferencias(u: auth.Usuario) -> pd.DataFrame:
    gravadas = pd.DataFrame(banco().consultar("SELECT chave, status, nota, email, quando FROM miravec_conferencias"),
                            columns=COLUNAS_CONFERENCIA)
    if not u.visitante:
        return gravadas
    # O visitante ve que a equipe ja conferiu, mas nao quem foi nem o que escreveu.
    # As respostas dele ficam so na sessao e somem quando ele sai.
    gravadas = gravadas.assign(email="equipe da GEVACZ", nota="")
    proprias = pd.DataFrame(st.session_state.get("conferencias_visitante", []), columns=COLUNAS_CONFERENCIA)
    if proprias.empty:
        return gravadas
    return (pd.concat([gravadas, proprias], ignore_index=True)
            .drop_duplicates("chave", keep="last").reset_index(drop=True))


# --- Telas de acesso -----------------------------------------------------------

def tela_login() -> None:
    _, meio, _ = st.columns([1, 1.2, 1])
    with meio:
        st.title("MIRAVEC")
        st.caption("Ovitrampas e estações disseminadoras · GEVACZ Recife")
        if st.session_state.get("aviso"):
            st.info(st.session_state.pop("aviso"))
        if auth.demo_ligado():
            st.markdown("**Conhecer sem conta: modo visitante**")
            st.caption("Escolha de que ponto de vista quer ver o app. É só leitura: nada do que você "
                       "fizer é gravado, e as armadilhas aparecem em posição aproximada.")
            perspectivas = auth.PERSPECTIVAS_VISITANTE
            colunas = st.columns(len(perspectivas))
            for col, (perfil, (papel, recorte, _, _)) in zip(colunas, perspectivas.items()):
                if col.button(f"{papel}  \n{recorte}", key=f"visitante_{perfil}", use_container_width=True):
                    try:
                        st.session_state.usuario = auth.entrar_visitante(perfil)
                        st.session_state.ultimo_uso = time.time()
                        st.rerun()
                    except auth.ErroLogin as e:
                        st.error(str(e))
            st.markdown("**Ou entre com a sua conta**")
        with st.form("login"):
            email = st.text_input("E-mail", autocomplete="username")
            senha = st.text_input("Senha", type="password", autocomplete="current-password")
            if st.form_submit_button("Entrar", type="primary", use_container_width=True):
                try:
                    st.session_state.usuario = auth.entrar(banco(), email, senha)
                    st.session_state.ultimo_uso = time.time()
                    st.rerun()
                except auth.ErroLogin as e:
                    st.error(str(e))
        st.caption("Esqueceu a senha? Peça ao gestor da GEVACZ para redefinir.")


def tela_trocar_senha(u: auth.Usuario, obrigatoria: bool) -> None:
    st.header("Trocar a senha")
    if obrigatoria:
        st.warning("Esta é uma senha provisória. Crie a sua para continuar.")
    with st.form("troca"):
        atual = st.text_input("Senha atual", type="password", autocomplete="current-password")
        nova = st.text_input(f"Senha nova (mínimo {auth.SENHA_MIN} caracteres, letras e números)",
                             type="password", autocomplete="new-password")
        repete = st.text_input("Repita a senha nova", type="password", autocomplete="new-password")
        if st.form_submit_button("Salvar", type="primary"):
            if nova != repete:
                st.error("As duas senhas novas não são iguais.")
            else:
                try:
                    auth.trocar_senha(banco(), u.email, atual, nova)
                    st.success("Senha trocada.")
                    st.session_state.usuario = auth.recarregar(banco(), u.email)
                    time.sleep(0.8)
                    st.rerun()
                except auth.ErroLogin as e:
                    st.error(str(e))


# --- Páginas -------------------------------------------------------------------

def tracos(df: pd.DataFrame) -> pd.DataFrame:
    """So para mostrar: celula de texto vazia vira um traco em vez de "None". Numeros ficam como estao."""
    df = df.copy()
    for c in df.columns:
        # no pandas 3 texto e "str", no 2 era object: os dois contam
        if pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_string_dtype(df[c]):
            df[c] = df[c].where(df[c].notna() & (df[c].astype(str).str.strip() != ""), "—")
    return df


def num(x, casas=0):
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pagina_visao() -> None:
    u = st.session_state.usuario
    st.header("Visão geral" if u.perfil == "gestor" else f"Meu distrito: DS {u.ds}")
    st.caption(f"Recorte: {u.area}")
    i = dados.indicadores(u, conferencias(u))
    c = st.columns(4)
    variacao = None
    if i["ido_mes"] and i["ido_ano_anterior"]:
        variacao = f"{(i['ido_mes'] / i['ido_ano_anterior'] - 1) * 100:+.0f}% contra {i['mes_anterior']}".replace(".", ",")
    c[0].metric(f"IDO de {i['mes']}", num(i["ido_mes"]), variacao, delta_color="inverse",
                help="Ovos por armadilha positiva no último mês completo, contra o mesmo mês do ano anterior.")
    c[1].metric("Pontos quentes sem EDL", num(i["pontos_quentes_sem_edl"]),
                help="Armadilhas no quartil mais alto do IDO nos últimos 90 dias, sem EDL a até 500 m.")
    c[2].metric("Pendências abertas", num(i["pendencias_abertas"]),
                help="Leituras que precisam ser conferidas na planilha de origem.")
    c[3].metric(f"Sem leitura no {i['ultimo_ciclo']}", num(i["sem_leitura_ultimo_ciclo"]),
                help="Armadilhas fechadas, extraviadas ou sem contagem no último ciclo.")
    s = dados.serie_por_ciclo(u)
    if len(s) > 1:
        import altair as alt

        st.subheader("Como os índices evoluíram")
        base = alt.Chart(s).encode(
            x=alt.X("ciclo_rotulo:N", title=None,
                    sort=list(s.ciclo_rotulo),
                    axis=alt.Axis(labelAngle=-45, labelOverlap=True)))
        g_ido = base.mark_line(color="#3987E5", point=alt.OverlayMarkDef(color="#3987E5", filled=True, size=28)).encode(
            y=alt.Y("ido:Q", title="IDO — ovos por armadilha positiva"),
            tooltip=[alt.Tooltip("ciclo_rotulo:N", title="Ciclo"),
                     alt.Tooltip("ido:Q", format=".0f", title="IDO"),
                     alt.Tooltip("examinadas:Q", format=",.0f", title="Examinadas")])
        g_ipo = base.mark_line(color="#E0703A", point=alt.OverlayMarkDef(color="#E0703A", filled=True, size=28)).encode(
            y=alt.Y("ipo:Q", title="IPO — % de armadilhas com ovo",
                    scale=alt.Scale(domain=[90, 100])),
            tooltip=[alt.Tooltip("ciclo_rotulo:N", title="Ciclo"),
                     alt.Tooltip("ipo:Q", format=".1f", title="IPO %")])
        st.altair_chart(
            alt.vconcat(g_ido.properties(height=200, title="Densidade de ovos (IDO)"),
                        g_ipo.properties(height=140, title="Positividade (IPO), escala de 90 a 100%"))
               .resolve_scale(x="shared"),
            use_container_width=True)
        st.caption(
            "A escala do IPO vai de 90 a 100% de propósito: ele fica preso perto de 98% em todo "
            "o período, então **não serve para distinguir áreas nem para acompanhar o controle**. "
            "Quem se move é o IDO. É um achado que vale para a GEVACZ independente deste projeto."
        )

    b = dados.indices_por_bairro(u)
    if len(b) > 1:
        st.subheader("Onde o IDO está mais alto")
        topo = b.head(15)
        gb = alt.Chart(topo).mark_bar(color="#3987E5").encode(
            x=alt.X("ido:Q", title="IDO — ovos por armadilha positiva"),
            y=alt.Y("bairro:N", title=None, sort=list(topo.bairro)),
            tooltip=[alt.Tooltip("bairro:N", title="Bairro"), alt.Tooltip("ds:N", title="DS"),
                     alt.Tooltip("ido:Q", format=".0f", title="IDO"),
                     alt.Tooltip("ipo:Q", format=".1f", title="IPO %"),
                     alt.Tooltip("examinadas:Q", format=",.0f", title="Leituras")])
        st.altair_chart(gb.properties(height=min(26 * len(topo) + 30, 440)), use_container_width=True)
        st.caption(f"Os 15 bairros de maior densidade de ovos entre os {len(b)} do seu recorte, "
                   "somando todo o período. A lista completa está em **Onde instalar**.")

    at = dados.atraso_digitacao(u)
    if len(at) > 1:
        import altair as alt

        lentos = at[at.dias > 15]
        titulo = (f"{', '.join('DS ' + d for d in lentos.ds)} passam de um ciclo "
                  "entre coleta e digitação") if len(lentos) else \
                 "Nenhum distrito passa de um ciclo entre coleta e digitação"
        st.subheader(titulo)
        ga = alt.Chart(at).mark_bar().encode(
            x=alt.X("dias:Q", title="dias entre a coleta e a digitação (mediana)"),
            y=alt.Y("ds:N", title=None, sort=list(at.ds)),
            color=alt.condition(alt.datum.dias > 15, alt.value("#E0703A"), alt.value("#3987E5")),
            tooltip=[alt.Tooltip("ds:N", title="DS"),
                     alt.Tooltip("dias:Q", format=".0f", title="Dias (mediana)"),
                     alt.Tooltip("leituras:Q", format=",.0f", title="Leituras")])
        regua = alt.Chart(pd.DataFrame({"x": [15]})).mark_rule(
            strokeDash=[5, 4], color="#8D968F").encode(x="x:Q")
        st.altair_chart((ga + regua).properties(height=26 * len(at) + 40),
                        use_container_width=True)
        st.caption(
            "A linha tracejada é o ciclo de 15 dias. Enquanto o dado não é digitado, ninguém "
            "fora do distrito o enxerga: um atraso acima de um ciclo significa decidir com a "
            "foto da quinzena anterior. É mediana, não média, porque alguns poucos registros "
            "muito atrasados deslocariam a média."
        )

    st.caption("No menu: o **Mapa** mostra onde estão os pontos quentes; **Onde instalar** dá a lista "
               "de bairros; **Contexto** cruza o IDO com casos de dengue, chuva e população.")


def pagina_instalar() -> None:
    u = st.session_state.usuario
    st.header("Onde instalar primeiro")
    st.caption(f"Recorte: {u.area} · bairros com pontos quentes sem EDL por perto, nos últimos 90 dias")
    t = dados.onde_instalar(u)
    if t.empty:
        st.success("Nenhum ponto quente sem EDL no seu recorte.")
        return
    st.dataframe(t, hide_index=True, use_container_width=True,
                 column_config={"% coberta por EDL": st.column_config.NumberColumn(format="%.0f%%"),
                                "IDO": st.column_config.NumberColumn(format="%.0f")})
    st.download_button("Baixar a lista (CSV)", t.to_csv(index=False).encode("utf-8-sig"),
                       "onde_instalar.csv", "text/csv")


def pagina_area() -> None:
    u = st.session_state.usuario
    st.header("Minha área")
    st.caption(f"Bairros: {u.area}")
    t = dados.armadilhas_da_area(u)
    if t.empty:
        st.warning("Nenhuma armadilha encontrada nos seus bairros. Fale com o gestor.")
        return
    c = st.columns(3)
    c[0].metric("Armadilhas", len(t))
    c[1].metric("Pontos quentes sem EDL", int(t["ponto quente sem EDL"].sum()))
    c[2].metric("Sem leitura na última visita", int((t["situação"] != "lida").sum()))
    filtro = st.radio("Mostrar", ["todas", "só pontos quentes sem EDL", "só sem leitura"], horizontal=True)
    if filtro == "só pontos quentes sem EDL":
        t = t[t["ponto quente sem EDL"]]
    elif filtro == "só sem leitura":
        t = t[t["situação"] != "lida"]
    config = {"ovos": st.column_config.NumberColumn(format="%d"),
              "ano": st.column_config.NumberColumn(format="%d")}
    if "mapa" in t.columns:
        config["mapa"] = st.column_config.LinkColumn("mapa", display_text="abrir")
    st.dataframe(t, hide_index=True, use_container_width=True, column_config=config)
    st.download_button("Baixar para levar a campo (CSV)", t.to_csv(index=False).encode("utf-8-sig"),
                       "minha_area.csv", "text/csv")


def pagina_pendencias() -> None:
    u = st.session_state.usuario
    st.header("Conferir na origem")
    st.caption(f"Recorte: {u.area} · leituras que o pipeline não decide sozinho; confira na planilha e responda")
    p = dados.pendencias(u, conferencias(u))
    if p.empty:
        st.success("Nenhuma pendência no seu recorte.")
        return
    c = st.columns(2)
    so_abertas = c[0].toggle("Só as abertas", value=True)
    motivos = c[1].multiselect("Motivo", sorted(p.motivo.unique()), placeholder="Todos os motivos")
    v = p[p.status == "aberta"] if so_abertas else p
    if motivos:
        v = v[v.motivo.isin(motivos)]
    mostrar = v.rename(columns={"ds": "DS", "id_ovt": "armadilha", "n_ovos": "ovos", "dt_coleta": "coleta",
                                "dt_leitura": "leitura", "dt_dig": "digitação", "nota": "observação",
                                "email": "respondido por", "quando": "em"})
    st.dataframe(tracos(mostrar[["ano", "ciclo", "DS", "bairro", "armadilha", "ovos", "situação", "coleta", "leitura",
                                 "digitação", "motivo", "status", "observação", "respondido por", "em"]]),
                 hide_index=True, use_container_width=True,
                 column_config={"ano": st.column_config.NumberColumn(format="%d"),
                                "ovos": st.column_config.NumberColumn(format="%d")})
    if v.empty:
        return
    with st.form("responder"):
        st.subheader("Responder uma pendência")
        rotulos = {r.chave: f"{r.id_ovt} · ciclo {r.ciclo}/{r.ano} · {r.motivo}" for r in v.itertuples()}
        chave = st.selectbox("Pendência", list(rotulos), format_func=rotulos.get)
        status = st.radio("O que você encontrou", STATUS)
        nota = st.text_input("Observação (opcional)", max_chars=300)
        if u.visitante:
            st.caption("Modo visitante: a sua resposta aparece na tabela enquanto você navega, "
                       "mas não é gravada e some quando você sai.")
        if st.form_submit_button("Registrar", type="primary"):
            resposta = (chave, status, nota.strip() or None, u.email, agora())
            if u.visitante:
                st.session_state.setdefault("conferencias_visitante", []).append(resposta)
            else:
                banco().executar("INSERT INTO miravec_conferencias VALUES (?, ?, ?, ?, ?)", resposta)
            st.success("Registrado.")
            st.rerun()


def pagina_usuarios() -> None:
    u = st.session_state.usuario
    if not auth.pode_ver(u, "usuarios"):      # defesa extra, alem do menu
        st.error("Acesso restrito ao gestor.")
        st.stop()
    st.header("Usuários")
    lista = pd.DataFrame(auth.listar_usuarios(banco()))
    if len(lista):
        tabela = lista.assign(
            perfil=lista.perfil.map(auth.PERFIS),
            ds=lista.ds.map(lambda d: f"DS {d}" if isinstance(d, str) and d else "—"),
            bairros=lista.bairros.fillna("").str.replace(";", ", ").str.title(),
            ativo=lista.ativo.map({1: "sim", 0: "não"}),
            trocar_senha=lista.trocar_senha.map({1: "sim", 0: "não"}),
            criado_em=lista.criado_em.str[:16].str.replace("T", " "),
            ultimo_login=lista.ultimo_login.fillna("").str[:16].str.replace("T", " ")
        ).rename(columns={"email": "e-mail", "ds": "distrito", "trocar_senha": "senha provisória",
                          "criado_em": "criado em (UTC)", "ultimo_login": "último acesso (UTC)"})
        st.dataframe(tracos(tabela), hide_index=True, use_container_width=True)

    st.subheader("Novo usuário")
    perfil = st.selectbox("Perfil", list(auth.PERFIS), format_func=auth.PERFIS.get)
    with st.form("novo"):
        nome = st.text_input("Nome")
        email = st.text_input("E-mail")
        ds, bairros = None, []
        if perfil == "gerente_ds":
            ds = st.selectbox("Distrito", auth.DISTRITOS, format_func=lambda d: f"DS {d}")
        if perfil == "agente":
            b = dados.bairros_disponiveis()
            bairros = st.multiselect("Bairros da área", b.bairro.tolist(),
                                     format_func=lambda x: f"{x.title()} (DS {b.set_index('bairro').ds.get(x)})")
        if st.form_submit_button("Criar", type="primary"):
            try:
                senha = auth.criar_usuario(banco(), email, nome, perfil, ds, bairros, criado_por=u.email)
                st.success(f"Usuário criado. Senha provisória (passe à pessoa; ela troca no primeiro acesso): "
                           f"**{senha}**")
            except ValueError as e:
                st.error(str(e))

    if len(lista):
        st.subheader("Redefinir senha ou desativar")
        if auth.eh_demo(u.email):
            st.caption("Na conta de demonstração esta parte fica desligada: como ela entra sem senha, "
                       "qualquer pessoa poderia redefinir ou desativar a conta de outra.")
            return
        outros = [e for e in lista.email if e != u.email and not auth.eh_demo(e)]
        if outros:
            alvo = st.selectbox("Usuário", outros)
            c = st.columns(3)
            if c[0].button("Redefinir senha"):
                st.success(f"Senha provisória de {alvo}: **{auth.redefinir_senha(banco(), alvo)}**")
            if c[1].button("Desativar"):
                auth.definir_ativo(banco(), alvo, False)
                st.rerun()
            if c[2].button("Reativar"):
                auth.definir_ativo(banco(), alvo, True)
                st.rerun()


def pagina_conta() -> None:
    u = st.session_state.usuario
    st.header("Minha conta")
    if u.visitante:
        st.write(f"**{u.nome}** · sem conta")
        st.write(f"Vendo como: {u.perfil_nome} · Recorte: {u.area}")
        st.info("No modo visitante não há conta, senha nem dados seus guardados. "
                "Para trocar de perspectiva, saia e escolha outra na tela de entrada. "
                "Quem é da GEVACZ recebe uma conta do gestor e entra com e-mail e senha.")
        return
    st.write(f"**{u.nome}** · {u.email}")
    st.write(f"Perfil: {u.perfil_nome} · Recorte: {u.area}")
    if auth.eh_demo(u.email):
        st.info("Esta é uma conta de demonstração, compartilhada e sem senha: não dá para trocar a senha.")
        return
    tela_trocar_senha(u, obrigatoria=False)

# paleta acessível testada para daltonismo e contraste (docs/acessibilidade.md): laranja claro -> escuro, EDL em azul
# no tema escuro (o do HTML): "sem leitura" em cinza escuro, para nao chamar mais atencao que o dado,
# e o azul da EDL mais claro. A rampa do IDO e a mesma nos dois temas.
CORES_CLASSE = {0: [91, 97, 92], 1: [236, 149, 98], 2: [224, 112, 58], 3: [192, 76, 27],
                4: [138, 53, 16], 5: [57, 135, 229]}
COR_DIVISA = [125, 134, 127, 170]                                  # divisa dos bairros
COR_CONTORNO, COR_PRIORIDADE = [185, 192, 186, 200], [232, 235, 230, 255]


COR_EDL, COR_ANEL_EDL = [57, 135, 229, 255], [18, 22, 20, 255]
COR_ALCANCE, COR_ALCANCE_BORDA = [57, 135, 229, 22], [57, 135, 229, 110]
COR_DESCONHECIDA = [150, 156, 151, 255]
ORDEM_DS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]


def _bolinha(fundo: str, borda: str = "rgba(232,235,230,.45)", largura: int = 1, tam: float = .8) -> str:
    return (f"<span style='display:inline-block;width:{tam}em;height:{tam}em;border-radius:50%;"
            f"background:{fundo};border:{largura}px solid {borda};vertical-align:-1px'></span>")


def _rotulo_secao(texto: str) -> None:
    st.markdown(f"<div style='font-size:.74rem;letter-spacing:.09em;color:#8D968F;text-transform:uppercase;"
                f"margin:10px 0 6px'>{texto}</div>", unsafe_allow_html=True)


def _cartoes_mapa(itens: list[tuple[str, str, str]]) -> str:
    """Numero em cima e descricao embaixo, quebrando linha: st.metric corta o rotulo no painel estreito."""
    celulas = "".join(
        f"<div><div style=\"font-family:'IBM Plex Mono',monospace;font-size:1.7rem;font-weight:500;"
        f"line-height:1.15;color:{cor}\">{valor}</div>"
        f"<div style='font-size:.84rem;color:#B9C0BA;line-height:1.3;margin-top:3px'>{texto}</div></div>"
        for valor, texto, cor in itens)
    return f"<div style='display:grid;grid-template-columns:1fr 1fr;gap:16px 18px;margin-bottom:6px'>{celulas}</div>"


def _zoom_para(pts: pd.DataFrame, largura_px: int = 760, altura_px: int = 640) -> tuple[float, float, float]:
    """Centro e zoom que enquadram todos os pontos. O deck.gl usa ladrilhos de 512 px, entao um
    pixel no zoom z mede 78.271,5 x cos(lat) / 2^z metros (a metade da conta com ladrilho de 256)."""
    import math
    lat0, lat1, lon0, lon1 = pts.lat.min(), pts.lat.max(), pts.lon.min(), pts.lon.max()
    lat_c = (lat0 + lat1) / 2
    vao_y = max((lat1 - lat0) * 111_320, 300)
    vao_x = max((lon1 - lon0) * 111_320 * math.cos(math.radians(lat_c)), 300)
    m_por_px = 1.12 * max(vao_x / largura_px, vao_y / altura_px)
    zoom = math.log2(78_271.52 * math.cos(math.radians(lat_c)) / m_por_px)
    return float(lat_c), float((lon0 + lon1) / 2), max(9.5, min(15.5, zoom))


def _legenda_mapa(classes: pd.DataFrame, calor: bool) -> str:
    rgb = lambda c: f"rgb({','.join(map(str, c[:3]))})"
    linhas = [("<b>IDO da célula</b>&nbsp; " if calor else "<b>IDO</b>&nbsp; ") + " &nbsp;".join(
                  f"{_bolinha(rgb(CORES_CLASSE[int(o)]))} {r}" for o, r in classes.itertuples(index=False))]
    if not calor:
        linhas += [f"{_bolinha('transparent', rgb(COR_PRIORIDADE), 3, .95)} Ponto quente sem EDL no alcance (prioridade)",
                   f"{_bolinha(rgb(COR_DESCONHECIDA), rgb(COR_DESCONHECIDA), 3, .95)} Ponto quente em bairro com EDL "
                   "sem coordenada (cobertura desconhecida)",
                   f"{_bolinha(rgb(CORES_CLASSE[0]))} Ovitrampa sem ovos ou sem leitura válida"]
    linhas += [f"{_bolinha(rgb(COR_EDL))} Local com EDL (tamanho pela quantidade)",
               f"{_bolinha('rgba(57,135,229,.12)', 'rgb(57,135,229)', 1, 1.05)} Alcance de cada EDL"]
    return "<div style='font-size:.86rem;line-height:1.65'>" + "<br>".join(linhas) + "</div>"


def pagina_mapa() -> None:
    import pydeck as pdk
    u = st.session_state.usuario
    st.header("Mapa")
    st.caption(f"Recorte: {u.area} · coletas de {dados.janela_do_mapa()}")
    if u.visitante:
        st.caption("Modo visitante: cada ponto está no centro de um quadrado de cerca de 110 m, não na casa. "
                   "As distâncias e a cobertura usam a posição real, calculada antes pelo pipeline.")
    ovt, edl = dados.mapa_interativo(u)
    if ovt.empty and edl.empty:
        st.warning("Nenhum ponto no seu recorte.")
        return
    # rotulos da rampa do IDO, antes dos filtros: "4º quartil (ponto quente): 257 ou mais" -> "≥ 257"
    classes = ovt.loc[ovt.classe_ordem.between(1, 4), ["classe_ordem", "classe"]].drop_duplicates()
    classes = classes.sort_values("classe_ordem").assign(
        r=lambda d: d.classe.str.extract(r":\s*(.*)$")[0]
                     .str.replace(r"^até (\S+)$", r"< \1", regex=True)
                     .str.replace(r"^(\S+) ou mais$", r"≥ \1", regex=True)
                     .str.replace(" a ", "–", regex=False))[["classe_ordem", "r"]]

    painel, area_mapa = st.columns([1, 2.7], gap="large")
    with painel:
        # a situacao depende dos ajustes, mas aparece em cima, como no app HTML
        situacao = st.container()
        _rotulo_secao("Ajustes")
        rotulo = u.area
        if u.perfil == "gestor":
            presentes = [d for d in ORDEM_DS if d in set(ovt.ds) | set(edl.ds)]
            escolha = st.selectbox("Distrito sanitário", ["Recife inteiro"] + [f"DS {d}" for d in presentes])
            if escolha != "Recife inteiro":
                ds = escolha.removeprefix("DS ")
                ovt, edl, rotulo = ovt[ovt.ds == ds], edl[edl.ds == ds], escolha
        calor = st.radio("Mostrar", ["armadilhas e EDLs", "mapa de calor"], horizontal=True) == "mapa de calor"
        alcance = st.slider("Alcance de uma EDL", 100, 1000, 500, step=50, format="%d m")
        st.caption("Padrão: 500 m, o meio da distância média entre estações praticada pela GEVACZ "
                   "(458 a 769 m). A confirmar. Mova para ver como a cobertura muda.")
        c1, c2, c3 = st.columns([1.25, .9, 1])
        ver_ovt = c1.checkbox("Ovitrampas", value=True, disabled=calor)
        ver_edl = c2.checkbox("EDLs", value=True)
        ver_alcance = c3.checkbox("Alcance", value=True)
        so_quentes = st.checkbox("Só pontos quentes", value=False, disabled=calor)

    fora = ovt.dist_edl_m > alcance
    quente = ovt.classe_ordem == 4
    ovt = ovt.assign(prioridade=quente & fora & (ovt.edl_oculta == 0),
                     desconhecida=quente & fora & (ovt.edl_oculta == 1))
    with situacao:
        _rotulo_secao(f"Situação · {rotulo}")
        tinta = "#E8EBE6"
        st.markdown(_cartoes_mapa([
            (f"{num(100 * (ovt.dist_edl_m <= alcance).mean())}%" if len(ovt) else "—",
             f"das ovitrampas a até {alcance} m de uma EDL", tinta),
            (num(int(ovt.prioridade.sum())), "pontos quentes sem EDL por perto", "#EC9562"),
            (num(len(ovt)), "ovitrampas no mapa", tinta),
            (num(len(edl)), "locais com EDL ativa", tinta)]), unsafe_allow_html=True)

    camadas = []
    contorno = dados.contorno_bairros()
    if contorno:
        # sem preenchimento: o mapa de fundo (ruas) aparece por baixo; a divisa orienta mesmo sem ele
        camadas.append(pdk.Layer("GeoJsonLayer", contorno, stroked=True, filled=False,
                                 get_line_color=COR_DIVISA, line_width_min_pixels=1))
    if calor:
        g = dados.grade_calor(u)
        if rotulo != u.area and "ds" in g:
            g = g[g.ds == rotulo.removeprefix("DS ")]
        if len(g):
            q = g.ido.quantile([0.25, 0.5, 0.75]).tolist()
            # as celulas tem quartis proprios: a legenda passa a mostrar esses cortes
            classes = pd.DataFrame({"classe_ordem": [1, 2, 3, 4],
                                    "r": [f"< {q[0]:.0f}", f"{q[0]:.0f}–{q[1]:.0f}", f"{q[1]:.0f}–{q[2]:.0f}",
                                          f"≥ {q[2]:.0f}"]})
            g = g.assign(cor=[CORES_CLASSE[1 + sum(v >= x for x in q)] + [190] for v in g.ido],
                         poligono=[[[a, b], [c, b], [c, d], [a, d]] for a, b, c, d in
                                   zip(g.lon_min, g.lat_min, g.lon_max, g.lat_max)],
                         dica=[f"IDO {r.ido:.0f} · {r.armadilhas} armadilhas · {r.quentes} pontos quentes, "
                               f"{r.prioridade} sem EDL" for r in g.itertuples()])
            camadas.append(pdk.Layer("PolygonLayer", g, get_polygon="poligono", get_fill_color="cor",
                                     get_line_color=[75, 84, 78, 160], line_width_min_pixels=1, pickable=True))
    if ver_alcance and len(edl):
        camadas.append(pdk.Layer("ScatterplotLayer", edl, get_position=["lon", "lat"], get_radius=alcance,
                                 filled=True, get_fill_color=COR_ALCANCE, stroked=True,
                                 get_line_color=COR_ALCANCE_BORDA, line_width_min_pixels=1))
    if not calor and ver_ovt and len(ovt):
        v = ovt[quente] if so_quentes else ovt
        v = v.assign(
            cor=[CORES_CLASSE[int(c)] + [235] for c in v.classe_ordem],
            dica=[f"Ovitrampa {r.id} · {str(r.bairro).title()} (DS {r.ds}) · {r.classe}"
                  + (f" · IDO {r.ido:.0f}" if pd.notna(r.ido) else "")
                  + (f" · EDL mais próxima a {num(r.dist_edl_m)} m" if pd.notna(r.dist_edl_m) else "")
                  + (" · PRIORIDADE" if r.prioridade else "")
                  + (" · cobertura desconhecida" if r.desconhecida else "") for r in v.itertuples()])
        # toda ovitrampa tem contorno: o ponto quente escuro some no fundo escuro sem ele
        camadas.append(pdk.Layer("ScatterplotLayer", v, get_position=["lon", "lat"], get_fill_color="cor",
                                 get_radius=40, radius_min_pixels=3, stroked=True, get_line_color=COR_CONTORNO,
                                 line_width_min_pixels=1, pickable=True))
        # aneis em camadas proprias: espessura por ponto faz o mapa nao renderizar
        for marca, cor in (("desconhecida", COR_DESCONHECIDA), ("prioridade", COR_PRIORIDADE)):
            a = v[v[marca]]
            if len(a):
                camadas.append(pdk.Layer("ScatterplotLayer", a, get_position=["lon", "lat"], get_radius=40,
                                         radius_min_pixels=3, stroked=True, filled=False,
                                         get_line_color=cor, line_width_min_pixels=2.5))
    if ver_edl and len(edl):
        e = edl.assign(raio=[25 + 12 * float(q) ** 0.5 for q in edl.qt_edl],
                       dica=[f"EDL {r.id} · {r.nome_pe if pd.notna(r.nome_pe) else 'sem nome'} · {str(r.bairro).title()} (DS {r.ds}) · "
                             f"{int(r.qt_edl)} estaç{'ão' if int(r.qt_edl) == 1 else 'ões'}" for r in edl.itertuples()])
        camadas.append(pdk.Layer("ScatterplotLayer", e, get_position=["lon", "lat"], get_fill_color=COR_EDL,
                                 get_radius="raio", radius_min_pixels=3, stroked=True, get_line_color=COR_ANEL_EDL,
                                 line_width_min_pixels=1, pickable=True))

    lat_c, lon_c, zoom = _zoom_para(pd.concat([ovt[["lat", "lon"]], edl[["lat", "lon"]]]))
    vista = pdk.ViewState(latitude=lat_c, longitude=lon_c, zoom=zoom)
    with area_mapa:
        st.pydeck_chart(pdk.Deck(layers=camadas, initial_view_state=vista, tooltip={"text": "{dica}"},
                                 map_style=None), use_container_width=True, height=680)
        if calor:
            st.caption("Cada célula tem 500 m de lado e pelo menos 3 armadilhas; a cor é o quartil do IDO "
                       "entre as células. Célula com uma armadilha só não aparece: não descreve uma área.")
    with painel:
        _rotulo_secao("Legenda")
        st.markdown(_legenda_mapa(classes, calor), unsafe_allow_html=True)


def pagina_contexto() -> None:
    import altair as alt
    u = st.session_state.usuario
    st.header("Contexto: casos, chuva e população")
    st.info(
        "**Problema que esta tela responde:** acompanhar a contagem de ovos isoladamente não mostra se a "
        "infestação já está virando casos de dengue, se o volume de chuva recente tende a acelerar novos "
        "criadouros nem quantos moradores vivem nas áreas críticas. Aqui cruzamos as **ovitrampas da GEVACZ** "
        "com **casos semanais (InfoDengue)**, **chuva (Open-Meteo)** e **população (Censo IBGE 2022)**."
    )
    s = dados.contexto_semanal(u)
    if s.empty:
        st.warning(
            "Ainda não há dados externos no banco analítico. As respostas do InfoDengue, do Open-Meteo e "
            "do IBGE são baixadas numa etapa à parte, e o pipeline precisa rodar de novo depois dela.\n\n"
            "Com Docker:\n"
            "```\n"
            "docker compose run --rm pipeline python -m pipeline.extracao.externas\n"
            "docker compose run --rm pipeline python main.py --fonte planilhas --forcar\n"
            "```\n"
            "Sem Docker, da raiz do projeto: `PYTHONPATH=src python -m pipeline.extracao.externas` e "
            "`python main.py --fonte planilhas --forcar`."
        )
        return
    s = s.assign(semana=pd.to_datetime(s.semana)).sort_values("semana")
    s = s[s.semana >= s.semana[s.ido_recorte.notna()].min()]
    prev = dados.previsao_chuva()
    c = st.columns(3)
    if "casos_dengue" in s and s.casos_dengue.notna().any():
        ult = s[s.casos_dengue.notna()].iloc[-1]
        # a ultima semana quase sempre aparece com poucos casos notificados, porque a
        # notificacao chega com atraso; o InfoDengue estima o total (nowcasting)
        if "casos_est_dengue" in s and pd.notna(ult.get("casos_est_dengue")):
            c[0].metric(f"Casos de dengue estimados, sem. {ult.semana:%d/%m}", num(ult.casos_est_dengue),
                        help=f"Estimativa do InfoDengue para o Recife. Até o download, {num(ult.casos_dengue)} "
                             "casos tinham sido notificados nessa semana: as notificações chegam com atraso, "
                             "e o InfoDengue estima o total que ainda vai aparecer.")
        else:
            c[0].metric(f"Casos de dengue, semana de {ult.semana:%d/%m}", num(ult.casos_dengue),
                        help="Casos notificados no Recife (InfoDengue). As últimas semanas ainda recebem notificações.")
    if len(prev):
        c[1].metric("Chuva prevista, próximos 7 dias", f"{num(prev.chuva_mm.head(7).sum(), 0)} mm",
                    help="Previsão do Open-Meteo para o centro do Recife.")
    if s.ido_recorte.notna().any():
        ult = s[s.ido_recorte.notna()].iloc[-1]
        c[2].metric(f"IDO no recorte, semana de {ult.semana:%d/%m}", num(ult.ido_recorte),
                    help="Índice de Densidade de Ovos: média de ovos por armadilha positiva no recorte.")

    st.subheader("1. Evolução semanal: ovos (IDO), casos de dengue e chuva")
    st.markdown(
        "Os três gráficos abaixo compartilham a **mesma linha do tempo** para comparar o comportamento do vetor, "
        "da doença e do clima em conjunto:\n"
        "- **IDO (linha azul):** média de ovos por armadilha positiva no recorte — indica a pressão do *Aedes aegypti* em campo. "
        "A coleta se concentra em algumas semanas de cada ciclo; semanas com menos de 30 armadilhas examinadas "
        "ficam de fora, e a linha liga os pontos medidos.\n"
        "- **Casos de dengue (barras laranja):** notificações semanais no Recife (InfoDengue) — mostra quando a transmissão clínica sobe.\n"
        "- **Chuva semanal em mm (barras azul-claro):** acumulado semanal (Open-Meteo) — chuvas reativam criadouros e tendem a elevar o IDO nas semanas seguintes."
    )

    # semana com poucas armadilhas examinadas no recorte dá um IDO que salta à toa
    s.loc[s.examinadas_recorte < 30, "ido_recorte"] = None
    x_semana = alt.X("semana:T", title=None, axis=alt.Axis(format="%m/%Y"))
    base = alt.Chart(s).encode(x=x_semana)
    # so as semanas medidas: com os vazios no meio, a linha quebrava a cada semana sem coleta
    medidas = s[s.ido_recorte.notna()]
    g_ido = alt.Chart(medidas).mark_line(color="#3987E5", point=alt.OverlayMarkDef(color="#3987E5", filled=True, size=28)).encode(
        x=x_semana,
        y=alt.Y("ido_recorte:Q", title=f"IDO ({u.area})"),
        tooltip=[alt.Tooltip("semana:T", format="%d/%m/%Y"), alt.Tooltip("ido_recorte:Q", format=".0f", title="IDO"),
                 alt.Tooltip("examinadas_recorte:Q", format=",.0f", title="armadilhas examinadas")])
    # casos e chuva seguem ate o download; as ovitrampas param no ultimo ciclo digitado.
    # Vai no titulo: uma regua em camada faz o vconcat passar da largura da pagina.
    titulo_ido = f"Índice de Densidade de Ovos — IDO ({u.area})"
    if len(medidas) and medidas.semana.max() < s.semana.max():
        titulo_ido += f" · leituras até a semana de {medidas.semana.max():%d/%m/%Y}"
    graficos = [g_ido.properties(height=180, title=titulo_ido)]
    if "casos_dengue" in s:
        graficos.append(base.mark_bar(color="#E0703A").encode(
            y=alt.Y("casos_dengue:Q", title="casos de dengue (Recife)"),
            tooltip=[alt.Tooltip("semana:T", format="%d/%m/%Y"), "casos_dengue:Q"]).properties(
                height=150, title="Casos semanais de dengue notificados no Recife (InfoDengue)"))
    if "chuva_mm" in s:
        graficos.append(base.mark_bar(color="#7FA7C9").encode(
            y=alt.Y("chuva_mm:Q", title="chuva na semana (mm)"),
            tooltip=[alt.Tooltip("semana:T", format="%d/%m/%Y"), alt.Tooltip("chuva_mm:Q", format=".0f")]
        ).properties(height=120, title="Chuva semanal acumulada no Recife em mm (Open-Meteo)"))
    st.altair_chart(alt.vconcat(*graficos).resolve_scale(x="shared"), use_container_width=True)

    d = dados.contexto_defasagem()
    if len(d):
        st.subheader("2. O IDO e a chuva antecipam os casos de dengue?")
        st.markdown(
            "**O que esta tabela testa:** se um aumento de chuva ou de ovos nas ovitrampas serve como sinal "
            "antecipado de alta nos casos de dengue `k` semanas depois (`k = 0` compara a mesma semana; "
            "`k = 2` cruza o indicador de hoje com os casos de 2 semanas à frente). "
            "Valores mais próximos de **+1** indicam associação mais forte na mesma direção."
        )
        t = d.pivot(index="defasagem_semanas", columns="relacao", values="spearman").reset_index()
        st.dataframe(t.rename(columns={"defasagem_semanas": "k (semanas)"}), hide_index=True,
                     use_container_width=True)
        st.caption("Correlação de Spearman (−1 a 1), Recife inteiro, semanas com 100 ou mais armadilhas "
                   "examinadas. Chuva, ovos e casos sobem juntos na estação chuvosa: correlação aqui é "
                   "associação, não prova de causa.")
    b = dados.contexto_bairro(u)
    if len(b):
        st.subheader("3. Vulnerabilidade por bairro (Censo IBGE 2022)")
        st.markdown(
            "**Por que cruzar com o Censo:** dois bairros com o mesmo nível de infestação não expõem o mesmo "
            "número de pessoas. Esta tabela combina **densidade populacional (hab/km²)**, cobertura de "
            "**armadilhas e EDLs por 10 mil habitantes** e **pontos quentes sem EDL**, ajudando a priorizar "
            "onde novas instalações protegem mais moradores."
        )
        st.dataframe(b.rename(columns={
            "posicao": "posição", "populacao": "população", "densidade_hab_km2": "hab/km²",
            "armadilhas_por_10mil_hab": "armadilhas por 10 mil hab", "edls_ativas": "EDLs ativas",
            "edls_por_10mil_hab": "EDLs por 10 mil hab", "pontos_quentes_descobertos": "pontos quentes sem EDL"}),
            hide_index=True, use_container_width=True)
    f = dados.fontes_externas()
    if len(f):
        st.caption("Fontes: " + " · ".join(sorted(set(f.licenca.dropna()))) +
                   f". Baixado em {str(f.baixado_em.dropna().max())[:10]}.")


@st.cache_resource
def _banco_assistente_sqlite(perfil: str, ds: str | None, bairros: tuple[str, ...],
                             visitante: bool = False) -> BancoRecortadoSQLite:
    u_recorte = auth.Usuario(email="recorte@miravec", nome="recorte", perfil=perfil, ds=ds, bairros=bairros,
                             visitante=visitante)
    return BancoRecortadoSQLite(dados.BANCO_PIPELINE, u_recorte, limite=50)


def _pode_usar_neon(u: auth.Usuario) -> bool:
    return u.perfil == "gestor" and not u.visitante and bool(os.environ.get("NEON_LEITURA"))


def _obter_banco_assistente(u: auth.Usuario, fonte_escolhida: str):
    if _pode_usar_neon(u) and fonte_escolhida == "Banco Neon (PostgreSQL)":
        # só o papel de leitura: a URL do DATABASE_URL escreve no banco e lê as senhas
        return BancoComLimite(os.environ["NEON_LEITURA"], limite=50)
    # o visitante sempre cai aqui: uma copia em memoria, sem coordenadas nem enderecos
    return _banco_assistente_sqlite(u.perfil, u.ds, u.bairros, u.visitante)


def pagina_assistente() -> None:
    ler_env_local()
    u = st.session_state.usuario
    st.header("Assistente IA")
    st.caption(
        f"Recorte: {u.area} · modo **somente leitura** (mesma base e regras do servidor MCP em `mcp_server/`)"
    )

    if u.visitante:
        st.caption("Modo visitante: o agente consulta uma cópia em memória do seu recorte, "
                   "sem coordenadas nem endereços das armadilhas.")
        if not auth.ia_liberada(u):
            st.info("O Assistente IA está desligado para visitantes neste servidor.")
            return

    fonte_escolhida = "Banco analítico MIRAVEC (SQLite)"
    if _pode_usar_neon(u):
        opcoes = ["Banco analítico MIRAVEC (SQLite)", "Banco Neon (PostgreSQL)"]
        padrao = 0 if dados.BANCO_PIPELINE.exists() else 1
        fonte_escolhida = st.radio("Fonte consultada pelo agente", opcoes, index=padrao, horizontal=True)

    if fonte_escolhida == "Banco analítico MIRAVEC (SQLite)" and not dados.BANCO_PIPELINE.exists():
        raise dados.SemDados("O banco analítico ainda não está disponível.")

    try:
        db = _obter_banco_assistente(u, fonte_escolhida)
        tabelas = db.listar_tabelas()
    except Exception as e:
        st.error(f"Não foi possível conectar à fonte selecionada: {e}")
        return

    with st.expander("Explorar ferramentas MCP (somente leitura)", expanded=False):
        if not tabelas:
            st.info("Nenhuma tabela disponível neste recorte.")
        else:
            c1, c2 = st.columns([2, 1])
            tab_sel = c1.selectbox("Tabela", tabelas, key="mcp_tab_sel")
            total_linhas = db.consultar(f'SELECT COUNT(*) AS total FROM "{tab_sel}"')[0]["total"]
            c2.metric("Linhas no seu recorte", num(total_linhas))
            st.dataframe(pd.DataFrame(db.descrever_tabela(tab_sel)), hide_index=True, use_container_width=True)

        sql_teste = st.text_input(
            "Testar comando SQL (apenas SELECT; comandos de escrita são bloqueados pelo banco)",
            value=f'SELECT * FROM "{tabelas[0]}" LIMIT 5' if tabelas else "",
            key="mcp_sql_teste",
        )
        if st.button("Executar consulta MCP", key="mcp_btn_sql") and sql_teste.strip():
            try:
                res = db.consultar(sql_teste)
                st.dataframe(pd.DataFrame(res), hide_index=True, use_container_width=True)
            except Exception as e:
                st.error(f"Bloqueado ou inválido: {e}")

    chave_api = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("DEEPSEEK")
    modelo = os.environ.get("MODELO") or MODELO_PADRAO
    if not chave_api:
        if u.perfil == "gestor":
            st.info(
                "O Assistente IA ainda não tem chave do DeepSeek configurada neste servidor. "
                "Localmente, defina `DEEPSEEK_API_KEY` no `.env.local`; no Streamlit Community Cloud, "
                "adicione em **Settings → Secrets** (nunca no GitHub):\n\n"
                "```toml\n"
                'DEEPSEEK_API_KEY = "sk-..."\n'
                'LLM_BASE_URL = "https://api.deepseek.com"\n'
                f'MODELO = "{MODELO_PADRAO}"\n'
                "```"
            )
        else:
            st.info(
                "O Assistente IA não está configurado neste servidor no momento. "
                "Peça ao gestor da GEVACZ para habilitar a chave de API."
            )
        return

    chave_hist = f"chat_ia_{u.email}_{fonte_escolhida}"
    if chave_hist not in st.session_state:
        st.session_state[chave_hist] = []

    limite_dia = auth.limite_ia(u)
    usadas = auth.uso_ia_hoje(banco(), u.email) if limite_dia > 0 else 0
    quem = "de todos os visitantes" if u.visitante else "hoje"
    cota_txt = f" · perguntas {quem}: {usadas}/{limite_dia}" if limite_dia > 0 else ""
    st.caption(f"Modelo ativo: `{modelo}` · dialeto: `{db.dialeto}`{cota_txt}")

    atingiu_limite = limite_dia > 0 and usadas >= limite_dia
    pergunta_sugerida = None
    if not atingiu_limite:
        if u.perfil == "gestor":
            sugestoes = [
                "Quais são os 5 bairros prioritários para instalar novas EDLs?",
                "Qual foi o IDO médio por mês em 2026?",
                "Quantas pendências de leitura existem hoje?",
                "Qual é a conclusão atual sobre a eficácia das EDLs?",
            ]
        else:
            sugestoes = [
                "Quais são os bairros prioritários para novas EDLs no meu recorte?",
                "Quantas armadilhas estão cobertas e descobertas por EDL aqui?",
                "Quantas pendências de leitura existem no meu recorte?",
                "Qual foi o total de ovos e armadilhas examinadas em 2026 aqui?",
            ]
        cols = st.columns(2)
        for idx, texto in enumerate(sugestoes):
            if cols[idx % 2].button(texto, key=f"mcp_sug_{idx}", use_container_width=True):
                pergunta_sugerida = texto

    for msg in st.session_state[chave_hist]:
        with st.chat_message(msg["papel"]):
            st.markdown(msg["texto"])
            if msg.get("sql"):
                with st.expander("Ver SQL gerado e dados retornados"):
                    st.code(msg["sql"], language="sql")
                    if msg.get("dados"):
                        st.dataframe(pd.DataFrame(msg["dados"]), hide_index=True, use_container_width=True)

    if atingiu_limite:
        if u.visitante:
            st.warning(
                f"Os visitantes já usaram hoje as {limite_dia} perguntas ao Assistente IA "
                "reservadas para o modo visitante. Volte amanhã: o restante do app continua aberto."
            )
        else:
            st.warning(
                f"Você atingiu o limite diário de {limite_dia} perguntas ao Assistente IA. "
                "Tente novamente amanhã ou peça ao gestor para ajustar `MIRAVEC_IA_LIMITE_DIA`."
            )
        return

    pergunta = st.chat_input("Faça uma pergunta em português sobre os dados do seu recorte...") or pergunta_sugerida
    if not pergunta:
        return

    st.session_state[chave_hist].append({"papel": "user", "texto": pergunta})
    with st.chat_message("user"):
        st.markdown(pergunta)

    with st.chat_message("assistant"):
        sql = ""
        try:
            base_url = os.environ.get("DEEPSEEK_BASE_URL") or os.environ.get("LLM_BASE_URL")
            assistente = AssistenteDeepSeek(chave_api, modelo=modelo, base_url=base_url)
            if limite_dia > 0:
                if auth.uso_ia_hoje(banco(), u.email) >= limite_dia:
                    raise RuntimeError(f"Limite diário de {limite_dia} perguntas atingido.")
                auth.registrar_uso_ia(banco(), u.email)
            with st.spinner("Gerando SQL e consultando o banco..."):
                sql = assistente.gerar_sql(pergunta, db.esquema_completo(), dialeto=db.dialeto, recorte=u.area)
                linhas = db.consultar(sql)
                resposta = assistente.explicar_resultado(pergunta, linhas, recorte=u.area)
            st.markdown(resposta)
            with st.expander("Ver SQL gerado e dados retornados"):
                st.code(sql, language="sql")
                if linhas:
                    st.dataframe(pd.DataFrame(linhas), hide_index=True, use_container_width=True)
            st.session_state[chave_hist].append(
                {"papel": "assistant", "texto": resposta, "sql": sql, "dados": linhas}
            )
        except Exception as e:
            erro_msg = f"Não foi possível responder: {e}"
            st.error(erro_msg)
            if sql:
                st.code(sql, language="sql")
            st.session_state[chave_hist].append({"papel": "assistant", "texto": erro_msg, "sql": sql})



def pagina_eficacia() -> None:
    import altair as alt

    u = st.session_state.usuario
    st.header("Eficácia das EDLs")
    st.caption(
        "Diferença em diferenças: compara a variação do IDO nas armadilhas que passaram a ter "
        "uma estação por perto contra as que não passaram, no mesmo período. "
        "Medida para o Recife inteiro — são poucas coortes, e recortar por distrito deixaria a "
        "comparação sem poder estatístico."
    )

    r = dados.eficacia_resumo()
    if r is None:
        st.info("O pipeline ainda não gravou a análise de eficácia. Rode `python main.py --forcar`.")
        return

    pct = lambda v: "—" if pd.isna(v) else f"{v * 100:+.1f}%"
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Efeito no IDO a {int(r.raio_m)} m", pct(r.efeito_ido))
    c2.metric("Intervalo de 95%", f"{pct(r.ic95_inf)} a {pct(r.ic95_sup)}")
    c3.metric("Coortes comparadas", num(int(r.n_coortes)))
    st.caption(
        f"{num(int(r.armadilhas_tratadas))} armadilhas tratadas contra "
        f"{num(int(r.armadilhas_controle))} de controle · janela de {int(r.janela_antes_d)} dias antes e "
        f"{int(r.janela_depois_d)} depois, com {int(r.defasagem_d)} dias de defasagem "
        "(o piriproxifeno age na geração seguinte do mosquito)."
    )

    if "inconclusivo" in str(r.conclusao).lower():
        st.warning(f"Conclusão: {r.conclusao}.")
    else:
        st.success(f"Conclusão: {r.conclusao}.")

    st.subheader("Teste de falsificação")
    st.caption("Se a estação reduz os ovos, o efeito deveria ser maior perto dela e sumir longe.")
    s = dados.eficacia_por_raio()
    if len(s):
        s = s.assign(faixa=s.raio_m.astype(int).astype(str) + " m")
        base = alt.Chart(s).encode(
            y=alt.Y("faixa:N", title="Raio considerado", sort=list(s.faixa)))
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(
            color="#B9BDB5", strokeDash=[4, 4]).encode(x="x:Q")
        barra = base.mark_rule(size=3, color="#7FA7C9").encode(
            x=alt.X("ic95_inf:Q", title="Efeito no IDO", axis=alt.Axis(format="+.0%")),
            x2="ic95_sup:Q")
        ponto = base.mark_point(size=160, filled=True, color="#3987E5").encode(
            x="efeito_ido:Q",
            tooltip=[alt.Tooltip("faixa:N", title="Raio"),
                     alt.Tooltip("efeito_ido:Q", format="+.1%", title="Efeito"),
                     alt.Tooltip("ic95_inf:Q", format="+.1%", title="Mínimo"),
                     alt.Tooltip("ic95_sup:Q", format="+.1%", title="Máximo"),
                     alt.Tooltip("armadilhas_tratadas:Q", title="Tratadas")])
        st.altair_chart((zero + barra + ponto).properties(height=190), use_container_width=True)
        if int(r.efeito_cresce_perto_da_edl):
            st.success("O efeito **cresce** perto da estação, como a hipótese prevê.")
        else:
            st.warning(
                "O efeito **não cresce** perto da estação: ele não se comporta como a hipótese "
                "prevê, e os intervalos cruzam o zero. É o motivo de não afirmarmos redução."
            )

    p = dados.eficacia_placebo()
    if p is not None:
        st.subheader("Teste placebo")
        st.caption(
            f"A mesma conta aplicada {int(p.deslocamento_d)} dias **antes** da instalação, "
            "quando por definição não podia haver efeito. O esperado é dar zero."
        )
        d1, d2 = st.columns(2)
        d1.metric("Efeito falso medido", pct(p.efeito_ido))
        d2.metric("Intervalo de 95%", f"{pct(p.ic95_inf)} a {pct(p.ic95_sup)}")
        if int(r.placebo_inclui_zero):
            st.success(
                "O intervalo do placebo inclui o zero: **o método passou**. Ele não inventa "
                "efeito onde não existe, o que dá crédito à medição principal."
            )
        else:
            st.error(
                "O placebo encontrou efeito onde não deveria haver. A medição principal "
                "fica sob suspeita e está declarada como tal."
            )

    co = dados.eficacia_coortes()
    if len(co):
        st.subheader("Cada data de instalação")
        st.caption("Uma coorte por data em que estações entraram em operação.")
        LIM = 1.2  # +/-120%: alem disso uma coorte de 2 armadilhas achata o resto
        fora = co[co.efeito_ido.abs() > LIM]
        g = alt.Chart(co).mark_bar().encode(
            x=alt.X("coorte:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("efeito_ido:Q", title="Efeito no IDO", axis=alt.Axis(format="+.0%"),
                    scale=alt.Scale(domain=[-LIM, LIM], clamp=True)),
            color=alt.condition(alt.datum.efeito_ido < 0,
                                alt.value("#3987E5"), alt.value("#E0703A")),
            tooltip=[alt.Tooltip("coorte:N", title="Instalação"),
                     alt.Tooltip("armadilhas_tratadas:Q", title="Armadilhas"),
                     alt.Tooltip("variacao_tratadas:Q", format="+.1%", title="Variação tratadas"),
                     alt.Tooltip("variacao_controle:Q", format="+.1%", title="Variação controle"),
                     alt.Tooltip("efeito_ido:Q", format="+.1%", title="Efeito")])
        st.altair_chart(g.properties(height=240), use_container_width=True)
        st.caption("Azul é queda do IDO, laranja é alta. A dispersão entre coortes é o que "
                   "alarga o intervalo de confiança do efeito geral.")
        if len(fora):
            qs = ", ".join(f"{x.coorte} ({x.efeito_ido * 100:+.0f}%, {int(x.armadilhas_tratadas)} armadilhas)"
                           for _, x in fora.iterrows())
            st.caption(f"Fora da escala do gráfico, com o valor real: {qs}. "
                       "São coortes de pouquíssimas armadilhas, onde o percentual oscila muito.")
        with st.expander("Ver a tabela das coortes"):
            t = co.assign(**{
                "Instalação": co.coorte,
                "Armadilhas": co.armadilhas_tratadas,
                "Variação tratadas": (co.variacao_tratadas * 100).round(1),
                "Variação controle": (co.variacao_controle * 100).round(1),
                "Efeito (p.p. de %)": (co.efeito_ido * 100).round(1)})
            st.dataframe(t[["Instalação", "Armadilhas", "Variação tratadas",
                            "Variação controle", "Efeito (p.p. de %)"]],
                         hide_index=True, use_container_width=True)

    st.divider()
    st.caption(
        "O que esta tela mede é **associação, não causa comprovada**. O histórico de EDLs começa "
        "em 2024, a janela é curta, e as estações foram instaladas justamente onde a infestação "
        "já era pior — o que faz a comparação partir desfavorável."
    )


def pagina_qualidade() -> None:
    u = st.session_state.usuario
    st.header("Qualidade dos dados")
    st.caption(
        "O que o pipeline verificou, o que ele alterou no caminho e o dicionário das tabelas "
        "que ele produz. As verificações e o dicionário valem para a base inteira; os valores "
        f"alterados aparecem só do seu recorte ({u.area})."
    )

    v = dados.verificacoes()
    if len(v):
        passou = int((v.resultado.astype(str).str.strip() == "passou").sum())
        st.subheader(f"Verificações automáticas — {passou} de {len(v)} passaram")
        if passou == len(v):
            st.success("Todas as verificações passaram nesta execução.")
        else:
            st.error(f"{len(v) - passou} verificação(ões) não passaram. Veja abaixo.")
        v2 = v.assign(**{"Verificação": v.verificacao,
                         "Resultado": v.resultado.astype(str).str.strip()})
        st.dataframe(v2[["Verificação", "Resultado"]], hide_index=True, use_container_width=True)
        st.caption("Elas rodam a cada execução do pipeline e ficam gravadas no banco, "
                   "então a conferência é refeita toda vez — não é um teste de uma vez só.")

    a = dados.auditoria_resumo(u)
    if len(a):
        st.subheader("O que o tratamento alterou")
        st.caption(
            "O pipeline não corrige nada em silêncio: cada valor alterado fica guardado com o "
            "original, o valor tratado e a regra que decidiu. É o que permite a GEVACZ conferir."
        )
        st.dataframe(a[["O que o pipeline alterou", "Valores"]], hide_index=True,
                     use_container_width=True)
        rotulo_para_tabela = dict(zip(a["O que o pipeline alterou"], a["tabela"]))
        escolha = st.selectbox("Ver exemplos de", list(rotulo_para_tabela))
        tabela_escolhida = rotulo_para_tabela[escolha]
        ex = dados.auditoria_exemplos(tabela_escolhida, u)
        if u.visitante and tabela_escolhida in dados.AUDITORIA_SEM_EXEMPLOS_PARA_VISITANTE:
            st.info("No modo visitante estes exemplos ficam ocultos: eles mostram a coordenada e a "
                    "anotação originais da planilha, que localizam o imóvel. A contagem acima é a mesma.")
        elif len(ex):
            st.dataframe(tracos(ex), hide_index=True, use_container_width=True)
            st.caption(f"Primeiras {len(ex)} linhas do recorte ({u.area})."
                       + (" A tabela completa está no banco, em `data/processed/miravec.sqlite`."
                          if u.perfil == "gestor" and not u.visitante else ""))
        else:
            st.info("Nenhum valor deste tipo foi alterado no seu recorte.")

    d = dados.dicionario()
    if len(d):
        st.subheader("Dicionário de dados")
        st.caption(f"{len(d)} tabelas em {d.camada.nunique()} camadas, da base bruta até a analítica.")
        for camada in ["bruto", "tratado", "analitico", "controle"]:
            parte = d[d.camada == camada]
            if not len(parte):
                continue
            with st.expander(f"Camada {camada} — {len(parte)} tabelas",
                             expanded=(camada == "analitico")):
                p2 = parte.assign(**{"Tabela": parte.tabela, "Grão": parte.grao,
                                     "Descrição": parte.descricao})
                st.dataframe(p2[["Tabela", "Grão", "Descrição"]], hide_index=True,
                             use_container_width=True)
        st.download_button("Baixar o dicionário (CSV)",
                           d.to_csv(index=False).encode("utf-8-sig"),
                           "dicionario_de_dados.csv", "text/csv")

    lac = dados.lacunas_da_base()
    if len(lac):
        st.subheader("O que ainda falta na base")
        st.caption(
            "Não é erro do pipeline: é informação que nunca chegou na planilha e só a GEVACZ "
            "pode preencher. Está aqui para que ninguém leia os números sem saber do que eles "
            "não dão conta."
        )
        v = lac.assign(Quantos=lac.Quantos.map(lambda q: f"{q:,}".replace(",", ".")))
        st.dataframe(v, hide_index=True, use_container_width=True)
        st.caption("O raio de alcance da EDL, de 500 m, também é uma premissa a confirmar "
                   "com a equipe: é ela que define o que conta como coberto.")

    fp = dados.impressao_digital()
    if len(fp):
        st.subheader("Impressão digital da rodada")
        dado = fp[fp.tipo == "dado"]
        codigo = fp[fp.tipo == "codigo"]
        st.caption(
            f"O pipeline guarda o sha256 de cada arquivo que leu ({len(dado)} planilhas e "
            f"arquivos de apoio) e de cada script que executou ({len(codigo)}). "
            "Quem avaliar pode rodar de novo e conferir que chegou ao mesmo resultado: "
            "mesma entrada, mesmo código, mesmo número."
        )
        v = fp.assign(**{"Arquivo": fp.arquivo, "O que é": fp.tipo.map(
                             {"dado": "dado de entrada", "codigo": "código do pipeline"}),
                         "Tamanho": fp.bytes.map(lambda b: f"{b/1024:,.0f} KB".replace(",", ".")),
                         "sha256": fp.sha256.str.slice(0, 16) + "…"})
        st.dataframe(v[["Arquivo", "O que é", "Tamanho", "sha256"]], hide_index=True,
                     use_container_width=True, height=280)
        st.download_button("Baixar as impressões digitais (CSV)",
                           fp.to_csv(index=False).encode("utf-8-sig"),
                           "impressao_digital.csv", "text/csv")


def pagina_distancia() -> None:
    import altair as alt

    u = st.session_state.usuario
    st.header("Distância e ovos")
    st.caption(f"Recorte: {u.area} · cada armadilha classificada pela distância até a EDL mais próxima")

    d = dados.por_faixa_de_distancia(u)
    if d.empty:
        st.info("Sem armadilhas com distância calculada no seu recorte.")
        return

    st.subheader("O IPO não distingue estar perto de estar longe")
    base = alt.Chart(d).encode(y=alt.Y("faixa:N", title=None, sort=list(d.faixa)))
    g_ipo = base.mark_point(size=180, filled=True, opacity=1, color="#E0703A").encode(
        x=alt.X("ipo:Q", title="IPO — % de armadilhas com ovo",
                scale=alt.Scale(domain=[90, 100], nice=False, zero=False)),
        tooltip=[alt.Tooltip("faixa:N", title="Faixa"), alt.Tooltip("ipo:Q", format=".1f", title="IPO %"),
                 alt.Tooltip("armadilhas:Q", title="Armadilhas")])
    g_ido = base.mark_bar(color="#3987E5").encode(
        x=alt.X("ido:Q", title="IDO — ovos por armadilha positiva"),
        tooltip=[alt.Tooltip("faixa:N", title="Faixa"), alt.Tooltip("ido:Q", format=".0f", title="IDO"),
                 alt.Tooltip("armadilhas:Q", title="Armadilhas")])
    st.altair_chart(
        alt.vconcat(g_ipo.properties(height=150, title="IPO — eixo de 90 a 100%, para mostrar o quanto ele não varia"),
                    g_ido.properties(height=150, title="IDO")),
        use_container_width=True)

    faixas = list(d.faixa)
    variacao = d.ipo.max() - d.ipo.min()
    st.warning(
        f"Entre a faixa mais próxima e a mais distante, o IPO varia **{variacao:.1f} ponto percentual**. "
        "Praticamente toda armadilha do Recife tem ovo, então o índice está no teto e **não serve "
        "para decidir onde agir**. Quem discrimina é o IDO."
    )
    if len(d) > 1 and d.iloc[-1].ido < d.iloc[0].ido:
        st.info(
            f"Repare que o IDO é **menor** na faixa mais distante ({d.iloc[-1].ido:.0f}) do que na mais "
            f"próxima ({d.iloc[0].ido:.0f}). Isso não quer dizer que a EDL piora a situação: as estações "
            "foram instaladas justamente onde a infestação já era maior. É viés de seleção, e é por isso "
            "que a medição de eficácia usa grupo de controle em vez de comparar faixas."
        )

    t = d.assign(**{"Faixa": d.faixa, "Armadilhas": d.armadilhas,
                    "Leituras examinadas": d.examinadas,
                    "IPO %": d.ipo.round(1), "IDO": d.ido.round(0)})
    st.dataframe(t[["Faixa", "Armadilhas", "Leituras examinadas", "IPO %", "IDO"]],
                 hide_index=True, use_container_width=True)

    o = dados.distribuicao_de_ovos(u)
    if len(o):
        st.subheader("Quantos ovos tem uma palheta positiva")
        g = alt.Chart(o).mark_bar(color="#3987E5").encode(
            x=alt.X("faixa:N", title="Ovos na leitura", sort=list(o.faixa), axis=alt.Axis(labelAngle=0)),
            y=alt.Y("leituras:Q", title="Leituras positivas"),
            tooltip=[alt.Tooltip("faixa:N", title="Faixa"),
                     alt.Tooltip("leituras:Q", format=",.0f", title="Leituras"),
                     alt.Tooltip("pct:Q", format=".1f", title="% do total")])
        st.altair_chart(g.properties(height=220), use_container_width=True)
        acima = o[o.faixa.astype(str).isin(["501 a 1.000", "mais de 1.000"])].leituras.sum()
        # num() formata so os numeros: um replace(",", ".") no texto todo trocava a virgula da frase
        st.caption(
            f"De {num(o.leituras.sum())} leituras positivas, {num(acima)} passam de 500 ovos "
            f"({num(100 * acima / o.leituras.sum(), 1)}%). A maior parte da infestação está espalhada em "
            "muitas armadilhas de contagem média, não concentrada em poucos focos enormes."
        )


def pagina_cadastro() -> None:
    u = st.session_state.usuario
    st.header("Cadastro de EDLs")
    st.caption(f"Recorte: {u.area} · locais com estação disseminadora de larvicida")

    d = dados.cadastro_edl(u)
    if d.empty:
        st.info("Nenhuma estação no seu recorte.")
        return

    ativas = d[d.status.astype(str).str.lower() == "ativa"]
    c = st.columns(3)
    c[0].metric("Locais cadastrados", num(len(d)))
    c[1].metric("Locais com estação ativa", num(len(ativas)))
    c[2].metric("Estações ativas", num(int(ativas.qt_edl.fillna(0).sum())))

    busca = st.text_input("Buscar por nome, bairro ou código", placeholder="BOA VIAGEM, SAMU, DS1-001...")
    if busca.strip():
        alvo = busca.strip().upper()
        m = (d.nome_pe.fillna("").str.upper().str.contains(alvo, regex=False)
             | d.bairro.fillna("").str.upper().str.contains(alvo, regex=False)
             | d.id_edl.fillna("").str.upper().str.contains(alvo, regex=False))
        d = d[m]
        st.caption(f"{len(d)} local(is) encontrado(s).")

    t = d.assign(**{"Código": d.id_edl, "DS": d.ds, "Bairro": d.bairro,
                    "Local": d.nome_pe, "Tipo": d.tipo_pe,
                    "Estações": d.qt_edl, "Situação": d.status,
                    "Instalação": d.data_instalacao, "Origem da coordenada": d.coord_fonte})
    st.dataframe(tracos(t[["Código", "DS", "Bairro", "Local", "Tipo", "Estações",
                           "Situação", "Instalação", "Origem da coordenada"]]),
                 hide_index=True, use_container_width=True)
    st.download_button("Baixar o cadastro (CSV)", t.to_csv(index=False).encode("utf-8-sig"),
                       "cadastro_edl.csv", "text/csv")
    st.caption(
        "O **logradouro não aparece aqui nem no arquivo baixado**, de propósito: o app pode ser "
        "publicado numa URL aberta, e endereço de imóvel é dado que não deve sair da GEVACZ. "
        "A coluna existe no banco interno, para quem precisa ir a campo."
    )

PAGINAS = {
    "visao":      (pagina_visao, "Visão geral", ":material/dashboard:"),
    "area":       (pagina_area, "Minha área", ":material/home_pin:"),
    "mapa":       (pagina_mapa, "Mapa", ":material/map:"),
    "contexto":   (pagina_contexto, "Contexto", ":material/rainy:"),
    "instalar":   (pagina_instalar, "Onde instalar", ":material/add_location_alt:"),
    "distancia":  (pagina_distancia, "Distância e ovos", ":material/straighten:"),
    "eficacia":   (pagina_eficacia, "Eficácia das EDLs", ":material/science:"),
    "cadastro":   (pagina_cadastro, "Cadastro de EDLs", ":material/inventory_2:"),
    "pendencias": (pagina_pendencias, "Conferir na origem", ":material/fact_check:"),
    "qualidade":  (pagina_qualidade, "Qualidade dos dados", ":material/verified:"),
    "assistente": (pagina_assistente, "Assistente IA", ":material/smart_toy:"),
    "usuarios":   (pagina_usuarios, "Usuários", ":material/group:"),
    "conta":      (pagina_conta, "Minha conta", ":material/account_circle:"),
}


def _estilo_global() -> None:
    """Dois ajustes de contraste que o tema sozinho não resolve (WCAG AA pede 4,5:1):
    - botão principal com fundo #2B6FCB: texto branco a 4,95:1. O tema mantém o azul da
      EDL (#3987E5), que é o que passa como texto sobre o fundo escuro;
    - código dentro de legenda: o Streamlit apaga a legenda inteira (opacidade 0,6) e o
      verde do código caía para 3,2:1. Mais claro, fica em 5,1:1 depois de apagado."""
    st.markdown(
        "<style>button[kind^='primary']{background-color:#2B6FCB!important;border-color:#2B6FCB!important}"
        "button[kind^='primary']:hover{background-color:#245FAF!important;border-color:#245FAF!important}"
        "[data-testid='stCaptionContainer'] code{color:#B5E0CC!important}"
        "</style>", unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def _preparo() -> preparo.Preparo:
    return preparo.Preparo()


def preparo_dos_dados() -> preparo.Preparo | None:
    """Sem o banco do pipeline e com o Neon configurado (o app publicado), gera os dados do Neon.

    Começa na primeira visita, antes do login, para o pipeline rodar enquanto a pessoa entra.
    O cache_resource garante uma execução só, mesmo com várias pessoas abrindo o app ao mesmo tempo.
    """
    if dados.BANCO_PIPELINE.exists():
        return None
    ler_env_local()
    return _preparo() if preparo.tem_neon() else None


@st.fragment(run_every=3)
def _acompanhar_preparo(p: preparo.Preparo) -> None:
    if not p.rodando:
        st.rerun()
    st.info(f"Preparando os dados a partir do Neon ({p.etapa}, {p.minutos}). Isso só acontece quando o "
            "app reinicia e leva alguns minutos. As páginas de dados aparecem sozinhas quando terminar.")


def aviso_preparo(u: auth.Usuario, p: preparo.Preparo) -> None:
    if p.rodando:
        _acompanhar_preparo(p)
        return
    if p.ok and dados.BANCO_PIPELINE.exists():
        st.rerun()
    st.error("Não foi possível gerar os dados a partir do Neon. As páginas de dados ficam vazias até "
             "isso ser resolvido." + ("" if u.perfil == "gestor" else " Avise o gestor da GEVACZ."))
    if u.perfil == "gestor" and not u.visitante:
        with st.expander("Fim da saída do pipeline"):
            st.code("\n".join(p.saida) or "(sem saída)", language="text")
        if st.button("Tentar de novo"):
            _preparo.clear()
            st.rerun()


def main() -> None:
    ler_env_local()
    _estilo_global()
    p = preparo_dos_dados()
    u = usuario_atual()
    if not u:
        tela_login()
        return
    if u.trocar_senha and not u.visitante and not auth.eh_demo(u.email):
        tela_trocar_senha(u, obrigatoria=True)
        return
    with st.sidebar:
        st.markdown(f"**{u.nome}**  \n{u.perfil_nome} · {u.area}")
        if st.button("Sair" if not u.visitante else "Sair do modo visitante", use_container_width=True):
            sair("Você saiu.")
            st.rerun()
        try:
            e = dados.ultima_execucao()
            st.caption(f"Dados do pipeline de {str(e.get('fim', ''))[:16]} · fonte: {e.get('fonte', '?')}")
        except dados.SemDados:
            pass
        if not u.visitante:
            st.caption(f"Usuários em: {banco().onde}")
    if u.visitante:
        st.info(f"**Modo visitante**, vendo como {u.perfil_nome[0].lower()}{u.perfil_nome[1:]} ({u.area}). Só leitura: nada do que "
                "você fizer é gravado, e as armadilhas aparecem em posição aproximada, para não "
                "identificar as casas onde estão (LGPD).", icon=":material/visibility:")
    if p is not None:
        aviso_preparo(u, p)
    # so as paginas do perfil entram no menu; as outras nem existem para ele
    paginas = [st.Page(PAGINAS[k][0], title=PAGINAS[k][1], icon=PAGINAS[k][2], url_path=k)
               for k in auth.paginas(u)]
    try:
        st.navigation(paginas).run()
    except dados.SemDados as e:
        if p is None:
            st.error(str(e))
        elif p.rodando:
            st.caption("Esta página aparece quando os dados terminarem de ser preparados.")
        else:
            st.caption("Esta página precisa dos dados do pipeline.")


main()
