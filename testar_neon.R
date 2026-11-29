# testar_neon.R ---------------------------------------------------------
# Confere a ligacao com o banco Neon antes de rodar o pipeline.
#
#   Rscript testar_neon.R
#
# Le a DATABASE_URL do .env.local (criado pelo `neon deploy`), conecta, e
# diz se as tabelas que o ETL-GEVACZ grava estao la. Nao altera nada no
# banco: so le.

suppressPackageStartupMessages({
  library(dplyr)
  source(file.path("R", "utils.R"))
  source(file.path("R", "00_neon.R"))
})

ok <- function(x) cat("  [ok]   ", x, "\n", sep = "")
falta <- function(x) cat("  [falta] ", x, "\n", sep = "")

cat("Teste da ligacao com o Neon\n\n")
url <- url_do_banco()
if (!nzchar(url)) {
  falta("DATABASE_URL: nao achei no ambiente, no .env.local nem no .env")
  cat("\nRode `neon deploy` nesta pasta e tente de novo.\n")
  quit(status = 1)
}
ok(paste("URL do banco:", url_sem_senha(url)))

con <- conectar_neon(url)
on.exit(DBI::dbDisconnect(con))
versao <- DBI::dbGetQuery(con, "SELECT version() AS v")$v
ok(paste("conectado:", sub(" on .*", "", versao)))

esperado <- list(
  monitoramento = c("ano", "ciclo", "distrito", "bairro", "id_ovt", "numero_ovos",
                    "observacao", "data_campo", "data_digitacao"),
  cadastro = c("id_ovt", "latitude", "longitude")
)
pronto <- TRUE
for (t in names(esperado)) {
  if (!DBI::dbExistsTable(con, t)) {
    falta(paste0("tabela ", t)); pronto <- FALSE; next
  }
  n <- DBI::dbGetQuery(con, paste0("SELECT count(*) AS n FROM ", t))$n
  sem <- setdiff(esperado[[t]], DBI::dbListFields(con, t))
  if (length(sem)) {
    falta(paste0("tabela ", t, " sem as colunas: ", paste(sem, collapse = ", "))); pronto <- FALSE
  } else ok(paste0("tabela ", t, ": ", format(as.numeric(n), big.mark = ".", decimal.mark = ","), " linhas"))
}
if (DBI::dbExistsTable(con, "cadastro")) {
  if (all(c("latitude_texto", "longitude_texto") %in% DBI::dbListFields(con, "cadastro"))) {
    ok("cadastro com latitude_texto e longitude_texto (coordenadas completas)")
  } else {
    cat("  [aviso] cadastro sem latitude_texto/longitude_texto: cerca de 256 armadilhas\n",
        "          ficam sem coordenada. Aplique etl-gevacz/transform.py no ETL.\n", sep = "")
  }
}

cat("\n")
if (pronto) {
  cat("Tudo pronto. Rode: Rscript executar_pipeline.R\n")
} else {
  cat("O banco esta acessivel, mas falta o que o ETL-GEVACZ grava.\n",
      "Rode o ETL (notebook do Colab) com o Secret DATABASE_URL igual ao do .env.local.\n", sep = "")
  quit(status = 1)
}
