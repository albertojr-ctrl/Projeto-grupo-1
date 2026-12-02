"""As EDLs funcionaram? Diferença em diferenças, com uma coorte por data de instalação.

Para cada data de instalação d:
    tratadas = armadilhas cuja EDL mais antiga no raio foi instalada em d
    controle = armadilhas sem EDL no raio (nem EDL oculta no bairro)
    antes    = coletas de d-42 a d-1;  depois = coletas de d+28 a d+69 (o larvicida age na geração seguinte)

    efeito = (IDO tratadas depois / antes) ÷ (IDO controle depois / antes) − 1

Dividir pela variação do controle desconta a sazonalidade, que no Recife move o IDO mais do que
qualquer intervenção. O efeito geral é a média das coortes (no log, pesada pelo número de
armadilhas tratadas), com intervalo de 95% por bootstrap das armadilhas. Duas provas de robustez:
o efeito deve crescer perto da EDL (250, 350, 500 m) e o placebo (a mesma conta um ano antes,
quando não havia EDL) deve dar zero.
"""
import numpy as np
import pandas as pd

from ..config import (DEFASAGEM_D, JANELA_ANTES_D, JANELA_DEPOIS_D, N_BOOTSTRAP, PLACEBO_D,
                      RAIO_PADRAO_M, RAIOS_SENSIBILIDADE, SEMENTE)
from .cobertura import edl_com_coordenada
from ..util import matriz_distancias

D = lambda n: pd.Timedelta(days=n)


def grupos(cobertura, edl, raio_m=RAIO_PADRAO_M, raio_controle_m=None):
    """Tratada, controle ou fora; e a data da primeira EDL no raio.

    Com qualquer EDL sem data no raio, a armadilha fica fora: não dá para saber quando o efeito
    começaria. Sem EDL no raio mas em bairro com EDL oculta, também fica fora do controle.
    Com raio_controle_m > raio_m, armadilhas entre os dois raios ficam fora (controle fixo).
    """
    e = edl_com_coordenada(edl)
    arm = cobertura[cobertura.lat.notna()].copy()
    dist = matriz_distancias(arm.lat, arm.lon, e.lat, e.lon)
    perto = dist <= raio_m
    raio_ctrl = raio_controle_m if raio_controle_m is not None else raio_m
    perto_ctrl = dist <= raio_ctrl
    dias = ((e.data_instalacao - pd.Timestamp("1970-01-01")).dt.days).to_numpy(float)   # NaN = sem data
    sem_data = np.isnan(dias)
    arm["n_edl_raio"] = perto.sum(axis=1)
    arm["tem_edl_sem_data"] = (perto & sem_data).any(axis=1)
    primeira = np.where(perto & ~sem_data, dias, np.inf).min(axis=1)
    primeira[(arm.n_edl_raio == 0) | arm.tem_edl_sem_data] = np.nan
    arm["primeira_instalacao"] = pd.Timestamp("1970-01-01") + pd.to_timedelta(primeira, unit="D")
    sem_edl_ctrl = perto_ctrl.sum(axis=1) == 0
    arm["grupo"] = np.select([sem_edl_ctrl & ~arm.edl_oculta_no_bairro,
                              (arm.n_edl_raio > 0) & ~arm.tem_edl_sem_data], ["controle", "tratada"], "fora")
    return arm[["id_ovt", "ds", "bairro", "lat", "lon", "n_edl_raio", "tem_edl_sem_data",
                "primeira_instalacao", "grupo"]].reset_index(drop=True)


