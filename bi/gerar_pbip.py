"""gerar_pbip.py -- escreve o projeto do Power BI (formato PBIP) do MIRAVEC.

    python bi/gerar_pbip.py

Gera, a partir das tabelas de data/processed/bi/ e das medidas de bi/medidas.dax:

    bi/MIRAVEC.pbip                      abre no Power BI Desktop
    bi/MIRAVEC.SemanticModel/            modelo estrela em TMDL (tabelas, relacoes, medidas)
    bi/MIRAVEC.Report/                   relatorio em PBIR (paginas e visuais em JSON)

O PBIP e o formato de projeto em texto do Power BI (Microsoft, "Power BI Desktop
projects"). Tudo aqui e texto versionavel: o arquivo .pbix nao e. Rode de novo sempre
que medidas.dax ou as paginas mudarem; os identificadores sao fixos (derivados do nome),
entao o git mostra so o que mudou.

Requisito no Power BI Desktop: Arquivo > Opcoes > Recursos de visualizacao previa >
"Formato de relatorio aprimorado do Power BI (PBIR)" e "Salvar como projeto" ligados.
"""

import csv
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BI = RAIZ / "bi"
DADOS = RAIZ / "data" / "processed" / "bi"
NOME = "MIRAVEC"
MODELO = BI / f"{NOME}.SemanticModel"
RELATORIO = BI / f"{NOME}.Report"

# Caminho padrao da pasta de dados; cada um troca em Transformar dados > Gerenciar
# parametros > PastaDados (o Power Query nao aceita caminho relativo).
PASTA_PADRAO = r"C:\miravec-main\data\processed\bi"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
MED = "_Medidas"

# Paleta do projeto (docs/acessibilidade.md): azul so para EDL/queda, laranja para IDO/alta
OKABE = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000"]
AZUL, LARANJA, LARANJA_ESC, CINZA, CINZA_ESC, TINTA = (
    "#2A78D6", "#C04C1B", "#8A3510", "#B9BDB5", "#8D968F", "#1B2420")


def ident(*partes):
    """Nome de 20 caracteres hexadecimais, fixo para o mesmo texto."""
    return hashlib.sha1("|".join(partes).encode()).hexdigest()[:20]


def tag(*partes):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "miravec/" + "/".join(partes)))


def escrever(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(conteudo, str):
        conteudo = json.dumps(conteudo, ensure_ascii=False, indent=2)
    caminho.write_text(conteudo + ("" if conteudo.endswith("\n") else "\n"), encoding="utf-8")


# ======================================================================
# 1. Modelo semantico (TMDL)
# ======================================================================

# tipo de cada coluna: s texto, i inteiro, d decimal, t data. Opcoes: h oculta,
# lat/lon categoria geografica, ordem=coluna de classificacao, fmt=formato.
TABELAS = {
    "fato_leituras": {
        "id_ovt": "s h", "data_coleta": "t h", "ano": "i", "ciclo": "i", "ds": "s h",
        "n_ovos": "d h", "examinada": "i h", "positiva": "i h", "ovos_positiva": "d h",
        "dias_ate_digitacao": "d h", "faixa_ovos_ordem": "i h", "faixa_ovos": "s ordem=faixa_ovos_ordem",
    },
    "dim_calendario": {
        "data": "t", "ano": "i", "mes": "i h", "nome_mes": "s ordem=mes", "mes_abrev": "s ordem=mes",
        "ano_mes": "s", "trimestre": "s", "semestre": "s", "dia_do_ano": "i h",
        "ciclo_aprox": "i", "janela_mapa": "s",
    },
    "dim_armadilha": {
        "id_ovt": "s", "ds": "s h", "bairro": "s", "lat": "d lat h", "lon": "d lon h",
        "dist_edl_m": "d", "cobertura": "s", "edls_no_raio": "i", "no_recife": "s",
        "faixa_distancia_ordem": "i h", "faixa_distancia": "s ordem=faixa_distancia_ordem",
    },
    "dim_distrito": {"ds": "s h", "distrito": "s ordem=ordem", "ordem": "i h"},
    "dim_edl": {
        "id_edl": "s", "ds": "s h", "bairro": "s", "nome": "s", "categoria": "s",
        "tipo": "s", "logradouro": "s", "qt_edl": "i h",
        "lat": "d lat h", "lon": "d lon h", "data_instalacao": "t", "precisao_data": "s",
        "status": "s", "coordenada": "s",
    },
    "pontos_mapa": {
        "id": "s", "tipo": "s", "ds": "s h", "bairro": "s", "lat": "d lat h", "lon": "d lon h",
        "ido": "d h", "classe_ordem": "i h", "prioridade": "s", "classe": "s ordem=classe_ordem",
    },
    "eficacia_coortes": {
        "coorte": "t", "armadilhas_tratadas": "i", "variacao_tratadas": "d h",
        "variacao_controle": "d h", "efeito_ido": "d h", "efeito_ipo_pp": "d h",
    },
    "eficacia_sensibilidade": {
        "raio_m": "i h", "raio": "s ordem=raio_m", "armadilhas_tratadas": "i",
        "armadilhas_controle": "i", "efeito_ido": "d h", "ic95_inf": "d h", "ic95_sup": "d h",
    },
    # Qualidade: numeros da propria execucao. Soltas, sem relacao -- cada linha
    # fala da base inteira e nao responde a filtro de distrito ou de periodo.
    "diag_itens": {"secao": "s", "item": "s", "valor": "d h", "ordem": "i"},
    "diag_verificacoes": {"verificacao": "s", "resultado": "s", "passou": "i h", "ordem": "i"},
}

DESCRICAO = {
    "fato_leituras": "Uma linha por armadilha e ciclo com data de coleta (grão da base tidy).",
    "dim_calendario": "Um dia por linha; marcada como tabela de datas.",
    "dim_armadilha": "Uma linha por ovitrampa: bairro, distrito, coordenada, cobertura e faixa de distância à EDL.",
    "dim_distrito": "Os oito distritos sanitários do Recife.",
    "dim_edl": "Uma linha por local de EDL: quantidade, data de instalação e status.",
    "pontos_mapa": "Pontos do mapa do app: ovitrampas dos últimos 90 dias com a faixa do IDO e EDLs ativas.",
    "eficacia_coortes": "Resultado do DiD por data de instalação (sem relação; já agregado).",
    "eficacia_sensibilidade": "Resultado do DiD por raio testado (sem relação; já agregado).",
    "diag_itens": "Números do diagnóstico desta execução do pipeline (sem relação).",
    "diag_verificacoes": "Verificações automáticas desta execução e o resultado (sem relação).",
}

# (lado muitos, lado um, ativa)
RELACOES = [
    ("fato_leituras.data_coleta", "dim_calendario.data", True),
    ("fato_leituras.id_ovt", "dim_armadilha.id_ovt", True),
    ("dim_armadilha.ds", "dim_distrito.ds", True),
    ("dim_edl.ds", "dim_distrito.ds", True),
    ("pontos_mapa.ds", "dim_distrito.ds", True),
    ("dim_edl.data_instalacao", "dim_calendario.data", False),
]

TIPO_TMDL = {"s": "string", "i": "int64", "d": "double", "t": "dateTime"}
TIPO_M = {"s": "type text", "i": "Int64.Type", "d": "type number", "t": "type date"}


def tmdl_tabela(nome, colunas):
    cab = next(csv.reader(open(DADOS / f"{nome}.csv", encoding="utf-8")))
    falta = set(colunas) - set(cab)
    if falta:
        raise SystemExit(f"{nome}.csv sem as colunas {sorted(falta)}: rode o pipeline em R antes")
    L = [f"/// {DESCRICAO[nome]}", f"table {nome}", f"\tlineageTag: {tag(nome)}", ""]
    if nome == "dim_calendario":
        L.insert(2, "\tdataCategory: Time")
    for col, spec in colunas.items():
        partes = spec.split()
        t = partes[0]
        L.append(f"\tcolumn {col}")
        L.append(f"\t\tdataType: {TIPO_TMDL[t]}")
        if nome == "dim_calendario" and col == "data":
            L.append("\t\tisKey")
        if t == "t":
            L.append("\t\tformatString: dd/mm/yyyy")
        elif t == "i":
            L.append("\t\tformatString: 0")
        if "h" in partes:
            L.append("\t\tisHidden")
        if "lat" in partes:
            L.append("\t\tdataCategory: Latitude")
        if "lon" in partes:
            L.append("\t\tdataCategory: Longitude")
        L.append(f"\t\tlineageTag: {tag(nome, col)}")
        L.append("\t\tsummarizeBy: none")
        L.append(f"\t\tsourceColumn: {col}")
        for p in partes:
            if p.startswith("ordem="):
                L.append(f"\t\tsortByColumn: {p[6:]}")
        L += ["", "\t\tannotation SummarizationSetBy = User", ""]
        if t == "t":
            L += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    tipos = ", ".join(f'{{"{c}", {TIPO_M[s.split()[0]]}}}' for c, s in colunas.items())
    L += [
        f"\tpartition {nome} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Fonte = Csv.Document(File.Contents(PastaDados & "\\{nome}.csv"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "\t\t\t\t    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),",
        f"\t\t\t\t    Colunas = Table.SelectColumns(Cabecalho, {{{', '.join(chr(34) + c + chr(34) for c in colunas)}}}),",
        "\t\t\t\t    // celula vazia do CSV vira nulo antes da troca de tipo",
        "\t\t\t\t    Vazios = Table.TransformColumns(Colunas, {}, each if _ = \"\" then null else _),",
        "\t\t\t\t    // en-US: o CSV usa ponto decimal e datas ISO, qualquer que seja o idioma do Windows",
        f'\t\t\t\t    Tipos = Table.TransformColumnTypes(Vazios, {{{tipos}}}, "en-US")',
        "\t\t\t\tin",
        "\t\t\t\t    Tipos",
        "",
        "\tannotation PBI_ResultType = Table",
    ]
    return "\n".join(L)


# ---------- medidas: bi/medidas.dax + as das paginas novas --------------------

