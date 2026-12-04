"""Pipeline MIRAVEC: das planilhas da GEVACZ ao banco que o app lê.

    python -m pipeline                     Neon se houver DATABASE_URL; senão, planilhas
    python -m pipeline --fonte neon        tudo do banco (falha do banco PARA o pipeline)
    python -m pipeline --fonte planilhas   tudo de data/raw/ (sem internet)
    python -m pipeline --forcar            roda mesmo se nada mudou
    python -m pipeline --sem-externas      não usa InfoDengue, Open-Meteo, IBGE e INMET

As oito etapas:
    1 Extração    Neon ou planilhas, mais as respostas guardadas das APIs externas
    2 Tratamento  chaves, coordenadas, datas, contagens, cadastro de EDL, bairros
    3 Índices     IPO, IDO e tempo do processo
    4 Cobertura   distância de cada armadilha à EDL mais próxima
    5 Mapa        pontos quentes, onde instalar, persistência, mapa de calor
    6 Eficácia    diferença em diferenças, sensibilidade ao raio, placebo
    7 Contexto    casos, chuva e população cruzados com o IDO
    8 Carga       verificações, auditoria, SQLite, CSV, página web e manifesto
"""
import argparse
import sys
import time

import pandas as pd

from . import qualidade, saidas, tratamento
from .analise import cobertura as cob, contexto, eficacia, indices, mapa
from .carga import (ARQ_BANCO, ARQ_MANIFESTO, catalogo, gravar_banco, gravar_csv, impressao_digital,
                    nada_mudou)
from .config import DIR_AUDITORIA, DIR_LOGS, DIR_SAIDA
from .util import bloco, log, pct


class _Tee:
    """Tudo o que aparece na tela vai também para logs/pipeline_<data>.log."""
    def __init__(self, *saidas):
        self.saidas = saidas

    def write(self, s):
        for o in self.saidas:
            o.write(s)

    def flush(self):
        for o in self.saidas:
            o.flush()


def argumentos(argv=None):
    p = argparse.ArgumentParser(prog="python -m pipeline", description="Pipeline MIRAVEC")
    p.add_argument("--fonte", choices=["neon", "planilhas"])
    p.add_argument("--forcar", action="store_true")
    p.add_argument("--sem-externas", action="store_true")
    return p.parse_args(argv)


def extrair(fonte_pedida):
    from .extracao import neon, planilhas
    quer_neon = fonte_pedida == "neon" or (fonte_pedida is None and bool(neon.url_do_banco()))
    if not quer_neon:
        return planilhas.extrair(), "planilhas"
    try:
        return neon.extrair(), "neon"
    except Exception as e:
        # nunca troca de fonte sozinho: um resultado "lido do banco" não pode ter vindo de arquivo
        raise SystemExit(f"Não foi possível ler do Neon: {e}\nConfira com `python -m pipeline.extracao.neon testar`. "
                         "Para rodar sem o banco, de propósito: python -m pipeline --fonte planilhas")


def main(argv=None):
    args = argumentos(argv)
    DIR_SAIDA.mkdir(parents=True, exist_ok=True)
    DIR_LOGS.mkdir(exist_ok=True)
    arq_log = DIR_LOGS / f"pipeline_{time.strftime('%Y%m%d_%H%M%S')}.log"
    f_log = open(arq_log, "w", encoding="utf-8")
    sys.stdout = _Tee(sys.__stdout__, f_log)
    try:
        return _executar(args, arq_log)
    finally:
        sys.stdout = sys.__stdout__
        f_log.close()