def somas_por_coorte(tidy, g, deslocamento_d=0, so_coortes=None):
    """Ovos, positivas e examinadas por armadilha, coorte e janela (antes/depois).

    deslocamento_d empurra as janelas para trás sem mudar os grupos: é o placebo.
    Só entra a coorte com as duas janelas inteiras na base e com armadilha positiva nas
    quatro células (tratada/controle × antes/depois).
    """
    inicio, fim = tidy.dt_coleta.min(), tidy.dt_coleta.max()
    desl = D(deslocamento_d)
    datas = pd.Series(g.primeira_instalacao[g.grupo == "tratada"].dropna().unique()).sort_values()
    datas = [d for d in datas if d - desl - D(JANELA_ANTES_D) >= inicio
             and d - desl + D(DEFASAGEM_D + JANELA_DEPOIS_D - 1) <= fim]
    if so_coortes is not None:
        datas = [d for d in datas if d in set(so_coortes)]
    l = tidy[tidy.dt_coleta.notna() & tidy.examinada][["id_ovt", "dt_coleta", "n_ovos", "positiva", "examinada"]]
    l = l.merge(g[["id_ovt", "grupo", "primeira_instalacao"]], on="id_ovt")
    l = l[l.grupo != "fora"]
    partes = []
    for d_real in datas:
        d = d_real - desl
        t = l[(l.grupo == "controle") | (l.primeira_instalacao == d_real)]
        antes = (t.dt_coleta >= d - D(JANELA_ANTES_D)) & (t.dt_coleta <= d - D(1))
        depois = (t.dt_coleta >= d + D(DEFASAGEM_D)) & (t.dt_coleta <= d + D(DEFASAGEM_D + JANELA_DEPOIS_D - 1))
        t = t.assign(janela=np.select([antes, depois], ["antes", "depois"], None))[antes | depois]
        s = t.groupby(["id_ovt", "grupo", "janela"]).agg(
            ovos=("n_ovos", "sum"), positivas=("positiva", "sum"), examinadas=("examinada", "sum")).reset_index()
        # painel balanceado: só entra a armadilha com leitura positiva tanto no "antes" quanto no "depois"
        pos = s[s.positivas > 0]
        ids_antes = set(pos.loc[pos.janela == "antes", "id_ovt"])
        ids_depois = set(pos.loc[pos.janela == "depois", "id_ovt"])
        s = s[s.id_ovt.isin(ids_antes & ids_depois)]
        celulas = set(zip(s.grupo[s.positivas > 0], s.janela[s.positivas > 0]))
        if len(celulas) == 4:
            partes.append(s.assign(coorte=d_real))
    if not partes:
        return pd.DataFrame(columns=["coorte", "id_ovt", "grupo", "janela", "ovos", "positivas", "examinadas"])
    s = pd.concat(partes, ignore_index=True)
    return s[["coorte", "id_ovt", "grupo", "janela", "ovos", "positivas", "examinadas"]]


def efeito_por_coorte(s):
    ordem = [f"{v}_{g}_{j}" for v in ("armadilhas", "ido", "ipo") for g in ("controle", "tratada")
             for j in ("antes", "depois")]
    colunas_saida = (["coorte"] + ordem +
                     ["armadilhas_tratadas", "variacao_tratadas", "variacao_controle", "efeito_ido", "efeito_ipo_pp"])
    if s.empty:
        return pd.DataFrame(columns=colunas_saida).assign(coorte=pd.Series(dtype="datetime64[ns]"))
    c = s.groupby(["coorte", "grupo", "janela"]).agg(
        armadilhas=("id_ovt", "nunique"), ovos=("ovos", "sum"), positivas=("positivas", "sum"),
        examinadas=("examinadas", "sum")).reset_index()
    c["ido"] = c.ovos / c.positivas
    c["ipo"] = 100 * c.positivas / c.examinadas
    w = c.pivot(index="coorte", columns=["grupo", "janela"], values=["armadilhas", "ido", "ipo"])
    w.columns = [f"{v}_{g}_{j}" for v, g, j in w.columns]
    w = w[ordem].reset_index()
    for k in ordem[:4]:
        w[k] = w[k].astype(int)
    w["armadilhas_tratadas"] = w[["armadilhas_tratada_antes", "armadilhas_tratada_depois"]].max(axis=1)
    w["variacao_tratadas"] = w.ido_tratada_depois / w.ido_tratada_antes - 1
    w["variacao_controle"] = w.ido_controle_depois / w.ido_controle_antes - 1
    w["efeito_ido"] = (w.ido_tratada_depois / w.ido_tratada_antes) / (w.ido_controle_depois / w.ido_controle_antes) - 1
    w["efeito_ipo_pp"] = (w.ipo_tratada_depois - w.ipo_tratada_antes) - (w.ipo_controle_depois - w.ipo_controle_antes)
    return w


def efeito_geral(efeito, pesos):
    """Média das coortes no log da razão (simétrica para quedas e altas), pesada pelas tratadas."""
    efeito, pesos = np.asarray(efeito, float), np.asarray(pesos, float)
    if len(efeito) == 0 or pesos.sum() == 0:
        return float("nan")
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.expm1((pesos * np.log1p(efeito)).sum() / pesos.sum()))