MEDIDAS_EXTRAS = r"""
// ===== Comparação com o ano anterior, sem os meses que ainda não chegaram ====

// Última data de coleta da base, ignorando qualquer filtro.
Última coleta =
CALCULATE ( MAX ( fato_leituras[data_coleta] ), REMOVEFILTERS () )

// IDO só dos meses já fechados: o mês da última coleta (julho de 2026, até 15/07)
// fica em branco, como no relatório Quarto. Em relação a: positivas do mês.
IDO mês completo =
VAR ult = [Última coleta]
RETURN IF ( MAX ( dim_calendario[data] ) <= EOMONTH ( ult, -1 ), [IDO] )

// Queda e alta separadas, para pintar a variação em azul (queda, bom) e laranja
// (alta, ruim) no lugar do verde e vermelho do IBCS.
Queda do IDO =
VAR v = [Variação IDO vs ano anterior]
RETURN IF ( v < 0, v )

Alta do IDO =
VAR v = [Variação IDO vs ano anterior]
RETURN IF ( v >= 0, v )


// ===== IPO (gráfico 1 do relatório) ======================================

// Meses com leitura examinada no filtro ativo.
Meses com leitura =
COUNTROWS ( FILTER ( VALUES ( dim_calendario[ano_mes] ), [Examinadas] > 0 ) )

// Menor e maior IPO mensal do recorte. Em relação a: examinadas de cada mês.
IPO mínimo mensal =
MINX ( FILTER ( VALUES ( dim_calendario[ano_mes] ), [Examinadas] > 0 ), [IPO] )

IPO máximo mensal =
MAXX ( FILTER ( VALUES ( dim_calendario[ano_mes] ), [Examinadas] > 0 ), [IPO] )

Título página IPO =
"Em " & [Meses com leitura] & " meses, o IPO da cidade ficou sempre entre "
    & FORMAT ( [IPO mínimo mensal], "0.0" ) & "% e " & FORMAT ( [IPO máximo mensal], "0.0" )
    & "%: perto do teto, ele não tem para onde cair"


// ===== Sazonalidade (gráfico 2 do relatório e série do notebook) =========

IDO 1º semestre =
CALCULATE ( [IDO], dim_calendario[semestre] = "1º semestre" )

IDO 2º semestre =
CALCULATE ( [IDO], dim_calendario[semestre] = "2º semestre" )

// Compara os semestres só nos anos que já têm dezembro (ano fechado).
Título página sazonalidade =
VAR fechados =
    FILTER ( VALUES ( dim_calendario[ano] ), CALCULATE ( [Leituras], dim_calendario[mes] = 12 ) > 0 )
VAR n = COUNTROWS ( fechados )
VAR acima = COUNTROWS ( FILTER ( fechados, [IDO 1º semestre] > [IDO 2º semestre] ) )
RETURN
    IF (
        n > 0 && acima = n,
        "Em " & CONCATENATEX ( fechados, dim_calendario[ano], " e ", dim_calendario[ano] )
            & ", o IDO do primeiro semestre ficou acima do segundo",
        "O IDO muda ao longo do ano, mas o semestre mais alto não é o mesmo em todo ano"
    )


// ===== Distritos e meses (mapa de calor do notebook) =====================

Título página distritos =
VAR t =
    ADDCOLUMNS (
        CROSSJOIN ( VALUES ( dim_distrito[distrito] ), VALUES ( dim_calendario[mes_abrev] ) ),
        "@ido", [IDO]
    )
VAR topo = TOPN ( 1, FILTER ( t, NOT ISBLANK ( [@ido] ) ), [@ido], DESC )
RETURN
    MAXX ( topo, dim_distrito[distrito] ) & " teve o IDO mais alto de " & MAX ( dim_calendario[ano] )
        & ": " & FORMAT ( MAXX ( topo, [@ido] ), "#,0" ) & " em " & MAXX ( topo, dim_calendario[mes_abrev] )


// ===== Ovos por palheta (distribuição do notebook) =======================

// Em relação a: total de palhetas positivas do recorte, somadas todas as faixas.
% das palhetas positivas =
DIVIDE (
    [Positivas],
    CALCULATE ( [Positivas], REMOVEFILTERS ( fato_leituras[faixa_ovos], fato_leituras[faixa_ovos_ordem] ) )
)

Ovos na palheta positiva (mediana) =
MEDIANX ( FILTER ( fato_leituras, fato_leituras[positiva] = 1 ), fato_leituras[n_ovos] )

// Em relação a: total de palhetas positivas do recorte.
% palhetas com mais de 1.000 ovos =
DIVIDE ( CALCULATE ( [Positivas], fato_leituras[n_ovos] > 1000 ), [Positivas] )

Título página ovos =
"Metade das palhetas positivas tem até " & FORMAT ( [Ovos na palheta positiva (mediana)], "#,0" )
    & " ovos; só " & FORMAT ( [% palhetas com mais de 1.000 ovos], "0.0%" ) & " passam de 1.000"


// ===== Mapa (gráfico 4 do relatório e mapa do app) =======================

// Posição de cada ponto no gráfico de dispersão que faz as vezes de mapa (não
// depende do Bing nem do Azure Maps).
Longitude =
AVERAGE ( pontos_mapa[lon] )

Latitude =
AVERAGE ( pontos_mapa[lat] )

// Mesmo critério do app (R/05_mapa.R): ponto quente (quartil mais alto do IDO nos
// últimos 90 dias) fora do alcance de toda EDL. Já calculado pelo pipeline.
Pontos quentes sem EDL =
CALCULATE ( COUNTROWS ( pontos_mapa ), pontos_mapa[prioridade] = "sim" ) + 0

IDO do ponto =
AVERAGE ( pontos_mapa[ido] )

// Bairros com pelo menos 10 armadilhas no recorte; o quintil mais alto do IDO.
Título página mapa =
VAR b =
    FILTER (
        ADDCOLUMNS ( VALUES ( dim_armadilha[bairro] ), "@ido", [IDO], "@n", [Armadilhas] ),
        [@n] >= 10 && NOT ISBLANK ( [@ido] )
    )
VAR corte = PERCENTILEX.INC ( b, [@ido], 0.8 )
VAR topo = FILTER ( b, [@ido] >= corte )
VAR distritos =
    CALCULATE ( DISTINCTCOUNT ( dim_armadilha[ds] ), TREATAS ( SELECTCOLUMNS ( topo, "b", dim_armadilha[bairro] ), dim_armadilha[bairro] ) )
RETURN
    "Os " & COUNTROWS ( topo ) & " bairros de IDO mais alto estão em " & distritos
        & " dos 8 distritos: não há uma região que concentre a infestação"

Título página prioridade =
FORMAT ( [Pontos quentes sem EDL], "#,0" )
    & " pontos quentes sem EDL por perto nos últimos 90 dias: é onde instalar primeiro"


// ===== Bairros (gráfico 5 do relatório, multivariado) ====================

// IDO só dos bairros com pelo menos 10 armadilhas no recorte, como no relatório.
IDO do bairro (10+ armadilhas) =
IF ( [Armadilhas] >= 10, [IDO] )

Título página bairros =
VAR b =
    FILTER (
        ADDCOLUMNS ( VALUES ( dim_armadilha[bairro] ),
            "@ido", [IDO], "@n", [Armadilhas], "@c", [% Armadilhas cobertas] ),
        [@n] >= 10 && NOT ISBLANK ( [@ido] )
    )
VAR med = MEDIANX ( b, [@ido] )
VAR excecao = COUNTROWS ( FILTER ( b, [@ido] > med && [@c] < 0.5 ) )
VAR n = COUNTROWS ( b )
RETURN
    IF (
        excecao * 4 < n,
        "Infestação e cobertura por EDL não andam juntas: só " & excecao & " dos " & n
            & " bairros têm IDO acima da mediana e menos da metade das armadilhas cobertas",
        excecao & " dos " & n & " bairros têm IDO acima da mediana e menos da metade das armadilhas cobertas"
    )


// ===== Distância à EDL (gráfico 3 do relatório) ==========================

IDO até 250 m =
CALCULATE ( [IDO], dim_armadilha[faixa_distancia_ordem] = 1 )

IDO a mais de 1 km =
CALCULATE ( [IDO], dim_armadilha[faixa_distancia_ordem] = 4 )

Título página distância =
VAR perto = [IDO até 250 m]
VAR longe = [IDO a mais de 1 km]
RETURN
    IF (
        perto >= longe,
        "Perto da EDL o IDO não é menor: " & FORMAT ( perto, "#,0" ) & " até 250 m contra "
            & FORMAT ( longe, "#,0" ) & " a mais de 1 km",
        "Perto da EDL o IDO é menor: " & FORMAT ( perto, "#,0" ) & " até 250 m contra "
            & FORMAT ( longe, "#,0" ) & " a mais de 1 km"
    )


// ===== Eficácia (tabelas já agregadas pelo DiD em R/06_eficacia.R) ======

Coortes =
COUNTROWS ( eficacia_coortes )

// Efeito de uma coorte. A guarda HASONEVALUE devolve vazio na linha de total:
// somar o efeito de 18 coortes nao significa nada.
Efeito na coorte =
IF ( HASONEVALUE ( eficacia_coortes[coorte] ), SUM ( eficacia_coortes[efeito_ido] ) )

Efeito na coorte (queda) =
VAR e = [Efeito na coorte]
RETURN IF ( e < 0, e )

Efeito na coorte (alta) =
VAR e = [Efeito na coorte]
RETURN IF ( e >= 0, e )

// Tabela ja agregada em R: a medida so repassa a linha do raio filtrado. Sem a
// guarda, a linha de total somaria os tres raios e daria um numero sem sentido.
Efeito no raio =
IF ( HASONEVALUE ( eficacia_sensibilidade[raio_m] ), SUM ( eficacia_sensibilidade[efeito_ido] ) )

IC 95% inferior =
IF ( HASONEVALUE ( eficacia_sensibilidade[raio_m] ), SUM ( eficacia_sensibilidade[ic95_inf] ) )

IC 95% superior =
IF ( HASONEVALUE ( eficacia_sensibilidade[raio_m] ), SUM ( eficacia_sensibilidade[ic95_sup] ) )

Título página eficácia =
VAR caiu = COUNTROWS ( FILTER ( eficacia_coortes, eficacia_coortes[efeito_ido] < 0 ) )
VAR e500 = CALCULATE ( [Efeito no raio], eficacia_sensibilidade[raio_m] = 500 )
VAR inf = CALCULATE ( [IC 95% inferior], eficacia_sensibilidade[raio_m] = 500 )
VAR sup = CALCULATE ( [IC 95% superior], eficacia_sensibilidade[raio_m] = 500 )
RETURN
    "O IDO caiu mais perto da EDL em " & caiu & " das " & [Coortes]
        & " datas de instalação, mas o efeito a 500 m ("
        & FORMAT ( e500, "+0.0%;-0.0%" ) & ") "
        & IF ( inf < 0 && sup > 0, "ainda inclui o zero", "não inclui o zero" )


// ===== Atraso (gráfico 7 do relatório) ===================================

// Quartis de dias entre coleta e digitação. Em relação a: leituras COM data de
// digitação do recorte (só 2026 tem).
Atraso P25 (dias) =
PERCENTILEX.INC (
    FILTER ( fato_leituras, NOT ISBLANK ( fato_leituras[dias_ate_digitacao] )
        && fato_leituras[dias_ate_digitacao] >= 0 ),
    fato_leituras[dias_ate_digitacao], 0.25
)

Atraso P75 (dias) =
PERCENTILEX.INC (
    FILTER ( fato_leituras, NOT ISBLANK ( fato_leituras[dias_ate_digitacao] )
        && fato_leituras[dias_ate_digitacao] >= 0 ),
    fato_leituras[dias_ate_digitacao], 0.75
)

// Os três segmentos empilhados desenham a caixa do boxplot (o Power BI não tem
// boxplot nativo): base invisível até o P25, depois P25 a mediana e mediana a P75.
Caixa: até o P25 =
[Atraso P25 (dias)]

Caixa: P25 à mediana =
[Atraso mediano (dias)] - [Atraso P25 (dias)]

Caixa: mediana ao P75 =
[Atraso P75 (dias)] - [Atraso mediano (dias)]

Título página atraso por distrito =
VAR com_dado = FILTER ( VALUES ( dim_distrito[distrito] ), NOT ISBLANK ( [Atraso mediano (dias)] ) )
VAR acima = COUNTROWS ( FILTER ( com_dado, [Atraso mediano (dias)] > 15 ) )
RETURN
    "Em " & acima & " dos " & COUNTROWS ( com_dado )
        & " distritos, a digitação leva mais de um ciclo (mediana acima de 15 dias)"

// ===== O efeito no IPO: a pergunta da disciplina na forma literal ==========
// A AVD declarou a pergunta como "a positividade das ovitrampas cai no entorno
// das EDLs?". Positividade e IPO. O projeto adotou o IDO porque o IPO satura
// entre 97% e 99,5%, mas as duas ficam lado a lado de proposito: o IPO nao se
// mover enquanto o IDO se move E o argumento de por que o indicador foi
// trocado. Em pontos percentuais, nao em razao.
Efeito na coorte (IPO, p.p.) =
IF ( HASONEVALUE ( eficacia_coortes[coorte] ), SUM ( eficacia_coortes[efeito_ipo_pp] ) )

// Em relacao a: as coortes do recorte. Mede o teto do IPO, nao o efeito da EDL.
Título página IPO perto da EDL =
VAR quietas = COUNTROWS ( FILTER ( eficacia_coortes, ABS ( eficacia_coortes[efeito_ipo_pp] ) < 1 ) )
VAR mediana = MEDIANX ( eficacia_coortes, eficacia_coortes[efeito_ipo_pp] )
RETURN
    "Em " & quietas & " das " & [Coortes] & " coortes a positividade se move menos de 1 ponto "
        & "percentual (mediana " & FORMAT ( mediana, "+0.0;-0.0" ) & " p.p.)"


// ===== Cadastro de EDL (tela Cadastro do app) ==============================

// Locais de EDL ativos no filtro. Em relacao a: locais do recorte.
Locais de EDL =
CALCULATE ( COUNTROWS ( dim_edl ), dim_edl[status] = "ativa" ) + 0

// Local ativo cuja coordenada nao foi encontrada nem na planilha nem no
// shapefile: existe no territorio, mas nao entra em nenhum cruzamento espacial.
Locais sem coordenada =
CALCULATE ( COUNTROWS ( dim_edl ), dim_edl[status] = "ativa",
    dim_edl[coordenada] = "sem coordenada" ) + 0

// Sem data de instalacao a estacao nao entra na medida de eficacia: nao da para
// saber quando o antes termina e o depois comeca.
Locais sem data de instalação =
CALCULATE ( COUNTROWS ( dim_edl ), dim_edl[status] = "ativa",
    ISBLANK ( dim_edl[data_instalacao] ) ) + 0

// Coordenada recuperada do shapefile, nao lida da planilha (DECISOES item 14).
Locais com coordenada do shapefile =
CALCULATE ( COUNTROWS ( dim_edl ), dim_edl[status] = "ativa",
    dim_edl[coordenada] = "shapefile" ) + 0

Locais com EDL retirada =
CALCULATE ( COUNTROWS ( dim_edl ), dim_edl[status] <> "ativa" ) + 0

// Em relacao a: locais de EDL ativos do recorte.
% Locais com coordenada =
DIVIDE ( [Locais de EDL] - [Locais sem coordenada], [Locais de EDL] )

% Locais com data de instalação =
DIVIDE ( [Locais de EDL] - [Locais sem data de instalação], [Locais de EDL] )

Título página cadastro =
"Dos " & [Locais de EDL] & " locais de EDL ativos, " & [Locais sem data de instalação]
    & " não têm data de instalação e " & [Locais sem coordenada] & " não têm coordenada"


// ===== Qualidade do dado (tela Qualidade do app) ===========================
// As tabelas diag_* nao tem relacao no modelo: cada linha e um numero sobre a
// base inteira. As medidas repassam a linha, com guarda para a de total.

Número do diagnóstico =
IF ( HASONEVALUE ( diag_itens[ordem] ), SUM ( diag_itens[valor] ) )

Verificações =
COUNTROWS ( diag_verificacoes ) + 0

Verificações que passaram =
CALCULATE ( COUNTROWS ( diag_verificacoes ), diag_verificacoes[resultado] = "passou" ) + 0

Título página qualidade =
VAR total = [Verificações]
VAR ok = [Verificações que passaram]
RETURN
    IF ( ok = total,
        "As " & total & " verificações automáticas desta execução passaram",
        total - ok & " de " & total & " verificações falharam: confira a causa antes de "
            & "publicar estes números" )
"""

