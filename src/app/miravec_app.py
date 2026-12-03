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

st.set_page_config(page_title="MIRAVEC", page_icon="🦟", layout="wide")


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


def conferencias() -> pd.DataFrame:
    return pd.DataFrame(banco().consultar("SELECT chave, status, nota, email, quando FROM miravec_conferencias"),
                        columns=["chave", "status", "nota", "email", "quando"])


# --- Telas de acesso -----------------------------------------------------------

def tela_login() -> None:
    _, meio, _ = st.columns([1, 1.2, 1])
    with meio:
        st.title("MIRAVEC")
        st.caption("Ovitrampas e estações disseminadoras · GEVACZ Recife")
        if st.session_state.get("aviso"):
            st.info(st.session_state.pop("aviso"))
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

def num(x, casas=0):
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pagina_visao() -> None:
    u = st.session_state.usuario
    st.header("Visão geral" if u.perfil == "gestor" else f"Meu distrito: DS {u.ds}")
    st.caption(f"Recorte: {u.area}")
    i = dados.indicadores(u, conferencias())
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
        g_ido = base.mark_line(color="#2A78D6", point=True).encode(
            y=alt.Y("ido:Q", title="IDO — ovos por armadilha positiva"),
            tooltip=[alt.Tooltip("ciclo_rotulo:N", title="Ciclo"),
                     alt.Tooltip("ido:Q", format=".0f", title="IDO"),
                     alt.Tooltip("examinadas:Q", format=",.0f", title="Examinadas")])
        g_ipo = base.mark_line(color="#C04C1B", point=True).encode(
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
    st.dataframe(t, hide_index=True, use_container_width=True,
                 column_config={"mapa": st.column_config.LinkColumn("mapa", display_text="abrir"),
                                "ovos": st.column_config.NumberColumn(format="%d"),
                                "ano": st.column_config.NumberColumn(format="%d")})
    st.download_button("Baixar para levar a campo (CSV)", t.to_csv(index=False).encode("utf-8-sig"),
                       "minha_area.csv", "text/csv")


def pagina_pendencias() -> None:
    u = st.session_state.usuario
    st.header("Conferir na origem")
    st.caption(f"Recorte: {u.area} · leituras que o pipeline não decide sozinho; confira na planilha e responda")
    p = dados.pendencias(u, conferencias())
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
    st.dataframe(mostrar[["ano", "ciclo", "DS", "bairro", "armadilha", "ovos", "situação", "coleta", "leitura",
                          "digitação", "motivo", "status", "observação", "respondido por", "em"]],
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
        if st.form_submit_button("Registrar", type="primary"):
            banco().executar("INSERT INTO miravec_conferencias VALUES (?, ?, ?, ?, ?)",
                             (chave, status, nota.strip() or None, u.email, agora()))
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
            ds=lista.ds.map(lambda d: f"DS {d}" if d else ""),
            bairros=lista.bairros.fillna("").str.replace(";", ", ").str.title(),
            ativo=lista.ativo.map({1: "sim", 0: "não"}),
            trocar_senha=lista.trocar_senha.map({1: "sim", 0: "não"}),
            criado_em=lista.criado_em.str[:16].str.replace("T", " "),
            ultimo_login=lista.ultimo_login.fillna("").str[:16].str.replace("T", " ")
        ).rename(columns={"email": "e-mail", "ds": "distrito", "trocar_senha": "senha provisória",
                          "criado_em": "criado em (UTC)", "ultimo_login": "último acesso (UTC)"})
        st.dataframe(tabela, hide_index=True, use_container_width=True)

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
        outros = [e for e in lista.email if e != u.email]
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
    st.write(f"**{u.nome}** · {u.email}")
    st.write(f"Perfil: {u.perfil_nome} · Recorte: {u.area}")
    tela_trocar_senha(u, obrigatoria=False)

# paleta acessível testada para daltonismo e contraste (docs/acessibilidade.md): laranja claro -> escuro, EDL em azul
CORES_CLASSE = {0: [185, 189, 181], 1: [236, 149, 98], 2: [224, 112, 58], 3: [192, 76, 27],
                4: [138, 53, 16], 5: [42, 120, 214]}


def pagina_mapa() -> None:
    import pydeck as pdk
    u = st.session_state.usuario
    st.header("Mapa")
    st.caption(f"Recorte: {u.area} · coletas de {dados.janela_do_mapa()}")
    p = dados.pontos_do_mapa(u).dropna(subset=["lat", "lon"])
    if p.empty:
        st.warning("Nenhum ponto no seu recorte.")
        return
    modo = st.radio("Mostrar", ["armadilhas e EDLs", "mapa de calor (células de 500 m)"], horizontal=True)
    camadas = []
    if modo.startswith("mapa de calor"):
        g = dados.grade_calor(u)
        if g.empty:
            st.info("O mapa de calor aparece depois da próxima execução do pipeline.")
            return
        q = g.ido.quantile([0.25, 0.5, 0.75]).tolist()
        g["cor"] = [CORES_CLASSE[1 + sum(v >= x for x in q)] + [190] for v in g.ido]
        g["poligono"] = [[[a, b], [c, b], [c, d], [a, d]] for a, b, c, d in
                         zip(g.lon_min, g.lat_min, g.lon_max, g.lat_max)]
        camadas.append(pdk.Layer("PolygonLayer", g, get_polygon="poligono", get_fill_color="cor",
                                 get_line_color=[71, 82, 76, 140], line_width_min_pixels=1, pickable=True))
        dica = "IDO {ido} · {armadilhas} armadilhas · {quentes} pontos quentes, {prioridade} sem EDL"
        st.caption("Cada célula tem 500 m de lado e pelo menos 3 armadilhas; a cor é o quartil do IDO "
                   "entre as células. Célula com uma armadilha só não aparece: não descreve uma área.")
    else:
        p["cor"] = [CORES_CLASSE[int(c)] + [230] for c in p.classe_ordem]
        p["raio"] = [55 if t == "EDL" else 40 for t in p.tipo]
        p["contorno"] = [[0, 0, 0, 255] if pr == "sim" else [71, 82, 76, 220] for pr in p.prioridade]
        p["ido_txt"] = [f"IDO {v:.0f}" if pd.notna(v) else "" for v in p.ido]
        camadas.append(pdk.Layer("ScatterplotLayer", p, get_position=["lon", "lat"], get_fill_color="cor",
                                 get_radius="raio", radius_min_pixels=3, stroked=True, get_line_color="contorno",
                                 line_width_min_pixels=1, pickable=True))
        dica = "{tipo} {id} · {bairro} · {classe} {ido_txt}"
        legenda = sorted(p[["classe_ordem", "classe"]].drop_duplicates().itertuples(index=False))
        st.markdown(" ".join(
            f"<span style='display:inline-block;width:.8em;height:.8em;border-radius:50%;"
            f"background:rgb({','.join(map(str, CORES_CLASSE[int(o)]))});border:1px solid #555'></span> {c}&nbsp;&nbsp;"
            for o, c in legenda), unsafe_allow_html=True)
        st.caption("Contorno preto: ponto quente sem EDL a até 500 m (prioridade).")
    contorno = dados.contorno_bairros()
    if contorno:
        camadas.insert(0, pdk.Layer("GeoJsonLayer", contorno, stroked=True, filled=False,
                                    get_line_color=[90, 90, 90, 150], line_width_min_pixels=1))
    vista = pdk.ViewState(latitude=float(p.lat.mean()), longitude=float(p.lon.mean()),
                          zoom=12 if u.perfil == "gestor" else 13)
    st.pydeck_chart(pdk.Deck(layers=camadas, initial_view_state=vista, tooltip={"text": dica},
                             map_style=None), use_container_width=True)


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
            "Ainda não há dados externos carregados no banco analítico. No terminal (com o `.venv` ativo), rode:\n\n"
            "```powershell\n"
            '$env:PYTHONPATH = "src"\n'
            "python -m pipeline.extracao.externas\n"
            "python main.py --fonte planilhas --forcar\n"
            "```"
        )
        return
    s = s.assign(semana=pd.to_datetime(s.semana)).sort_values("semana")
    s = s[s.semana >= s.semana[s.ido_recorte.notna()].min()]
    prev = dados.previsao_chuva()
    c = st.columns(3)
    if "casos_dengue" in s and s.casos_dengue.notna().any():
        ult = s[s.casos_dengue.notna()].iloc[-1]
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
        "- **IDO (linha azul):** média de ovos por armadilha positiva no recorte — indica a pressão do *Aedes aegypti* em campo "
        "(semanas com menos de 30 armadilhas examinadas ficam ocultas para evitar ruído).\n"
        "- **Casos de dengue (barras laranja):** notificações semanais no Recife (InfoDengue) — mostra quando a transmissão clínica sobe.\n"
        "- **Chuva semanal em mm (barras azul-claro):** acumulado semanal (Open-Meteo) — chuvas reativam criadouros e tendem a elevar o IDO nas semanas seguintes."
    )

    # semana com poucas armadilhas examinadas no recorte dá um IDO que salta à toa
    s.loc[s.examinadas_recorte < 30, "ido_recorte"] = None
    base = alt.Chart(s).encode(x=alt.X("semana:T", title=None, axis=alt.Axis(format="%m/%Y")))
    g_ido = base.mark_line(color="#2A78D6", point=True).encode(
        y=alt.Y("ido_recorte:Q", title=f"IDO ({u.area})"),
        tooltip=[alt.Tooltip("semana:T", format="%d/%m/%Y"), alt.Tooltip("ido_recorte:Q", format=".0f", title="IDO")])
    graficos = [g_ido.properties(height=180, title=f"Índice de Densidade de Ovos — IDO ({u.area})")]
    if "casos_dengue" in s:
        graficos.append(base.mark_bar(color="#C04C1B").encode(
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
def _banco_assistente_sqlite(perfil: str, ds: str | None, bairros: tuple[str, ...]) -> BancoRecortadoSQLite:
    u_recorte = auth.Usuario(email="recorte@miravec", nome="recorte", perfil=perfil, ds=ds, bairros=bairros)
    return BancoRecortadoSQLite(dados.BANCO_PIPELINE, u_recorte, limite=50)


def _obter_banco_assistente(u: auth.Usuario, fonte_escolhida: str):
    if u.perfil == "gestor" and fonte_escolhida == "Banco Neon (PostgreSQL)":
        # só o papel de leitura: a URL do DATABASE_URL escreve no banco e lê as senhas
        url_neon = os.environ.get("NEON_LEITURA")
        if url_neon:
            return BancoComLimite(url_neon, limite=50)
    return _banco_assistente_sqlite(u.perfil, u.ds, u.bairros)


def pagina_assistente() -> None:
    ler_env_local()
    u = st.session_state.usuario
    st.header("Assistente IA")
    st.caption(
        f"Recorte: {u.area} · modo **somente leitura** (mesma base e regras do servidor MCP em `mcp_server/`)"
    )

    fonte_escolhida = "Banco analítico MIRAVEC (SQLite)"
    url_neon = os.environ.get("NEON_LEITURA")
    if u.perfil == "gestor" and url_neon:
        opcoes = ["Banco analítico MIRAVEC (SQLite)", "Banco Neon (PostgreSQL)"]
        padrao = 0 if dados.BANCO_PIPELINE.exists() else 1
        fonte_escolhida = st.radio("Fonte consultada pelo agente", opcoes, index=padrao, horizontal=True)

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
        st.info(
            "Para conversar com o Assistente IA em português, adicione sua chave do DeepSeek no `.env.local` "
            "(nunca no GitHub):\n\n"
            "```env\n"
            "DEEPSEEK_API_KEY=sk-...\n"
            "LLM_BASE_URL=https://api.deepseek.com\n"
            f"MODELO={MODELO_PADRAO}\n"
            "```"
        )
        return

    chave_hist = f"chat_ia_{u.email}_{fonte_escolhida}"
    if chave_hist not in st.session_state:
        st.session_state[chave_hist] = []

    st.caption(f"Modelo ativo: `{modelo}` · dialeto: `{db.dialeto}`")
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
    pergunta_sugerida = None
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
        ponto = base.mark_point(size=160, filled=True, color="#2A78D6").encode(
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
                                alt.value("#2A78D6"), alt.value("#C04C1B")),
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
        ex = dados.auditoria_exemplos(rotulo_para_tabela[escolha], u)
        if len(ex):
            st.dataframe(ex, hide_index=True, use_container_width=True)
            st.caption(f"Primeiras {len(ex)} linhas do recorte ({u.area})."
                       + (" A tabela completa está no banco, em `data/processed/miravec.sqlite`."
                          if u.perfil == "gestor" else ""))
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

PAGINAS = {
    "visao":      (pagina_visao, "Visão geral", "📍"),
    "area":       (pagina_area, "Minha área", "📍"),
    "mapa":       (pagina_mapa, "Mapa", "🗺️"),
    "contexto":   (pagina_contexto, "Contexto", "🌧️"),
    "instalar":   (pagina_instalar, "Onde instalar", "🎯"),
    "eficacia":   (pagina_eficacia, "Eficácia das EDLs", "🧪"),
    "pendencias": (pagina_pendencias, "Conferir na origem", "✅"),
    "qualidade":  (pagina_qualidade, "Qualidade dos dados", "🔍"),
    "assistente": (pagina_assistente, "Assistente IA", "🤖"),
    "usuarios":   (pagina_usuarios, "Usuários", "👥"),
    "conta":      (pagina_conta, "Minha conta", "🔑"),
}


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
    if u.perfil == "gestor":
        with st.expander("Fim da saída do pipeline"):
            st.code("\n".join(p.saida) or "(sem saída)", language="text")
        if st.button("Tentar de novo"):
            _preparo.clear()
            st.rerun()


def main() -> None:
    p = preparo_dos_dados()
    u = usuario_atual()
    if not u:
        tela_login()
        return
    if u.trocar_senha:
        tela_trocar_senha(u, obrigatoria=True)
        return
    with st.sidebar:
        st.markdown(f"**{u.nome}**  \n{u.perfil_nome} · {u.area}")
        if st.button("Sair", use_container_width=True):
            sair("Você saiu.")
            st.rerun()
        try:
            e = dados.ultima_execucao()
            st.caption(f"Dados do pipeline de {str(e.get('fim', ''))[:16]} · fonte: {e.get('fonte', '?')}")
        except dados.SemDados:
            pass
        st.caption(f"Usuários em: {banco().onde}")
    if p is not None:
        aviso_preparo(u, p)
    # so as paginas do perfil entram no menu; as outras nem existem para ele
    paginas = [st.Page(PAGINAS[k][0], title=PAGINAS[k][1], icon=PAGINAS[k][2], url_path=k)
               for k in auth.PAGINAS_POR_PERFIL[u.perfil]]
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