def _executar(args, arq_log):
    from .extracao import externas

    # 1. Extração ------------------------------------------------------------------------
    bruto, fonte = extrair(args.fonte)
    ext = {} if args.sem_externas else externas.carregar(fonte)
    digital = pd.concat([impressao_digital(incluir_brutos=fonte == "planilhas"),
                         pd.DataFrame(bruto.get("digital", [])), pd.DataFrame(ext.get("digital", []))],
                        ignore_index=True)
    if not args.forcar and nada_mudou(digital):
        print("Nem os dados nem o código mudaram desde a última execução; o resultado continua válido.\n"
              "Para rodar mesmo assim: python -m pipeline --forcar")
        arq_log.unlink(missing_ok=True)
        return 0
    inicio = pd.Timestamp.now()
    print("=" * 62 + f"\nMIRAVEC - pipeline\n{inicio:%d/%m/%Y %H:%M:%S}\n" + "=" * 62)
    log("1 extração: ", f"Neon, {bruto['origem']['servidor']}" if fonte == "neon" else "planilhas de data/raw/")

    # 2. Tratamento ----------------------------------------------------------------------
    log("2 tratamento")
    leituras, historico = tratamento.preparar_leituras(bruto["leituras_2026"], bruto["leituras_hist"])
    geo = tratamento.preparar_geo(bruto["geo"])
    edl = tratamento.preparar_edl(bruto["edl_abas"], bruto["camadas_edl"])
    bairros = tratamento.preparar_bairros(bruto["camadas_bairros"])
    tidy = tratamento.juntar_coordenadas(leituras, geo)
    log("leituras por ano: ", "; ".join(f"{a} = {n}" for a, n in historico["por_ano"].items()))
    diag = dict(leituras=qualidade.diagnosticar_leituras(leituras), juncao=qualidade.diagnosticar_juncao(leituras, geo),
                espacial=qualidade.diagnosticar_espacial(geo, edl), historico=historico, origem=bruto["origem"])
    bloco("Base de leituras", diag["leituras"])
    bloco("Junção com o georreferenciamento", diag["juncao"])
    bloco("Qualidade espacial", diag["espacial"])

    # 3. Índices -------------------------------------------------------------------------
    log("3 índices")
    ind_ciclo = indices.calcular_indices(tidy, ["ano", "ciclo", "ds"])
    ind_bairro = indices.calcular_indices(tidy, ["bairro"])
    ind_mes = indices.serie_mensal(tidy)
    bloco("Índices por mês de coleta", ind_mes.assign(ipo=ind_mes.ipo.round(1), ido=ind_mes.ido.round(1),
                                                      mes=ind_mes.mes.dt.strftime("%Y-%m")))
    bloco("Tempo do processo, em dias", indices.resumir_latencia(tidy))

    # 4. Cobertura -----------------------------------------------------------------------
    log("4 cobertura")
    cobertura = cob.calcular_cobertura(cob.armadilhas(tidy), edl)
    confianca = cob.confiabilidade_por_ds(edl)
    bloco("EDL visível no mapa, por distrito", confianca)
    bloco("Cobertura por distrito", cob.resumo_cobertura(cobertura))

    # 5. Mapa ----------------------------------------------------------------------------
    log("5 mapa")
    m = mapa.gerar_mapa(tidy, cobertura, edl, bairros, gravar=False)
    meta = m["meta"]
    bloco(f"Mapa: coletas de {meta['janela'][0]} a {meta['janela'][1]}, raio de {meta['raio_m']} m",
          {"armadilhas no mapa": meta["ovitrampas"], "cobertas (%)": meta["pct_ovt_coberta"],
           "corte do ponto quente (IDO)": meta["corte_ido_quente"], "pontos quentes descobertos": meta["pontos_prioridade"]})
    bloco("Onde instalar primeiro (10 bairros)", m["ranking"].head(10)[
        ["posicao", "bairro", "ds", "pontos_quentes_descobertos", "ido", "pct_coberta"]])
    persist = mapa.persistencia(tidy, cobertura, excluir=m["fora"].id_ovt)
    bloco("Persistência: o ponto quente de hoje já era quente um ano antes?", persist.T.reset_index()
          .set_axis(["item", "valor"], axis=1))
    calor = mapa.grade_calor(m["armadilhas"])
    pontos = saidas.pontos_mapa(m["armadilhas"], edl)

    # 6. Eficácia ------------------------------------------------------------------------
    log("6 eficácia (diferença em diferenças, bootstrap de 1.000 réplicas)")
    ef = eficacia.analisar(tidy, cobertura, edl)
    bloco("Eficácia por data de instalação", pd.DataFrame(dict(
        coorte=ef["coortes"].coorte.dt.strftime("%Y-%m-%d"), tratadas=ef["coortes"].armadilhas_tratadas,
        variacao_tratadas=ef["coortes"].variacao_tratadas.map(pct), variacao_controle=ef["coortes"].variacao_controle.map(pct),
        efeito=ef["coortes"].efeito_ido.map(pct))))
    s = ef["sensibilidade"]
    bloco("Sensibilidade ao raio (o efeito deveria crescer perto da EDL)", pd.DataFrame(dict(
        raio_m=s.raio_m, tratadas=s.armadilhas_tratadas, controle=s.armadilhas_controle, efeito=s.efeito_ido.map(pct),
        ic95=[f"[{pct(a)}, {pct(b)}]" for a, b in zip(s.ic95_inf, s.ic95_sup)])))
    p = ef["placebo"]
    bloco("Placebo (um ano antes da instalação; deveria dar zero)", pd.DataFrame(dict(
        coortes=p.n_coortes, tratadas=p.armadilhas_tratadas, efeito=p.efeito_ido.map(pct),
        ic95=[f"[{pct(a)}, {pct(b)}]" for a, b in zip(p.ic95_inf, p.ic95_sup)])))
    r = ef["resumo"].iloc[0]
    log("conclusão: ", r.conclusao, "" if r.efeito_cresce_perto_da_edl else "; o efeito NÃO cresce perto da EDL")

    # 7. Contexto ------------------------------------------------------------------------
    ctx = {}
    if ext:
        log("7 contexto: ", ", ".join(ext["fontes"].fonte) if len(ext.get("fontes", [])) else "nenhuma fonte externa")
        ctx = contexto.analisar(tidy, edl, m["ranking"], ext)
        for nome, t in ctx.items():
            if nome == "contexto_defasagem":
                bloco("Contexto: correlação do IDO com casos e chuva, por defasagem", t)
    else:
        log("7 contexto: pulado (--sem-externas)")

    # 8. Verificações, auditoria e carga -------------------------------------------------
    log("8 carga")
    diag["verificacoes"] = qualidade.verificar(leituras, geo, edl)
    bloco("Verificações", diag["verificacoes"])
    pend = tratamento.pendencias_leituras(leituras)
    bloco("Leituras para a GEVACZ conferir (pendencias_leituras.csv)",
          pend.groupby("motivo").size().rename("leituras").reset_index())
    aud = qualidade.auditoria(leituras, geo, edl)
    bloco("Auditoria: valores alterados pelo tratamento", pd.DataFrame(dict(
        tabela=list(aud), linhas=[len(t) for t in aud.values()])))

    csv = {"leituras_tidy": tidy, "cobertura_armadilhas": cobertura, "pontos_edl": edl,
           "indices_ciclo_ds": ind_ciclo, "indices_bairro": ind_bairro, "indices_mes": ind_mes,
           "confiabilidade_ds": confianca, "pendencias_edl": tratamento.pendencias_edl(edl),
           "pendencias_leituras": pend, "persistencia_pontos_quentes": persist,
           "eficacia_grupos": ef["grupos"], "eficacia_coortes": ef["coortes"], "eficacia_resumo": ef["resumo"],
           "eficacia_sensibilidade": ef["sensibilidade"], "eficacia_placebo": ef["placebo"],
           "pontos_mapa": pontos, "grade_calor": calor, **ctx}

    tabelas = dict(leituras=tidy, armadilhas=geo.drop(columns=["lat_texto", "lon_texto"]), pontos_edl=edl,
                   cobertura=cobertura, indices_ciclo_ds=ind_ciclo, indices_bairro=ind_bairro, indices_mes=ind_mes,
                   prioridade_bairros=m["ranking"], pontos_mapa=pontos, grade_calor=calor,
                   eficacia_coortes=ef["coortes"], eficacia_sensibilidade=ef["sensibilidade"],
                   eficacia_resumo=ef["resumo"], eficacia_placebo=ef["placebo"],
                   persistencia_pontos_quentes=persist, verificacoes=diag["verificacoes"],
                   pendencias_leituras=pend, **ctx, **{f"auditoria_{k}": v for k, v in aud.items()})
    if ext and len(ext.get("fontes", [])):
        tabelas["fontes_externas"] = ext["fontes"]
    tabelas["catalogo"] = catalogo(tabelas)
    # Write-Audit-Publish: só grava as saídas, o banco e o manifesto se todas as verificações passarem
    tudo_passou = bool((diag["verificacoes"].resultado == "passou").all())
    if tudo_passou:
        mapa.gravar_arquivos_mapa(m)
        for nome, t in aud.items():
            gravar_csv(t, DIR_AUDITORIA / f"{nome}.csv")
        for nome, t in csv.items():
            gravar_csv(t, DIR_SAIDA / f"{nome}.csv")
        gravar_csv(tabelas["catalogo"], DIR_SAIDA / "catalogo.csv")
        pagina = saidas.gerar_pagina(tidy, edl, m, ef, diag)
        log("página web: ", pagina.relative_to(DIR_SAIDA.parents[1]))
        banco = gravar_banco(tabelas, digital, inicio, fonte)
        bloco(f"Banco: {ARQ_BANCO.relative_to(DIR_SAIDA.parents[1])}", banco)
        gravar_csv(digital, ARQ_MANIFESTO)
        print("\n" + "=" * 62 + f"\nconcluído em {(pd.Timestamp.now() - inicio).total_seconds():.1f} s\n" + "=" * 62)
        print(f"log desta execução: {arq_log.relative_to(DIR_SAIDA.parents[1])}")
        return 0
    falhas = diag["verificacoes"].loc[diag["verificacoes"].resultado != "passou", "verificacao"].tolist()
    print("\n" + "=" * 62 + "\nPUBLICAÇÃO BLOQUEADA (Write-Audit-Publish)\n"
          f"Verificações que falharam: {'; '.join(falhas)}\n"
          f"{ARQ_BANCO.relative_to(DIR_SAIDA.parents[1])}, CSVs, mapa, página web e manifesto anteriores preservados.\n"
          + "=" * 62)
    print(f"log desta execução: {arq_log.relative_to(DIR_SAIDA.parents[1])}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