# a versao em medidas.dax do "IDO ano anterior" compara o ano inteiro de 2025 com o
# 2026 que ainda esta no meio; esta corta as datas depois da ultima coleta
IDO_ANO_ANTERIOR = """VAR ult = [Última coleta]
VAR datas = FILTER ( VALUES ( dim_calendario[data] ), dim_calendario[data] <= ult )
RETURN
    CALCULATE ( [IDO], SAMEPERIODLASTYEAR ( datas ) )"""

FORMATOS = {
    "Locais de EDL": "#,0", "Locais sem coordenada": "#,0",
    "Locais sem data de instalação": "#,0", "Locais com coordenada do shapefile": "#,0",
    "Locais com EDL retirada": "#,0", "% Locais com coordenada": "0%",
    "% Locais com data de instalação": "0%", "Número do diagnóstico": "#,0",
    "Verificações": "#,0", "Verificações que passaram": "#,0",
    "Efeito na coorte (IPO, p.p.)": "+0.0;-0.0;0.0",
    "Efeito na coorte": "+0.0%;-0.0%;0.0%", "Efeito no raio": "+0.0%;-0.0%;0.0%",
    "IPO": "0.0", "IDO": "#,0", "IDO ano anterior": "#,0", "IDO acumulado no ano": "#,0",
    "IDO mês anterior": "#,0", "IDO mês completo": "#,0", "IDO 1º semestre": "#,0",
    "IDO 2º semestre": "#,0", "IDO até 250 m": "#,0", "IDO a mais de 1 km": "#,0",
    "IDO do ponto": "#,0", "IDO do bairro (10+ armadilhas)": "#,0",
    "IPO mínimo mensal": "0.0", "IPO máximo mensal": "0.0",
    "% Leituras com contagem": "0.0%", "% Armadilhas cobertas": "0%",
    "% das palhetas positivas": "0.0%", "% palhetas com mais de 1.000 ovos": "0.0%",
    "Ovos na palheta positiva (mediana)": "#,0",
    "Variação IDO vs ano anterior": "+0%;-0%;0%", "Queda do IDO": "+0%;-0%;0%",
    "Alta do IDO": "+0%;-0%;0%", "Atraso mediano (dias)": "0", "Atraso P25 (dias)": "0",
    "Atraso P75 (dias)": "0", "Caixa: até o P25": "0", "Caixa: P25 à mediana": "0",
    "Caixa: mediana ao P75": "0",
    "% Digitadas depois de um ciclo": "0%", "Longitude": "0.0000", "Latitude": "0.0000",
    "Efeito na coorte": "+0.0%;-0.0%;0%",
    "Efeito na coorte (queda)": "+0.0%;-0.0%;0%", "Efeito na coorte (alta)": "+0.0%;-0.0%;0%",
    "Efeito no raio": "+0.0%;-0.0%;0%", "IC 95% inferior": "+0.0%;-0.0%;0%",
    "IC 95% superior": "+0.0%;-0.0%;0%", "Última coleta": "dd/mm/yyyy",
}


def ler_medidas(texto):
    """[(nome, expressao, comentario)] de um arquivo no formato de medidas.dax."""
    medidas, coment, atual = [], [], None
    for linha in texto.splitlines():
        m = re.match(r"^([^\s/=][^=]*?) =\s*$", linha)
        if m and not linha.startswith((" ", "\t", "VAR ", "RETURN")):
            if atual:
                medidas.append(atual)
            atual = [m.group(1).strip(), [], [c for c in coment if not c.startswith("=")]]
            coment = []
        elif linha.startswith("//"):
            if atual:
                medidas.append(atual)
                atual = None
            coment.append(linha[2:].strip())
        elif atual is not None and (linha.strip() or atual[1]):
            atual[1].append(linha)
        elif not linha.strip():
            coment = [] if atual is None else coment
    if atual:
        medidas.append(atual)
    return [(n, "\n".join(e).strip(), " ".join(c).strip()) for n, e, c in medidas]


