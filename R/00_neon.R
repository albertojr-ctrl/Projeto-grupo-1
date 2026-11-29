# 00_neon.R -------------------------------------------------------------
# Extracao das leituras e do georreferenciamento direto do banco Neon
# (Postgres na nuvem), onde o ETL-GEVACZ grava a camada Silver:
#
#   planilhas -> ETL-GEVACZ (MongoDB bronze -> PySpark -> Neon silver)
#             -> este pipeline (le do Neon a cada execucao)
#
# O Neon guarda o dado tipado, mas nao limpo: as datas com o ano errado, os
# codigos com barra e as linhas duplicadas continuam la. Por isso a limpeza
# de R/01_ingestao.R e aplicada em cima do que vem do banco, com as mesmas
# funcoes usadas para as planilhas.
#
# A credencial nunca fica no codigo. Ela vem da variavel DATABASE_URL, lida
# do ambiente ou dos arquivos .env.local / .env na raiz do projeto, que o
# `neon deploy` cria e que o .gitignore exclui.
#
# O cadastro de EDL e os shapefiles nao estao no Neon: continuam vindo de
# data/raw/.

suppressPackageStartupMessages({
  library(dplyr)
  library(stringr)
})

ARQUIVOS_ENV <- c(".env.local", ".env")
TABELAS_NEON <- c("monitoramento", "cadastro")


#' Le a URL do banco do ambiente ou de .env.local / .env.
#'
#' O `neon deploy` grava duas: DATABASE_URL (com pool, PgBouncer) e
#' DATABASE_URL_UNPOOLED (direta). O pipeline e um job de leitura em lote,
#' com uma conexao so: a recomendacao do Neon para esse caso e a direta. A
#' com pool fica de reserva. As outras variaveis do arquivo sao ignoradas.
#' Devolve "" se nao houver nenhuma.
url_do_banco <- function() {
  valor <- function(nome) {
    v <- Sys.getenv(nome)
    if (nzchar(v)) return(v)
    for (arq in ARQUIVOS_ENV[file.exists(ARQUIVOS_ENV)]) {
      linhas <- readLines(arq, warn = FALSE, encoding = "UTF-8")
      linha <- grep(paste0("^\\s*(export\\s+)?", nome, "\\s*="), linhas, value = TRUE)
      if (length(linha)) {
        v <- sub(paste0("^\\s*(export\\s+)?", nome, "\\s*=\\s*"), "", linha[1])
        return(gsub("^[\"']|[\"']\\s*$", "", trimws(v)))
      }
    }
    ""
  }
  url <- valor("DATABASE_URL_UNPOOLED")
  if (!nzchar(url)) url <- valor("DATABASE_URL")
  # o ETL usa o prefixo do SQLAlchemy; o libpq so entende postgresql://
  sub("^postgres(ql)?(\\+[a-z0-9]+)?://", "postgresql://", url)
}


#' Mostra a URL sem a senha, para log.
url_sem_senha <- function(url) sub("://([^:/@]+):[^@]*@", "://\\1:****@", url)


#' Separa a URL postgresql://usuario:senha@servidor:porta/banco?opcoes nos
#' parametros do libpq. O RPostgres nao interpreta a URL inteira passada
#' como nome do banco.
partes_da_url <- function(url) {
  m <- regmatches(url, regexec("^postgresql://(?:([^:@/]*)(?::([^@/]*))?@)?([^:/?]+)(?::(\\d+))?(?:/([^?]*))?(?:\\?(.*))?$", url, perl = TRUE))[[1]]
  if (!length(m)) stop("DATABASE_URL em formato inesperado: ", url_sem_senha(url), call. = FALSE)
  dec <- function(x) if (nzchar(x)) utils::URLdecode(x) else NULL
  p <- list(user = dec(m[2]), password = dec(m[3]), host = m[4],
            port = if (nzchar(m[5])) as.integer(m[5]) else NULL, dbname = dec(m[6]))
  if (nzchar(m[7])) {
    for (par in strsplit(m[7], "&", fixed = TRUE)[[1]]) {
      kv <- strsplit(par, "=", fixed = TRUE)[[1]]
      if (length(kv) == 2) p[[kv[1]]] <- utils::URLdecode(kv[2])
    }
  }
  Filter(Negate(is.null), p)
}


#' Abre a conexao. A URL do Neon ja traz sslmode=require.
conectar_neon <- function(url = url_do_banco()) {
  if (!nzchar(url)) {
    stop("DATABASE_URL nao encontrada (nem no ambiente, nem em .env.local ou .env). Rode ",
         "`neon deploy` na pasta do projeto ou use --fonte planilhas.", call. = FALSE)
  }
  if (!requireNamespace("RPostgres", quietly = TRUE)) {
    stop("Falta o pacote RPostgres. Rode: Rscript instalar_pacotes.R", call. = FALSE)
  }
  tryCatch(
    do.call(DBI::dbConnect, c(list(RPostgres::Postgres()), partes_da_url(url))),
    error = function(e) stop("Nao foi possivel conectar ao Neon (", url_sem_senha(url), "): ",
                             conditionMessage(e), call. = FALSE)
  )
}


#' SHA-256 de uma tabela extraida: entra na impressao digital da execucao,
#' para o pipeline saber se o banco mudou desde a ultima vez.
hash_tabela <- function(df) {
  tmp <- tempfile(fileext = ".csv")
  on.exit(unlink(tmp))
  readr::write_csv(df, tmp)
  unname(cli::hash_file_sha256(tmp))
}


