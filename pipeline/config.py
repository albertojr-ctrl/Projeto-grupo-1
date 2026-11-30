"""Todas as regras numéricas e caminhos do pipeline, num lugar só.

Mudar um número aqui muda o resultado: registre o motivo em DECISOES-DE-LIMPEZA.md.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_BRUTOS = RAIZ / "data" / "raw"
DIR_EXTERNAS = DIR_BRUTOS / "externas"          # respostas brutas das APIs externas
DIR_SAIDA = RAIZ / "data" / "processed"
DIR_MAPA = DIR_SAIDA / "mapa"
DIR_AUDITORIA = DIR_SAIDA / "auditoria"
DIR_LOGS = RAIZ / "logs"
ARQ_BANCO = DIR_SAIDA / "miravec.sqlite"
ARQ_MANIFESTO = DIR_SAIDA / "manifesto_fontes.csv"
TEMPLATE_MAPA = RAIZ / "web" / "mapa_template.html"
TEMPLATE_APP = RAIZ / "web" / "app_template.html"

# --- Território ----------------------------------------------------------------
GEOCODIGO_RECIFE = 2611606                     # código IBGE do município
LIM_LAT = (-8.30, -7.90)                       # retângulo do Recife
LIM_LON = (-35.05, -34.80)
GRAU_LAT, GRAU_LON = 8, 34                     # magnitude esperada, decide onde vai a vírgula
DS_ROMANO = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
EPSG_UTM = 31985                               # SIRGAS 2000 / UTM 25S, em metros
TOLERANCIA_LIMITE_M = 100                      # coordenada além disso do município é erro

# --- Leituras --------------------------------------------------------------------
OBS_SEM_LEITURA = {"F", "E", "R", "D"}         # fechada, extraviada, recusada, desocupada
CODIGOS_OBS = {"F", "E", "R", "D", "REC"}      # legenda das planilhas antigas
LIMITE_OVOS = 10_000                           # acima disso é data do Excel digitada como contagem
LIMITE_OVOS_CONFERIR = 3_000                   # plausível, mas raro: vai para conferência
DATA_MINIMA, DATA_MAXIMA = "2015-01-01", "2035-12-31"
DIA_CICLO_1 = (1, 15)                          # o ciclo 1 cai em meados de janeiro
DIAS_POR_CICLO = 15.2
TOLERANCIA_CICLO_D = 60
LATENCIA_MAX_D = 400                           # tempo de processo acima disso é data errada

# --- Cobertura, mapa e prioridade -------------------------------------------------------
RAIO_PADRAO_M = 500                            # meio da faixa de distância média entre EDLs (458 a 769 m)
JANELA_MAPA_DIAS = 90                          # "agora" = os últimos 90 dias de coleta
QUANTIL_QUENTE = 0.75                          # ponto quente = quartil mais alto do IDO

# --- Eficácia (diferença em diferenças) ---------------------------------------------
JANELA_ANTES_D = 42
DEFASAGEM_D = 28                               # o piriproxifeno age na geração seguinte
JANELA_DEPOIS_D = 42
N_BOOTSTRAP = 1000
SEMENTE = 20261201
RAIOS_SENSIBILIDADE = (250, 350, 500)
PLACEBO_D = 365

# --- Página web ------------------------------------------------------------------------
MIN_ARMADILHAS_BAIRRO = 10
LIMITE_ATRASO_D = 15                           # um ciclo

# --- Contexto (fontes externas) --------------------------------------------------------
CENTRO_RECIFE = (-8.0476, -34.8770)            # Marco Zero; o Open-Meteo tem ~10 km de grade
ESTACAO_INMET = "A301"                         # Recife (automática)
DEFASAGENS_SEMANAS = range(0, 9)               # IDO hoje x casos daqui a k semanas
TAMANHO_CELULA_M = 500                         # grade do mapa de calor
MIN_ARMADILHAS_CELULA = 3                      # célula com menos armadilhas não é "quente"