def nome_tmdl(n):
    return n if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n) else "'" + n.replace("'", "''") + "'"


def medidas_do_modelo():
    """Medidas na ordem em que entram no modelo: bi/medidas.dax + MEDIDAS_EXTRAS."""
    medidas = ler_medidas((BI / "medidas.dax").read_text(encoding="utf-8"))
    medidas = [(n, IDO_ANO_ANTERIOR if n == "IDO ano anterior" else e, c) for n, e, c in medidas]
    medidas += ler_medidas(MEDIDAS_EXTRAS)
    nomes = [n for n, _, _ in medidas]
    if len(nomes) != len(set(nomes)):
        raise SystemExit(f"medida repetida: {sorted({n for n in nomes if nomes.count(n) > 1})}")
    return medidas


def escrever_listagem_medidas(medidas):
    """bi/medidas-no-modelo.dax: todas as medidas como ficam no modelo.

    bi/medidas.dax tem so as medidas base e e ENTRADA deste gerador; as das
    paginas estao em MEDIDAS_EXTRAS, aqui. Quem quiser ler o conjunto completo
    le esta listagem, que e reescrita a cada geracao e por isso nunca sai de
    sincronia com o modelo.
    """
    L = ["// medidas-no-modelo.dax --------------------------------------------------",
         "// GERADO por bi/gerar_pbip.py -- nao edite a mao.",
         "// Medidas base: bi/medidas.dax. Medidas das paginas: MEDIDAS_EXTRAS, no",
         f"// gerador. Esta e a uniao das duas, na ordem do modelo: {len(medidas)} medidas.", ""]
    for n, e, c in medidas:
        if c:
            L.append(f"// {c}")
        L += [f"{n} =", e, ""]
    escrever(BI / "medidas-no-modelo.dax", "\n".join(L))


def tmdl_medidas():
    medidas = medidas_do_modelo()
    escrever_listagem_medidas(medidas)
    nomes = [n for n, _, _ in medidas]
    L = [f"/// Todas as medidas do relatório (épico Dashboard de BI: medidas explícitas).",
         f"table {MED}", f"\tlineageTag: {tag(MED)}", ""]
    for n, e, c in medidas:
        if c:
            L.append(f"\t/// {c}")
        corpo = "\n".join("\t\t\t" + x if x.strip() else "" for x in e.splitlines())
        L.append(f"\tmeasure {nome_tmdl(n)} = ```\n{corpo}\n\t\t\t```")
        if n in FORMATOS:
            L.append(f"\t\tformatString: {FORMATOS[n]}")
        elif n.startswith(("Leituras", "Examinadas", "Positivas", "Ovos", "Armadilhas", "EDLs",
                           "Coortes", "Pontos")):
            L.append("\t\tformatString: #,0")
        L.append(f"\t\tlineageTag: {tag(MED, n)}")
        L.append("")
    L += [
        "\tcolumn Value",
        "\t\tisHidden",
        "\t\tformatString: 0",
        f"\t\tlineageTag: {tag(MED, 'Value')}",
        "\t\tsummarizeBy: none",
        "\t\tisNameInferred",
        "\t\tsourceColumn: [Value]",
        "",
        "\t\tannotation SummarizationSetBy = User",
        "",
        f"\tpartition {MED} = calculated",
        "\t\tmode: import",
        "\t\tsource = {0}",
        "",
    ]
    return "\n".join(L), nomes


def pasta_dados_atual():
    """O caminho que ja esta no modelo.

    Regenerar apaga o SemanticModel inteiro. Sem isto, cada geracao desfaria o
    bi/apontar_pasta_dados.ps1 de quem clonou o repositorio, e a atualizacao no
    Power BI falharia com um erro de arquivo nao encontrado que nao diz o porque.
    """
    arq = MODELO / "definition" / "expressions.tmdl"
    if arq.exists():
        m = re.search(r'expression PastaDados = "([^"]*)"', arq.read_text(encoding="utf-8"))
        if m and m.group(1):
            return m.group(1)
    return PASTA_PADRAO


def gerar_modelo():
    pasta = pasta_dados_atual()
    if pasta != PASTA_PADRAO:
        print(f"pasta de dados preservada: {pasta}")
    if MODELO.exists():
        shutil.rmtree(MODELO)
    d = MODELO / "definition"
    escrever(MODELO / "definition.pbism", {"version": "4.1", "settings": {}})
    escrever(MODELO / ".platform", {
        "$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NOME},
        "config": {"version": "2.0", "logicalId": tag("modelo")}})
    escrever(d / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    ordem = ["PastaDados"] + list(TABELAS)
    escrever(d / "model.tmdl", "\n".join([
        "model Model",
        "\tculture: pt-BR",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: pt-BR",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
        "",
        f"annotation PBI_QueryOrder = {json.dumps(ordem)}",
        "",
        *[f"ref table {t}" for t in list(TABELAS) + [MED]],
        ""]))
    escrever(d / "expressions.tmdl", "\n".join([
        "/// Pasta com os CSV do modelo estrela (saída de Rscript executar_pipeline.R).",
        f'expression PastaDados = "{pasta}" meta [IsParameterQuery=true, Type="Text", '
        "IsParameterQueryRequired=true]",
        f"\tlineageTag: {tag('PastaDados')}",
        "",
        "\tannotation PBI_ResultType = Text",
        ""]))
    rel = []
    for muitos, um, ativa in RELACOES:
        rel.append(f"relationship {tag('rel', muitos, um)}")
        if not ativa:
            rel.append("\tisActive: false")
        rel += [f"\tfromColumn: {muitos}", f"\ttoColumn: {um}", ""]
    escrever(d / "relationships.tmdl", "\n".join(rel))
    for nome, cols in TABELAS.items():
        escrever(d / "tables" / f"{nome}.tmdl", tmdl_tabela(nome, cols))
    texto, nomes = tmdl_medidas()
    escrever(d / "tables" / f"{MED}.tmdl", texto)
    return nomes


# ======================================================================
# 2. Relatorio (PBIR)
# ======================================================================

def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def txt(s):
    return lit("'" + s.replace("'", "''") + "'")


def cor(h):
    return {"solid": {"color": lit(f"'{h}'")}}


def campo(ref):
    """'tabela.coluna' ou '[medida]' -> expressao de campo da consulta."""
    if ref.startswith("["):
        return {"Measure": {"Expression": {"SourceRef": {"Entity": MED}}, "Property": ref[1:-1]}}
    t, c = ref.split(".", 1)
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def nome_ref(ref):
    return f"{MED}.{ref[1:-1]}" if ref.startswith("[") else ref


def projecao(ref, rotulo=None):
    p = {"field": campo(ref), "queryRef": nome_ref(ref), "nativeQueryRef": nome_ref(ref).split(".", 1)[1]}
    if rotulo:
        p["displayName"] = rotulo
    return p


def comparacao(ref, valor):
    return {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": campo(ref),
                                                  "Right": {"Literal": {"Value": valor}}}}}]}


class Pagina:
    def __init__(self, chave, titulo, pergunta):
        self.nome = ident("pagina", chave)
        self.titulo, self.pergunta = titulo, pergunta
        self.visuais, self.interacoes, self.filtros = [], [], []
        self.z = 0
        self.texto(f"{titulo}", pergunta, 24, 8, 590, 80, chave="cabecalho")

    def _id(self, chave):
        return ident(self.nome, chave)

    def visual(self, chave, tipo, x, y, w, h, papeis=None, ordem=None, objetos=None,
               titulo=None, titulo_medida=None, subtitulo=None, extra=None):
        self.z += 1000
        v = {"visualType": tipo}
        if papeis:
            v["query"] = {"queryState": {
                papel: {"projections": [projecao(*r) if isinstance(r, tuple) else projecao(r)
                                        for r in refs]}
                for papel, refs in papeis.items()}}
            if ordem:
                v["query"]["sortDefinition"] = {"sort": [
                    {"field": campo(r), "direction": d} for r, d in ordem]}
        if objetos:
            v["objects"] = objetos
        cont = {"background": [{"properties": {"show": lit("false")}}],
                "border": [{"properties": {"show": lit("false")}}],
                "dropShadow": [{"properties": {"show": lit("false")}}]}
        if titulo or titulo_medida:
            props = {"show": lit("true"), "fontSize": lit("12D"), "fontColor": cor(TINTA),
                     "bold": lit("true")}
            props["text"] = ({"expr": campo(f"[{titulo_medida}]")} if titulo_medida else txt(titulo))
            cont["title"] = [{"properties": props}]
        else:
            cont["title"] = [{"properties": {"show": lit("false")}}]
        if subtitulo:
            cont["subTitle"] = [{"properties": {"show": lit("true"), "text": txt(subtitulo),
                                                "fontColor": cor("#47524C")}}]
        v["visualContainerObjects"] = cont
        if extra:
            v.update(extra)
        nome = self._id(chave)
        self.visuais.append({
            "$schema": f"{SCHEMA}/item/report/definition/visualContainer/1.5.0/schema.json",
            "name": nome,
            "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
            "visual": v})
        return nome

    def texto(self, titulo, linha, x, y, w, h, chave):
        runs = [{"textRuns": [{"value": titulo, "textStyle": {
            "fontWeight": "bold", "fontSize": "18pt", "color": TINTA}}]}]
        if linha:
            runs.append({"textRuns": [{"value": linha, "textStyle": {
                "fontSize": "11pt", "color": "#47524C"}}]})
        return self.visual(chave, "textbox", x, y, w, h,
                           objetos={"general": [{"properties": {"paragraphs": runs}}]})

    def segmentacao(self, chave, ref, x, y, w=200, h=56, rotulo=None, padrao=None):
        obj = {"data": [{"properties": {"mode": txt("Dropdown")}}],
               "header": [{"properties": {"show": lit("true"), "text": txt(rotulo or ref)}}]}
        if padrao:
            t, c = ref.split(".")
            obj["general"] = [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "c", "Entity": t, "Type": 0}],
                "Where": [{"Condition": {"In": {
                    "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}},
                                                "Property": c}}],
                    "Values": [[{"Literal": {"Value": padrao}}]]}}}]}}}}]
            obj["selection"] = [{"properties": {"singleSelect": lit("true")}}]
        return self.visual(chave, "slicer", x, y, w, h, papeis={"Values": [ref]},
                           ordem=[(ref, "Ascending")], objetos=obj)

    def cartao(self, chave, medida, rotulo, x, y, w=200, h=96):
        return self.visual(chave, "card", x, y, w, h, papeis={"Values": [(f"[{medida}]", rotulo)]},
                           objetos={"labels": [{"properties": {"color": cor(TINTA),
                                                               "fontSize": lit("24D")}}],
                                    "categoryLabels": [{"properties": {"show": lit("true")}}]})

    def ficha(self, tarefa, marca, interacao):
        """Rodape com a ficha do grafico principal (tarefa analitica, marca e canal) e a
        justificativa das interacoes da pagina, como pede o backlog."""
        def linha(rotulo, texto):
            return {"textRuns": [
                {"value": rotulo + ": ", "textStyle": {"fontWeight": "bold", "fontSize": "9pt", "color": TINTA}},
                {"value": texto, "textStyle": {"fontSize": "9pt", "color": "#47524C"}}]}
        return self.visual("ficha", "textbox", 24, FICHA_Y, 1232, FICHA_H, objetos={"general": [{
            "properties": {"paragraphs": [linha("Tarefa analítica", tarefa),
                                          linha("Marca e canal", marca),
                                          linha("Interação e o que ela acrescenta", interacao)]}}]})

    def sem_filtro(self, origem, *alvos):
        for a in alvos:
            self.interacoes.append({"source": origem, "target": a, "type": "NoFilter"})

    def filtro_pagina(self, ref, valor):
        t, c = ref.split(".")
        self.filtros.append({
            "name": ident(self.nome, "filtro", ref),
            "field": campo(ref),
            "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "c", "Entity": t, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}},
                                                       "Property": c}}],
                           "Values": [[{"Literal": {"Value": valor}}]]}}}]},
            "howCreated": "User"})

    def json(self):
        p = {"$schema": f"{SCHEMA}/item/report/definition/page/1.3.0/schema.json",
             "name": self.nome, "displayName": self.titulo, "displayOption": "FitToPage",
             "height": 720, "width": 1280}
        if self.filtros:
            p["filterConfig"] = {"filters": self.filtros}
        if self.interacoes:
            p["visualInteractions"] = self.interacoes
        return p