#' Extrai monitoramento e cadastro do Neon e devolve no formato de
#' ler_leituras(), ler_leituras_historicas() e ler_georreferencia().
extrair_neon <- function(url = url_do_banco()) {
  con <- conectar_neon(url)
  on.exit(DBI::dbDisconnect(con), add = TRUE)
  log_etapa("lendo do Neon: ", url_sem_senha(url))

  faltam <- TABELAS_NEON[!vapply(TABELAS_NEON, function(t) DBI::dbExistsTable(con, t), logical(1))]
  if (length(faltam)) {
    stop("O banco nao tem a(s) tabela(s) ", paste(faltam, collapse = ", "),
         ". Rode o ETL-GEVACZ apontando para esta DATABASE_URL antes.", call. = FALSE)
  }

  # So as colunas usadas: menos dado trafegando a cada execucao.
  m <- DBI::dbGetQuery(con, "
    SELECT arquivo, aba, linha, ano, ciclo, distrito, bairro, bairro_area, id_ovt,
           numero_ovos, observacao, data_campo, data_leitura, data_digitacao, data_envio_ds
    FROM monitoramento")
  colunas_cad <- DBI::dbListFields(con, "cadastro")
  # Se o ETL guardar o texto original da coordenada (latitude_texto), ele e
  # usado: o conversor de R/utils.R recupera formatos que o cast do ETL perde.
  extra <- intersect(c("latitude_texto", "longitude_texto"), colunas_cad)
  cad <- DBI::dbGetQuery(con, paste(
    "SELECT id_ovt, latitude, longitude", if (length(extra)) paste0(", ", paste(extra, collapse = ", ")),
    "FROM cadastro"))
  log_etapa("Neon: ", format(nrow(m), big.mark = ".", decimal.mark = ","), " leituras em monitoramento, ",
            format(nrow(cad), big.mark = ".", decimal.mark = ","), " armadilhas em cadastro")

  data <- function(x) plausivel_ou_na(as.Date(x))
  base <- tibble::tibble(
    ano = as.integer(m$ano), ciclo = as.integer(m$ciclo),
    ds = DS_ROMANO[as.integer(m$distrito)],
    bairro = str_to_upper(str_squish(m$bairro)),
    bairro_area = str_to_upper(str_squish(m$bairro_area)),
    id_ovt_cru = str_squish(m$id_ovt),
    id_ovt = normalizar_id_ovt(str_remove_all(m$id_ovt, "[/-]")),
    n_ovos = as.numeric(m$numero_ovos),
    obs = na_if(str_to_upper(str_squish(m$observacao)), ""),
    dt_coleta = data(m$data_campo), dt_leitura = data(m$data_leitura),
    dt_dig = data(m$data_digitacao), dt_envio_ds = data(m$data_envio_ds),
    fonte = paste0("neon:monitoramento [", m$arquivo, " | ", m$aba, " | linha ", m$linha, "]")
  ) |>
    filter(!is.na(id_ovt), id_ovt != "")

  # 2026: a planilha geral ja vem no formato final.
  atual <- filter(base, ano >= 2026)

  # 2024 e 2025: o ETL guarda tambem as celulas vazias de cada ciclo. Fica
  # so a leitura com contagem, observacao ou data, e a limpeza das
  # planilhas antigas e aplicada igual.
  hist <- base |>
    filter(ano < 2026, !is.na(n_ovos) | !is.na(obs) | !is.na(dt_coleta)) |>
    mutate(bairro = coalesce(bairro, bairro_area)) |>
    limpar_obs_historica() |>
    corrigir_ano_coleta() |>
    remover_duplicadas()

  lat_txt <- if ("latitude_texto" %in% names(cad)) cad$latitude_texto else as.character(cad$latitude)
  lon_txt <- if ("longitude_texto" %in% names(cad)) cad$longitude_texto else as.character(cad$longitude)
  geo <- tibble::tibble(
    id_ovt_cru = as.character(cad$id_ovt),
    id_ovt = normalizar_id_ovt(cad$id_ovt),
    lat = purrr::map_dbl(lat_txt, ~ para_sul_oeste(ler_coordenada(.x, GRAU_LAT))),
    lon = purrr::map_dbl(lon_txt, ~ para_sul_oeste(ler_coordenada(.x, GRAU_LON))),
    lat_texto = lat_txt, lon_texto = lon_txt
  ) |>
    filter(!is.na(id_ovt), id_ovt != "") |>
    distinct(id_ovt, .keep_all = TRUE) |>
    validar_no_recife()

  list(
    leituras_2026 = atual, leituras_hist = hist, geo = geo,
    origem = list(fonte = "neon", servidor = url_sem_senha(url),
                  extraido_em = format(Sys.time(), "%Y-%m-%d %H:%M:%S"),
                  monitoramento = nrow(m), cadastro = nrow(cad),
                  coordenada_texto = length(extra) == 2),
    digital = tibble::tibble(
      arquivo = c("neon:monitoramento", "neon:cadastro"), tipo = "dado (Neon)",
      bytes = c(as.numeric(object.size(m)), as.numeric(object.size(cad))),
      sha256 = c(hash_tabela(m), hash_tabela(cad))
    )
  )
}
