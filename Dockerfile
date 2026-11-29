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

# sf precisa de GDAL, GEOS, PROJ e udunits; RPostgres precisa de libpq.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgdal-dev libgeos-dev libproj-dev libudunits2-dev libpq-dev \
      libssl-dev libxml2-dev libcurl4-openssl-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# A restauracao vem antes do codigo de proposito: mudar um arquivo em R/ nao
# deve refazer a instalacao dos 102 pacotes. A imagem rocker ja aponta para um
# repositorio com binario para Linux, entao nao ha compilacao demorada.
COPY renv.lock renv.lock
RUN R -q -e "install.packages('renv', repos = 'https://cloud.r-project.org')" \
 && R -q -e "renv::restore(lockfile = 'renv.lock', library = .libPaths()[1], prompt = FALSE)"

COPY R/ R/
COPY tests/ tests/
COPY executar_pipeline.R ./

CMD ["Rscript", "executar_pipeline.R"]