def eixos(y_titulo=None, y_min=None, y_max=None, x_titulo=False):
    v = {"showAxisTitle": lit("true" if y_titulo else "false"), "labelColor": cor("#47524C"),
         "gridlineShow": lit("true"), "gridlineColor": cor("#E3E6E0")}
    if y_titulo:
        v["titleText"] = txt(y_titulo)
    if y_min is not None:
        v["start"] = lit(f"{y_min}D")
    if y_max is not None:
        v["end"] = lit(f"{y_max}D")
    return {"valueAxis": [{"properties": v}],
            "categoryAxis": [{"properties": {"showAxisTitle": lit("true" if x_titulo else "false"),
                                             "labelColor": cor("#47524C")}}]}


def cores_series(pares):
    return [{"properties": {"fill": cor(h)}, "selector": sel} for sel, h in pares]


def cor_medida(medida, h):
    return {"properties": {"fill": cor(h)}, "selector": {"metadata": f"{MED}.{medida}"}}


def mes_padrao():
    """Ultimo mes completo: o penultimo com coleta (o ultimo ainda esta em coleta)."""
    meses = sorted({r["data_coleta"][:7] for r in csv.DictReader(
        open(DADOS / "fato_leituras.csv", encoding="utf-8"))})
    return meses[-2] if len(meses) > 1 else meses[-1]


def valores_csv(tabela, coluna, ordem=None):
    linhas = list(csv.DictReader(open(DADOS / f"{tabela}.csv", encoding="utf-8")))
    vistos = {}
    for r in linhas:
        if r[coluna]:
            vistos.setdefault(r[coluna], int(r[ordem]) if ordem else r[coluna])
    return [v for v, _ in sorted(vistos.items(), key=lambda x: x[1])]


LEG = {"legend": [{"properties": {"show": lit("true"), "position": txt("Top")}}]}
ROTULOS = {"labels": [{"properties": {"show": lit("true"), "color": cor(TINTA)}}]}
FICHA_Y, FICHA_H = 624, 88
CORPO_Y, CORPO_H = 96, 512