def bootstrap(s, n=N_BOOTSTRAP, semente=SEMENTE):
    """Reamostra armadilhas (não leituras: as da mesma armadilha não são independentes).

    Em cada réplica: um sorteio das armadilhas de controle, usado em todas as coortes, e um
    sorteio das tratadas dentro de cada coorte. Devolve os n efeitos gerais.
    """
    if s.empty:
        return np.array([])
    rng = np.random.default_rng(semente)
    larga = s.pivot_table(index=["coorte", "id_ovt", "grupo"], columns="janela",
                          values=["ovos", "positivas"], aggfunc="sum", fill_value=0)
    larga.columns = [f"{v}_{j}" for v, j in larga.columns]
    larga = larga.reset_index()
    for k in ("ovos_antes", "ovos_depois", "positivas_antes", "positivas_depois"):
        if k not in larga:
            larga[k] = 0
    coortes = sorted(larga.coorte.unique())
    ids_ctrl = sorted(larga.id_ovt[larga.grupo == "controle"].unique())
    pos = {i: k for k, i in enumerate(ids_ctrl)}
    campos = ["ovos_antes", "positivas_antes", "ovos_depois", "positivas_depois"]
    ctrl = np.zeros((len(ids_ctrl), len(coortes), 4))      # controle × coorte × campo
    trat = []
    for c_i, c in enumerate(coortes):
        t = larga[larga.coorte == c]
        k = t[t.grupo == "controle"]
        ctrl[[pos[i] for i in k.id_ovt], c_i, :] = k[campos].to_numpy(float)
        trat.append(t[t.grupo == "tratada"][campos].to_numpy(float))
    pesos = np.array([len(t) for t in trat], float)
    saida = np.empty(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        for r in range(n):
            vezes = np.bincount(rng.integers(0, len(ids_ctrl), len(ids_ctrl)), minlength=len(ids_ctrl))
            sc = np.tensordot(vezes, ctrl, axes=1)              # coorte × campo
            ef = np.empty(len(coortes))
            for c_i, t in enumerate(trat):
                st = t[rng.integers(0, len(t), len(t))].sum(axis=0)
                ef[c_i] = ((st[2] / st[3]) / (st[0] / st[1])) / ((sc[c_i, 2] / sc[c_i, 3]) / (sc[c_i, 0] / sc[c_i, 1])) - 1
            saida[r] = efeito_geral(ef, pesos)
    return saida


def _ic(b):
    b = b[~np.isnan(b)]
    return (float(np.quantile(b, 0.025)), float(np.quantile(b, 0.975))) if len(b) else (np.nan, np.nan)


def analisar(tidy, cobertura, edl, raio_m=RAIO_PADRAO_M):
    g = grupos(cobertura, edl, raio_m)
    s = somas_por_coorte(tidy, g)
    coortes = efeito_por_coorte(s)
    geral = efeito_geral(coortes.efeito_ido, coortes.armadilhas_tratadas)
    inf, sup = _ic(bootstrap(s))
    conclusao = ("sem coortes validas" if coortes.empty else
                 "queda do IDO atribuivel as EDLs" if sup < 0 else
                 "alta do IDO apesar das EDLs" if inf > 0 else "inconclusivo: o intervalo inclui zero")
    resumo = dict(
        raio_m=raio_m, janela_antes_d=JANELA_ANTES_D, defasagem_d=DEFASAGEM_D, janela_depois_d=JANELA_DEPOIS_D,
        n_coortes=len(coortes), armadilhas_tratadas=int(coortes.armadilhas_tratadas.sum()) if len(coortes) else 0,
        armadilhas_controle=int((g.grupo == "controle").sum()), armadilhas_fora=int((g.grupo == "fora").sum()),
        efeito_ido=geral, ic95_inf=inf, ic95_sup=sup, conclusao=conclusao)

    # sensibilidade ao raio: controle fixo fora do maior raio para isolar o efeito da distância
    raio_controle = max(RAIOS_SENSIBILIDADE)
    sens = []
    for r in RAIOS_SENSIBILIDADE:
        gr = grupos(cobertura, edl, r, raio_controle_m=raio_controle)
        sr = somas_por_coorte(tidy, gr)
        cr = efeito_por_coorte(sr)
        i_, s_ = _ic(bootstrap(sr))
        sens.append(dict(raio_m=r, armadilhas_tratadas=int(cr.armadilhas_tratadas.sum()) if len(cr) else 0,
                         armadilhas_controle=int((gr.grupo == "controle").sum()),
                         efeito_ido=efeito_geral(cr.efeito_ido, cr.armadilhas_tratadas), ic95_inf=i_, ic95_sup=s_))
    sens = pd.DataFrame(sens)

    # placebo: as mesmas coortes e grupos, um ano antes da instalação
    sp = somas_por_coorte(tidy, g, deslocamento_d=PLACEBO_D, so_coortes=list(coortes.coorte))
    cp = efeito_por_coorte(sp)
    pi, ps = _ic(bootstrap(sp))
    placebo = pd.DataFrame([dict(
        teste="placebo: um ano antes da instalacao", deslocamento_d=PLACEBO_D, n_coortes=len(cp),
        n_coortes_principal=len(coortes),
        armadilhas_tratadas=int(cp.armadilhas_tratadas.sum()) if len(cp) else 0,
        efeito_ido=efeito_geral(cp.efeito_ido, cp.armadilhas_tratadas), ic95_inf=pi, ic95_sup=ps)])
    resumo["placebo_efeito_ido"] = placebo.efeito_ido.iloc[0]
    resumo["placebo_inclui_zero"] = bool(pi < 0 < ps) if not (np.isnan(pi) or np.isnan(ps)) else False
    resumo["efeito_cresce_perto_da_edl"] = (
        False if sens.efeito_ido.isna().any() else bool((np.diff(sens.sort_values("raio_m").efeito_ido) >= 0).all())
    )
    return dict(grupos=g, coortes=coortes, resumo=pd.DataFrame([resumo]), sensibilidade=sens, placebo=placebo)
