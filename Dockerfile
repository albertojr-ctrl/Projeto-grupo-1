# Dockerfile ----------------------------------------------------------------
# Ambiente reprodutivel do pipeline MIRAVEC.
#
# A imagem fixa o R 4.3.3, que e a versao declarada no renv.lock. E isso que
# faz o "clone limpo roda sem ajuste manual" do marco de 19/09 valer em
# qualquer maquina, inclusive nas que nao conseguem compilar pacote de fonte
# (Windows sem Rtools, por exemplo).
#
#   docker build -t miravec .
#   docker run --rm -v "$PWD/data:/app/data" miravec
#
# As planilhas da GEVACZ nao sao versionadas (ver data/raw/README.md): elas
# entram pelo volume montado acima, em data/raw/. A saida aparece em
# data/processed/ na maquina de quem rodou, inclusive o miravec_app.html.
FROM rocker/r-ver:4.3.3

# sf precisa de GDAL, GEOS e PROJ; units precisa de udunits2; RPostgres de
# libpq. Os tres ultimos cobrem curl, openssl e xml2, que entram como
# dependencia de boa parte dos 102 pacotes do lock.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgdal-dev libgeos-dev libproj-dev libudunits2-dev libpq-dev \
      libssl-dev libxml2-dev libcurl4-openssl-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# A restauracao vem antes do codigo de proposito: mudar um arquivo em R/ nao
# deve refazer a instalacao dos 102 pacotes.
#
# O renv.lock registra o CRAN (cloud.r-project.org), que para Linux so serve
# codigo-fonte: restaurar de la compilaria os 102 pacotes, sf incluido, o que
# leva mais de uma hora e costuma estourar a memoria do build. O
# RENV_CONFIG_REPOS_OVERRIDE aponta o renv para o Posit Package Manager, que
# serve o mesmo pacote na mesma versao ja compilado para esta distribuicao.
# A versao de cada pacote continua vindo do lock; muda so a forma de entrega.
COPY renv.lock renv.lock
RUN R -q -e "install.packages('renv', repos = 'https://cloud.r-project.org')" \
 && CODENAME="$(. /etc/os-release && echo "$VERSION_CODENAME")" \
 && RENV_CONFIG_REPOS_OVERRIDE="https://packagemanager.posit.co/cran/__linux__/${CODENAME}/latest" \
    R -q -e "renv::restore(lockfile = 'renv.lock', library = .libPaths()[1], prompt = FALSE)"

# Falha no build, e nao na primeira execucao, se algum pacote de sistema
# faltou: sf so acusa GDAL ausente na hora de carregar.
RUN R -q -e "library(sf); library(dplyr); library(readxl); library(RSQLite); cat('pacotes ok\n')"

COPY R/ R/
COPY web/ web/
COPY tests/ tests/
COPY executar_pipeline.R ./

# --fonte planilhas e explicito de proposito: sem ele o pipeline tenta o banco
# Neon quando encontra DATABASE_URL no ambiente, e quem avalia nao tem essa
# credencial. Assim a execucao no contêiner e sempre a mesma.
CMD ["Rscript", "executar_pipeline.R", "--fonte", "planilhas"]