def paginas():
    P = []
    ref_mes = mes_padrao()
    anos = sorted({int(a) for a in valores_csv("fato_leituras", "ano")})
    ano_atual = anos[-1]
    cores_ano = [(comparacao("dim_calendario.ano", f"{a}L"), h) for a, h in
                 zip(anos, ([CINZA] * len(anos) + [CINZA_ESC, AZUL])[-len(anos):])]
    cores_ano_fato = [(comparacao("fato_leituras.ano", f"{a}L"), h) for a, h in
                      zip(anos, ([CINZA] * len(anos) + [CINZA_ESC, AZUL])[-len(anos):])]

    # ---- 1. Situação (Painel do app; IBCS: realizado x ano anterior) --------
    p = Pagina("situacao", "Situação",
               "O IDO deste mês está melhor ou pior que no mesmo mês do ano passado?")
    s_ds = p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    s_mes = p.segmentacao("mes", "dim_calendario.ano_mes", 840, 16, rotulo="Mês dos cartões",
                          padrao=f"'{ref_mes}'")
    s_ano = p.segmentacao("ano", "dim_calendario.ano", 624, 16, rotulo="Ano dos gráficos",
                          padrao=f"{ano_atual}L")
    cartoes = [p.cartao("c_ido", "IDO", "IDO do mês (AC)", 24, CORPO_Y, w=228),
               p.cartao("c_py", "IDO ano anterior", "Mesmo mês do ano anterior (PY)", 264, CORPO_Y, w=260),
               p.cartao("c_var", "Variação IDO vs ano anterior", "Variação AC − PY", 536, CORPO_Y, w=228),
               p.cartao("c_ipo", "IPO", "IPO (% positivas)", 776, CORPO_Y, w=228),
               p.cartao("c_n", "Examinadas", "Armadilhas examinadas", 1016, CORPO_Y, w=240)]
    acpy = p.visual(
        "ac_py", "clusteredColumnChart", 24, 208, 760, 400,
        papeis={"Category": ["dim_calendario.mes_abrev"],
                "Y": [("[IDO ano anterior]", "PY (ano anterior)"), ("[IDO]", "AC (realizado)")]},
        ordem=[("dim_calendario.mes_abrev", "Ascending")],
        objetos={**eixos("IDO (ovos por armadilha positiva)", 0, 350),
                 "dataPoint": [cor_medida("IDO ano anterior", CINZA), cor_medida("IDO", "#47524C")],
                 **LEG, **ROTULOS},
        titulo_medida="Título página IDO",
        subtitulo="IBCS: realizado (AC) em cinza-escuro sólido, ano anterior (PY) em cinza claro. "
                  "Escala fixa de 0 a 350 em todas as páginas.")
    var = p.visual(
        "variacao", "columnChart", 800, 208, 456, 400,
        papeis={"Category": ["dim_calendario.mes_abrev"],
                "Y": [("[Queda do IDO]", "Queda"), ("[Alta do IDO]", "Alta")]},
        ordem=[("dim_calendario.mes_abrev", "Ascending")],
        objetos={**eixos(), "dataPoint": [cor_medida("Queda do IDO", AZUL),
                                          cor_medida("Alta do IDO", LARANJA)], **LEG, **ROTULOS},
        titulo="Variação contra o ano anterior, mês a mês",
        subtitulo="Azul = caiu (bom), laranja = subiu. IBCS adaptado: sem verde e vermelho.")
    p.sem_filtro(s_mes, acpy, var)
    p.sem_filtro(s_ano, *cartoes)
    p.ficha("Comparar o mesmo mês entre anos (realizado contra ano anterior)",
            "Coluna; comprimento a partir do zero numa escala comum. Variação como barra separada, "
            "a partir do zero",
            "O mês escolhido muda só os cartões; o ano escolhido muda só os gráficos. O distrito "
            "muda tudo: o gerente do DS vê o seu território sem outro relatório")
    P.append(p)

    # ---- 2. Sazonalidade (gráfico 2 do relatório; série por ciclo do notebook)
    p = Pagina("sazonalidade", "Sazonalidade",
               "O IDO muda com a estação ou com o ano?")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.visual(
        "por_mes", "lineChart", 24, CORPO_Y, 616, CORPO_H,
        papeis={"Category": ["dim_calendario.mes_abrev"], "Series": ["dim_calendario.ano"],
                "Y": [("[IDO mês completo]", "IDO")]},
        ordem=[("dim_calendario.mes_abrev", "Ascending")],
        objetos={**eixos("IDO", 0, 350), "dataPoint": cores_series(cores_ano), **LEG,
                 "lineStyles": [{"properties": {"strokeWidth": lit("3L"), "showMarker": lit("true")}}]},
        titulo_medida="Título página sazonalidade",
        subtitulo="IDO mensal, um traço por ano; o ano atual em azul. Julho de 2026 fora: a base "
                  "termina em 15/07.")
    p.visual(
        "por_ciclo", "lineChart", 656, CORPO_Y, 600, CORPO_H,
        papeis={"Category": ["fato_leituras.ciclo"], "Series": ["fato_leituras.ano"],
                "Y": [("[IDO]", "IDO")]},
        ordem=[("fato_leituras.ciclo", "Ascending")],
        objetos={**eixos("IDO", 0, 350), "dataPoint": cores_series(cores_ano_fato), **LEG,
                 "categoryAxis": [{"properties": {"showAxisTitle": lit("true"),
                                                  "titleText": txt("Ciclo"),
                                                  "axisType": txt("Categorical")}}]},
        titulo="O mesmo desenho aparece ciclo a ciclo",
        subtitulo="IDO por ciclo de coleta (notebook em Python, gráfico 2), um traço por ano.")
    p.ficha("Comparar a mesma época do ano entre anos (sazonalidade)",
            "Linha e ponto; posição vertical numa escala comum. Cor só separa o ano atual (azul) dos "
            "anteriores (cinza); a legenda nomeia cada ano",
            "Distrito: ver se a sazonalidade da cidade se repete no território")
    P.append(p)

    # ---- 3. IPO (gráfico 1 do relatório; IPO por ciclo do notebook) ---------
    p = Pagina("ipo", "IPO",
               "O IPO serve para comparar lugares e períodos?")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.visual(
        "ipo_mes", "lineChart", 24, CORPO_Y, 760, CORPO_H,
        papeis={"Category": ["dim_calendario.ano_mes"], "Y": [("[IPO]", "IPO")]},
        ordem=[("dim_calendario.ano_mes", "Ascending")],
        objetos={**eixos("IPO (%)", 85, 100),
                 "dataPoint": [{"properties": {"fill": cor(LARANJA)}}],
                 "lineStyles": [{"properties": {"strokeWidth": lit("3L"), "showMarker": lit("true")}}]},
        titulo_medida="Título página IPO",
        subtitulo="IPO mensal (% de armadilhas positivas). O eixo começa em 85% de propósito, "
                  "para mostrar quão pouco ele varia.")
    p.visual(
        "ipo_ciclo", "lineChart", 800, CORPO_Y, 456, CORPO_H,
        papeis={"Category": ["fato_leituras.ciclo"], "Series": ["fato_leituras.ano"],
                "Y": [("[IPO]", "IPO")]},
        ordem=[("fato_leituras.ciclo", "Ascending")],
        objetos={**eixos("IPO (%)", 85, 100), "dataPoint": cores_series(cores_ano_fato), **LEG},
        titulo="Por ciclo, a mesma faixa estreita",
        subtitulo="IPO por ciclo e ano (notebook em Python, gráfico 3).")
    p.ficha("Identificar a tendência e o intervalo de valores de uma série",
            "Linha e ponto; posição vertical. Eixo truncado e declarado no subtítulo",
            "Distrito: confirmar que a saturação perto de 100% não é só da média da cidade")
    P.append(p)

    # ---- 4. Distritos e meses (mapa de calor do notebook) ------------------
    p = Pagina("distritos", "Distritos e meses",
               f"Onde e quando a infestação de {ano_atual} foi maior?")
    p.filtro_pagina("dim_calendario.ano", f"{ano_atual}L")
    p.visual(
        "calor", "pivotTable", 24, CORPO_Y, 1232, CORPO_H,
        papeis={"Rows": ["dim_distrito.distrito"], "Columns": ["dim_calendario.mes_abrev"],
                "Values": [("[IDO]", "IDO")]},
        objetos={"values": [{"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                    "Input": campo("[IDO]"),
                    "FillRule": {"linearGradient2": {
                        "min": {"color": {"Literal": {"Value": "'#FBE6D9'"}}},
                        "max": {"color": {"Literal": {"Value": f"'{LARANJA_ESC}'"}}},
                        "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}},
                    "fontColor": cor(TINTA)},
                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
                 "subTotals": [{"properties": {"rowSubtotals": lit("false"),
                                               "columnSubtotals": lit("false")}}]},
        titulo_medida="Título página distritos",
        subtitulo="IDO por distrito (linhas) e mês (colunas). Rampa de uma matiz só, do claro ao "
                  "escuro, e o valor escrito em cada célula.")
    p.ficha("Localizar onde e quando a infestação é maior",
            "Célula; luminosidade de uma rampa laranja, com o número escrito (não depende só da cor)",
            "Nenhuma: a página mostra o ano inteiro de propósito. Passe o mouse para ver a base da célula")
    P.append(p)

    # ---- 5. Ovos por palheta (distribuição do notebook) ---------------------
    p = Pagina("ovos", "Ovos por palheta",
               "Quantos ovos tem uma palheta positiva típica?")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.visual(
        "distribuicao", "clusteredColumnChart", 24, CORPO_Y, 1232, CORPO_H,
        papeis={"Category": ["fato_leituras.faixa_ovos"], "Series": ["fato_leituras.ano"],
                "Y": [("[% das palhetas positivas]", "% das palhetas positivas")]},
        ordem=[("fato_leituras.faixa_ovos", "Ascending")],
        objetos={**eixos("% das palhetas positivas do ano", 0), **LEG, **ROTULOS,
                 "dataPoint": cores_series(cores_ano_fato)},
        titulo_medida="Título página ovos",
        subtitulo="Palhetas positivas por faixa de ovos, em % do total de cada ano. Faixas largas "
                  "no fim porque a contagem tem cauda longa.")
    p.ficha("Caracterizar a distribuição",
            "Coluna por faixa (histograma em faixas crescentes, no lugar da densidade em escala log "
            "do notebook); comprimento a partir do zero",
            "Distrito: ver se a cauda longa se repete em cada território")
    P.append(p)

    # ---- 6. Mapa (gráfico 4 do relatório e mapa do app) --------------------
    p = Pagina("mapa", "Mapa de cobertura",
               "Onde há muito ovo e nenhuma EDL por perto? (últimos 90 dias de coleta)")
    p.filtro_pagina("dim_calendario.janela_mapa", "'sim'")
    p.filtro_pagina("dim_armadilha.no_recife", "'sim'")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    classes = valores_csv("pontos_mapa", "classe", "classe_ordem")
    rampa = {"sem leitura válida": CINZA, "EDL ativa": AZUL}
    cores_q = ["#EC9562", "#E0703A", LARANJA, LARANJA_ESC]
    qi = 0
    for c in classes:
        if c not in rampa:
            rampa[c] = cores_q[min(qi, 3)]
            qi += 1
    mapa = p.visual(
        "mapa", "scatterChart", 24, CORPO_Y, 760, CORPO_H,
        papeis={"Category": ["pontos_mapa.id"], "Series": ["pontos_mapa.classe"],
                "X": [("[Longitude]", "Longitude")], "Y": [("[Latitude]", "Latitude")]},
        ordem=[("pontos_mapa.classe", "Ascending")],
        objetos={"valueAxis": [{"properties": {"show": lit("false"), "gridlineShow": lit("false")}}],
                 "categoryAxis": [{"properties": {"show": lit("false"), "gridlineShow": lit("false")}}],
                 "dataPoint": cores_series([(comparacao("pontos_mapa.classe", "'" + c.replace("'", "''") + "'"), h)
                                            for c, h in rampa.items()]),
                 "legend": [{"properties": {"show": lit("true"), "position": txt("Right")}}]},
        titulo_medida="Título página mapa",
        subtitulo="Cada ponto é uma ovitrampa na sua coordenada, na faixa do IDO (quartis, do "
                  "claro ao escuro); os pontos azuis são as EDLs ativas.")
    p.cartao("c_cob", "% Armadilhas cobertas", "Armadilhas com EDL a até 500 m", 800, CORPO_Y, w=220)
    p.cartao("c_pq", "Pontos quentes sem EDL", "Pontos quentes sem EDL", 1036, CORPO_Y, w=220)
    rank = p.visual(
        "prioridade", "barChart", 800, 208, 456, 400,
        papeis={"Category": ["pontos_mapa.bairro"],
                "Y": [("[Pontos quentes sem EDL]", "Pontos quentes sem EDL")]},
        ordem=[("[Pontos quentes sem EDL]", "Descending")],
        objetos={**eixos(), "dataPoint": [{"properties": {"fill": cor(LARANJA_ESC)}}], **ROTULOS},
        titulo_medida="Título página prioridade",
        subtitulo="Onde instalar primeiro: bairros pelo número de pontos quentes fora do alcance "
                  "de qualquer EDL. Clique num bairro para destacá-lo no mapa.")
    p.ficha("Localizar concentrações e lacunas no espaço; ranquear bairros",
            "Ponto; posição geográfica, luminosidade de uma rampa laranja para o IDO e azul (matiz "
            "oposta) para a EDL. Ranking em barra: comprimento",
            "Clicar num bairro do ranking destaca os seus pontos no mapa: passa de \"qual bairro\" "
            "para \"onde dentro do bairro\". Dica de ferramenta mostra o código da armadilha")
    P.append(p)

    # ---- 6b. Mapa do Recife (visual de mapa nativo, com mapa de fundo) -----
    # Mesmo cruzamento da pagina anterior, sobre a geografia da cidade. A pagina
    # de dispersao fica como alternativa de proposito: o visual de mapa depende de
    # internet e de permissao do tenant, e sem os dois ele nao desenha. No visual
    # de mapa, X e a latitude e Y a longitude -- o contrario da dispersao.
    p = Pagina("mapa_recife", "Mapa do Recife",
               "O mesmo cruzamento sobre o mapa da cidade (últimos 90 dias de coleta)")
    p.filtro_pagina("dim_calendario.janela_mapa", "'sim'")
    p.filtro_pagina("dim_armadilha.no_recife", "'sim'")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.visual(
        "mapa_geo", "map", 24, CORPO_Y, 1232, CORPO_H,
        papeis={"Category": ["pontos_mapa.id"], "Series": ["pontos_mapa.classe"],
                "X": [("[Latitude]", "Latitude")], "Y": [("[Longitude]", "Longitude")]},
        ordem=[("pontos_mapa.classe", "Ascending")],
        objetos={"dataPoint": cores_series(
                     [(comparacao("pontos_mapa.classe", "'" + c.replace("'", "''") + "'"), h)
                      for c, h in rampa.items()]),
                 "legend": [{"properties": {"show": lit("true"), "position": txt("Right")}}],
                 "bubbles": [{"properties": {"bubbleSize": lit("-30D")}}]},
        titulo_medida="Título página cobertura",
        subtitulo="O mesmo conteúdo da página Mapa de cobertura, agora sobre o mapa da cidade. "
                  "Laranja: ovitrampa na faixa do IDO, do claro ao escuro. Azul: EDL ativa. Este "
                  "visual precisa de internet e de permissão do tenant; sem um dos dois, use a "
                  "página Mapa de cobertura, que não depende de nenhum.")
    p.ficha("Localizar concentrações e lacunas sobre a geografia real",
            "Ponto sobre mapa; posição geográfica verdadeira, luminosidade de uma rampa laranja "
            "para o IDO e azul (matiz oposta) para a EDL. O mapa de fundo dá a referência de "
            "bairro e de via que a dispersão não tem",
            "Distrito: aproxima a leitura no território de quem mantém aquele cadastro")
    P.append(p)

    # ---- 7. Bairros (gráfico 5 do relatório, multivariado; tabela do app) ---
    p = Pagina("bairros", "Bairros",
               "Os bairros mais infestados são os menos cobertos por EDL? (últimos 90 dias)")
    p.filtro_pagina("dim_calendario.janela_mapa", "'sim'")
    p.filtro_pagina("dim_armadilha.no_recife", "'sim'")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    disp = p.visual(
        "dispersao", "scatterChart", 24, CORPO_Y, 680, CORPO_H,
        papeis={"Category": ["dim_armadilha.bairro"], "Series": ["dim_distrito.distrito"],
                "X": [("[% Armadilhas cobertas]", "Armadilhas cobertas por EDL")],
                "Y": [("[IDO do bairro (10+ armadilhas)]", "IDO")],
                "Size": [("[Armadilhas]", "Armadilhas")]},
        objetos={"valueAxis": [{"properties": {"showAxisTitle": lit("true"), "titleText": txt("IDO"),
                                               "start": lit("0D")}}],
                 "categoryAxis": [{"properties": {"showAxisTitle": lit("true"),
                                                  "titleText": txt("Armadilhas cobertas por EDL"),
                                                  "start": lit("0D"), "end": lit("1D")}}],
                 "dataPoint": cores_series([(comparacao("dim_distrito.distrito", f"'DS {d}'"), h)
                                            for d, h in zip(["I", "II", "III", "IV", "V", "VI", "VII", "VIII"],
                                                            OKABE)]),
                 "legend": [{"properties": {"show": lit("true"), "position": txt("Top")}}]},
        titulo_medida="Título página bairros",
        subtitulo="Cada círculo é um bairro com 10 ou mais armadilhas: IDO (vertical), % coberta por "
                  "EDL (horizontal), tamanho = armadilhas, cor = distrito.")
    p.visual(
        "tabela", "tableEx", 720, CORPO_Y, 536, CORPO_H,
        papeis={"Values": ["dim_armadilha.bairro", ("[IDO]", "IDO"), ("[Armadilhas]", "Armadilhas"),
                           ("[% Armadilhas cobertas]", "Cobertas por EDL"),
                           ("[Positivas]", "Positivas")]},
        ordem=[("[IDO]", "Descending")],
        titulo="Bairros com maior IDO, com a base de cada número")
    p.ficha("Encontrar correlação e exceções entre duas medidas, com tamanho e grupo",
            "Ponto; posição x e y para as duas medidas da decisão, área para o tamanho e matiz "
            "(Okabe-Ito, segura para daltônicos) para o distrito",
            "Clicar num bairro na dispersão filtra a tabela: a base de um IDO alto com poucas "
            "armadilhas pesa menos que com muitas")
    P.append(p)

    # ---- 8. Distância à EDL (gráfico 3 do relatório) -----------------------
    p = Pagina("distancia", "Distância à EDL",
               f"Perto da EDL, o índice é diferente? ({ano_atual})")
    p.filtro_pagina("dim_calendario.ano", f"{ano_atual}L")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.visual(
        "ipo_faixa", "barChart", 24, CORPO_Y, 600, CORPO_H,
        papeis={"Category": ["dim_armadilha.faixa_distancia"], "Y": [("[IPO]", "IPO")]},
        ordem=[("dim_armadilha.faixa_distancia", "Ascending")],
        objetos={**eixos(None, 0, 100), "dataPoint": [{"properties": {"fill": cor(CINZA_ESC)}}],
                 **ROTULOS},
        titulo="IPO: o mesmo em todas as distâncias",
        subtitulo="IPO por faixa de distância da ovitrampa à EDL mais próxima.")
    p.visual(
        "ido_faixa", "barChart", 640, CORPO_Y, 616, CORPO_H,
        papeis={"Category": ["dim_armadilha.faixa_distancia"], "Y": [("[IDO]", "IDO")]},
        ordem=[("dim_armadilha.faixa_distancia", "Ascending")],
        objetos={**eixos(None, 0, 350), "dataPoint": [{"properties": {"fill": cor(LARANJA)}}],
                 **ROTULOS},
        titulo_medida="Título página distância",
        subtitulo="IDO por faixa de distância. O intervalo de confiança (bootstrap) está no relatório "
                  "Quarto, gráfico 3.")
    p.ficha("Comparar valores entre categorias ordenadas (faixas de distância)",
            "Barra; comprimento a partir do zero. As faixas seguem a ordem da distância, não do valor",
            "Distrito: ver se o padrão da cidade vale no território")
    P.append(p)

    # ---- 9. Eficácia (gráfico 6 do relatório e tela do app) -----------------
    p = Pagina("eficacia", "Eficácia",
               "As EDLs instaladas reduziram os ovos perto delas? (diferença em diferenças)")
    p.visual(
        "coortes", "barChart", 24, CORPO_Y, 760, 336,
        papeis={"Category": ["eficacia_coortes.coorte"],
                "Y": [("[Efeito na coorte (queda)]", "Caiu perto da EDL"),
                      ("[Efeito na coorte (alta)]", "Subiu perto da EDL")]},
        ordem=[("eficacia_coortes.coorte", "Ascending")],
        objetos={**eixos(), "dataPoint": [cor_medida("Efeito na coorte (queda)", AZUL),
                                          cor_medida("Efeito na coorte (alta)", LARANJA)], **LEG},
        titulo_medida="Título página eficácia",
        subtitulo="Efeito no IDO por data de instalação: variação perto da EDL menos a variação "
                  "longe dela, 42 dias antes e depois. Barra à esquerda do zero = caiu.")
    p.visual(
        "raios", "tableEx", 800, CORPO_Y, 456, 260,
        papeis={"Values": ["eficacia_sensibilidade.raio", ("[Efeito no raio]", "Efeito no IDO"),
                           ("[IC 95% inferior]", "IC 95% inferior"),
                           ("[IC 95% superior]", "IC 95% superior"),
                           "eficacia_sensibilidade.armadilhas_tratadas"]},
        ordem=[("eficacia_sensibilidade.raio", "Ascending")],
        titulo="O efeito não cresce perto da estação",
        subtitulo="Intervalo de negativo a positivo = ainda não dá para dizer que houve efeito.")
    p.texto("Como ler", "Cada barra compara as ovitrampas perto da EDL nova com as longe de "
            "qualquer EDL, antes e depois da instalação. As coortes, uma a uma, não têm intervalo: "
            "várias têm menos de 10 armadilhas tratadas, por isso a conclusão vem da tabela.",
            800, 372, 456, 236, chave="leitura")
    p.visual(
        "ido_x_ipo", "tableEx", 24, 448, 760, 160,
        papeis={"Values": ["eficacia_coortes.coorte",
                           ("[Efeito na coorte]", "Efeito no IDO"),
                           ("[Efeito na coorte (IPO, p.p.)]", "Efeito no IPO (p.p.)"),
                           "eficacia_coortes.armadilhas_tratadas"]},
        ordem=[("eficacia_coortes.coorte", "Ascending")],
        titulo_medida="Título página IPO perto da EDL",
        subtitulo="A AVD declarou a pergunta como \u201ca positividade cai no entorno das EDLs?\u201d, "
                  "e esta é a resposta literal. Várias coortes tratadas partem de 100,0% de "
                  "positividade: no teto, o IPO não tem como mostrar redução. O IDO, que conta "
                  "ovos na palheta positiva, ainda tem variação. As duas colunas lado a lado são "
                  "o argumento da troca de indicador.")
    p.ficha("Comparar estimativas com um valor de referência (zero) e entre si",
            "Barra divergente; comprimento a partir do zero, azul para queda e laranja para alta. "
            "Tabela para o efeito por raio com o intervalo",
            "Nenhuma: o resultado é do método inteiro, e filtrar uma coorte isolada levaria a "
            "uma conclusão que o dado não sustenta")
    P.append(p)

    # ---- 10. Atraso (gráfico 7 do relatório e tela do app) ------------------
    p = Pagina("atraso", "Atraso",
               "Quanto tempo a ficha leva da coleta até a digitação, por distrito?")
    p.cartao("c_med", "Atraso mediano (dias)", "Mediana da cidade (dias)", 24, CORPO_Y, w=280)
    p.cartao("c_pct", "% Digitadas depois de um ciclo", "Digitadas depois de 15 dias", 320, CORPO_Y, w=280)
    p.visual(
        "caixas", "columnChart", 24, 208, 1232, 400,
        papeis={"Category": ["dim_distrito.distrito"],
                "Y": [("[Caixa: até o P25]", "Até o 1º quartil"),
                      ("[Caixa: P25 à mediana]", "1º quartil à mediana"),
                      ("[Caixa: mediana ao P75]", "Mediana ao 3º quartil")]},
        ordem=[("dim_distrito.distrito", "Ascending")],
        objetos={**eixos("dias da coleta à digitação", 0, 45),
                 "dataPoint": [cor_medida("Caixa: até o P25", "#FFFFFF"),
                               cor_medida("Caixa: P25 à mediana", "#C9CEC6"),
                               cor_medida("Caixa: mediana ao P75", "#8D968F")],
                 "legend": [{"properties": {"show": lit("false")}}],
                 "y1AxisReferenceLine": [{"properties": {
                     "show": lit("true"), "value": lit("15D"), "lineColor": cor(LARANJA),
                     "style": txt("dashed"), "dataLabelShow": lit("true"),
                     "dataLabelText": txt("Name"), "displayName": txt("Um ciclo (15 dias)")},
                     "selector": {"id": "1"}}]},
        titulo_medida="Título página atraso por distrito",
        subtitulo="Caixa = 50% centrais das leituras de 2026 (só 2026 tem data de digitação); a "
                  "troca de cinza marca a mediana. Linha tracejada laranja: um ciclo.")
    p.ficha("Comparar distribuições entre grupos",
            "Caixa (os três quartis, sem os bigodes: o Power BI não tem boxplot nativo); posição "
            "vertical numa escala comum, com a referência de um ciclo",
            "Nenhuma de propósito: o atraso não deve filtrar o IDO das outras páginas")
    P.append(p)

    # ---- 11. Cadastro de EDL (tela Cadastro do app) ------------------------
    p = Pagina("cadastro", "Cadastro de EDL",
               "O que falta no cadastro para a estação entrar na medida de eficácia?")
    p.segmentacao("ds", "dim_distrito.distrito", 1056, 16, rotulo="Distrito")
    p.cartao("c_locais", "Locais de EDL", "Locais ativos", 24, CORPO_Y, w=236)
    p.cartao("c_edls", "EDLs ativas", "EDLs instaladas", 276, CORPO_Y, w=236)
    p.cartao("c_sem_data", "Locais sem data de instalação", "Sem data de instalação",
             528, CORPO_Y, w=236)
    p.cartao("c_sem_coord", "Locais sem coordenada", "Sem coordenada", 780, CORPO_Y, w=236)
    p.visual(
        "cadastro", "tableEx", 24, 208, 1232, 400,
        papeis={"Values": ["dim_edl.id_edl", "dim_edl.nome", "dim_edl.categoria",
                           "dim_edl.bairro", "dim_edl.logradouro",
                           ("[EDLs ativas]", "EDLs"), "dim_edl.data_instalacao",
                           ("dim_edl.precisao_data", "Precisão da data"),
                           ("dim_edl.coordenada", "Origem da coordenada"), "dim_edl.status"]},
        ordem=[("dim_edl.bairro", "Ascending")],
        titulo_medida="Título página cadastro",
        subtitulo="Um ponto estratégico por linha. Precisão da data: dia quando a planilha traz a "
                  "data exata, mês quando a anotação diz só o mês (nesse caso vale o dia 01). "
                  "Origem da coordenada: planilha, shapefile (recuperada) ou sem coordenada.")
    p.ficha("Localizar um registro individual e ver o que falta nele",
            "Tabela; posição em linha e coluna. É o único visual do relatório em que o registro "
            "individual importa: para resolver a pendência o gestor precisa do nome do ponto",
            "Distrito: cada DS mantém o seu próprio arquivo de EDL, e a pendência se resolve "
            "distrito por distrito, com quem mantém aquele arquivo")
    P.append(p)

    # ---- 12. Qualidade do dado (tela Qualidade do app) ---------------------
    p = Pagina("qualidade", "Qualidade do dado",
               "Esta execução pode ser usada? O que o tratamento recuperou e o que ainda falta?")
    p.cartao("c_ok", "Verificações que passaram", "Verificações que passaram", 24, CORPO_Y, w=300)
    p.cartao("c_total", "Verificações", "Verificações desta execução", 340, CORPO_Y, w=300)
    p.visual(
        "itens", "tableEx", 24, 208, 760, 400,
        papeis={"Values": [("diag_itens.ordem", "#"), "diag_itens.secao", "diag_itens.item",
                           ("[Número do diagnóstico]", "Valor")]},
        ordem=[("diag_itens.ordem", "Ascending")],
        titulo_medida="Título página qualidade",
        subtitulo="Números desta execução: volume lido, ganho da normalização da chave e "
                  "completude espacial. A justificativa de cada tratamento está em "
                  "DECISOES-DE-LIMPEZA.md.")
    p.visual(
        "verificacoes", "tableEx", 800, 208, 456, 400,
        papeis={"Values": [("diag_verificacoes.ordem", "#"),
                           ("diag_verificacoes.verificacao", "Verificação"),
                           "diag_verificacoes.resultado"]},
        ordem=[("diag_verificacoes.ordem", "Ascending")],
        titulo="Verificações automáticas",
        subtitulo="Uma falha aqui é aviso no log, não parada: o pipeline grava a saída de todo "
                  "jeito, então confira a causa antes de publicar. Resultado zero num distrito "
                  "inteiro é tratado como suspeita de defeito, não como achado.")
    p.ficha("Conferir valores de controle da própria execução",
            "Tabela; posição em linha e coluna. Número isolado, sem comparação visual: aqui o "
            "valor exato importa mais do que a magnitude relativa",
            "Nenhuma de propósito: estes números descrevem a base inteira e não respondem a "
            "filtro de distrito ou de período — é por isso que as tabelas diag_* entram no "
            "modelo sem relação")
    P.append(p)

    return P


TEMA = {
    "name": "MIRAVEC",
    "dataColors": [AZUL, LARANJA, CINZA_ESC, "#E0703A", LARANJA_ESC, CINZA, "#3987E5", "#EC9562"],
    "foreground": TINTA, "foregroundNeutralSecondary": "#47524C", "background": "#FFFFFF",
    "backgroundLight": "#F4F5F2", "tableAccent": AZUL, "good": AZUL, "bad": LARANJA,
    "neutral": CINZA_ESC,
    "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "color": TINTA},
                    "label": {"fontFace": "Segoe UI", "color": "#47524C"}},
    "visualStyles": {"*": {"*": {"dropShadow": [{"show": False}], "border": [{"show": False}]}}},
}


def gerar_relatorio(base_tema):
    if RELATORIO.exists():
        shutil.rmtree(RELATORIO)
    escrever(RELATORIO / "definition.pbir", {
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NOME}.SemanticModel"}}})
    escrever(RELATORIO / ".platform", {
        "$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NOME},
        "config": {"version": "2.0", "logicalId": tag("relatorio")}})
    d = RELATORIO / "definition"
    escrever(d / "version.json", {
        "$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"})
    escrever(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/1.2.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.61", "type": "SharedResources"},
            "customTheme": {"name": "MIRAVEC.json", "reportVersionAtImport": "5.61",
                            "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "MIRAVEC.json", "path": "MIRAVEC.json", "type": "CustomTheme"}]},
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True}})
    escrever(RELATORIO / "StaticResources" / "RegisteredResources" / "MIRAVEC.json", TEMA)
    destino = RELATORIO / "StaticResources" / "SharedResources" / "BaseThemes" / "CY24SU10.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(base_tema, destino)
    P = paginas()
    escrever(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.nome for p in P], "activePageName": P[0].nome})
    for p in P:
        escrever(d / "pages" / p.nome / "page.json", p.json())
        for v in p.visuais:
            escrever(d / "pages" / p.nome / "visuals" / v["name"] / "visual.json", v)
    return P


def conferir_referencias(medidas, P):
    """Todo campo usado num visual existe no modelo (o Desktop nao abre se faltar)."""
    colunas = {f"{t}.{c}" for t, cs in TABELAS.items() for c in cs}
    usados = set()

    def andar(o):
        if isinstance(o, dict):
            if "Measure" in o and "Property" in o["Measure"]:
                usados.add("[" + o["Measure"]["Property"] + "]")
            elif "Column" in o and "Entity" in o["Column"]["Expression"].get("SourceRef", {}):
                usados.add(o["Column"]["Expression"]["SourceRef"]["Entity"] + "." + o["Column"]["Property"])
            for v in o.values():
                andar(v)
        elif isinstance(o, list):
            for v in o:
                andar(v)
    for p in P:
        andar(p.json())
        for v in p.visuais:
            andar(v)
    falta = sorted(u for u in usados if (u[1:-1] not in medidas if u.startswith("[") else u not in colunas))
    if falta:
        raise SystemExit(f"campos usados no relatório que não existem no modelo: {falta}")
    return len(usados)


def conferir_dax():
    """Parenteses fechados e toda [medida] e tabela[coluna] citada existe no modelo."""
    medidas = ler_medidas((BI / "medidas.dax").read_text(encoding="utf-8")) + ler_medidas(MEDIDAS_EXTRAS)
    nomes = {n for n, _, _ in medidas}
    colunas = {f"{t}[{c}]" for t, cs in TABELAS.items() for c in cs}
    erros = []
    for n, e, _ in medidas:
        e = re.sub(r'"[^"]*"', "", e)
        if e.count("(") != e.count(")"):
            erros.append(f"{n}: parênteses")
        erros += [f"{n}: medida [{r}]" for r in re.findall(r"(?<![\w\]])\[([^\]]+)\]", e)
                  if r not in nomes and not r.startswith("@")]
        erros += [f"{n}: coluna {t}[{c}]" for t, c in re.findall(r"(\w+)\[([^\]]+)\]", e)
                  if f"{t}[{c}]" not in colunas]
    if erros:
        raise SystemExit("DAX com problema: " + "; ".join(erros))


def conferir_csv():
    """Confere as colunas de todo CSV ANTES de qualquer escrita destrutiva.

    gerar_modelo() apaga o SemanticModel inteiro antes de reescrever. Sem esta
    conferencia na frente, rodar o gerador sem ter rodado o pipeline em R
    deixava o modelo pela metade: apagado e nao reescrito.
    """
    for nome, colunas in TABELAS.items():
        arq = DADOS / f"{nome}.csv"
        if not arq.exists():
            raise SystemExit(f"{arq} não existe: rode Rscript executar_pipeline.R antes")
        cab = next(csv.reader(open(arq, encoding="utf-8")))
        falta = set(colunas) - set(cab)
        if falta:
            raise SystemExit(f"{nome}.csv sem as colunas {sorted(falta)}: "
                             "rode Rscript executar_pipeline.R antes")


def main():
    import sys
    tema = Path(sys.argv[1]) if len(sys.argv) > 1 else BI / "tema_base" / "CY24SU10.json"
    if not tema.exists():
        raise SystemExit(f"tema base do Power BI não encontrado: {tema}")
    conferir_csv()
    conferir_dax()
    medidas = gerar_modelo()
    P = gerar_relatorio(tema)
    n = conferir_referencias(set(medidas), P)
    escrever(BI / f"{NOME}.pbip", {
        "version": "1.0", "artifacts": [{"report": {"path": f"{NOME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    print(f"{len(TABELAS)} tabelas, {len(medidas)} medidas, {len(RELACOES)} relações; "
          f"{len(P)} páginas, {sum(len(p.visuais) for p in P)} visuais, {n} campos conferidos")


if __name__ == "__main__":
    main()
