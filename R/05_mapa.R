# 05_mapa.R -------------------------------------------------------------
# Camadas do mapa de cobertura (GeoJSON) e a pagina de demonstracao.
#
# Responde a pergunta do produto: onde ha muito ovo de Aedes e nenhuma EDL
# por perto? Ponto quente = armadilha no quartil mais alto do IDO no
# periodo. Prioridade = ponto quente descoberto (fora do raio de toda EDL e
# sem EDL oculta no bairro).

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
})

# Janela do mapa pela data de coleta (ver DECISOES item 7: o numero do
# ciclo nao delimita periodo). 90 dias ~ os tres ultimos meses de coleta.
JANELA_MAPA_DIAS <- 90

# Coordenada a mais disto do limite do municipio e erro de origem (ha
# armadilhas no mar, ao sul). A tolerancia cobre a linha de costa.
TOLERANCIA_LIMITE_M <- 100

# Template da pagina; o pipeline injeta os dados no lugar de /*DATA*/null.
TEMPLATE_MAPA <- file.path("web", "mapa_template.html")


#' Indices de cada armadilha na janela, com cobertura e prioridade.
armadilhas_no_periodo <- function(tidy, cobertura, raio_m = RAIO_PADRAO_M,
                                  excluir = character()) {
  fim <- max(tidy$dt_coleta, na.rm = TRUE)
  ini <- fim - (JANELA_MAPA_DIAS - 1)
  por_armadilha <- tidy |>
    filter(!is.na(dt_coleta), dt_coleta >= ini, dt_coleta <= fim) |>
    calcular_indices(id_ovt)

  arm <- cobertura |>
    filter(!id_ovt %in% excluir) |>
    inner_join(por_armadilha, by = "id_ovt")
  corte <- stats::quantile(arm$ido, 0.75, na.rm = TRUE, type = 7, names = FALSE)

  arm <- arm |>
    mutate(
      quente = !is.na(ido) & ido >= corte,
      prioridade = quente & dist_edl_m > raio_m & !edl_oculta_no_bairro
    )
  attr(arm, "janela") <- c(ini, fim)
  attr(arm, "corte") <- corte
  arm
}


#' Bairros ordenados pelo numero de pontos quentes descobertos.
prioridade_bairros <- function(arm, raio_m = RAIO_PADRAO_M) {
  arm |>
    group_by(bairro) |>
    summarise(
      ds = first(ds), armadilhas = n(),
      cobertas = sum(dist_edl_m <= raio_m),
      pontos_quentes_descobertos = sum(prioridade),
      ovos = sum(ovos), positivas = sum(positivas),
      edl_oculta_no_bairro = any(edl_oculta_no_bairro),
      .groups = "drop"
    ) |>
    mutate(
      ido = round(ovos / positivas, 1),
      pct_coberta = round(100 * cobertas / armadilhas)
    ) |>
    arrange(desc(pontos_quentes_descobertos), desc(ido)) |>
    mutate(posicao = row_number(), .before = 1)
}


#' Grava as camadas GeoJSON e a pagina do mapa.
gerar_mapa <- function(tidy, cobertura, pontos_edl, dir_saida,
                       raio_m = RAIO_PADRAO_M) {
  dir_mapa <- file.path(dir_saida, "mapa")
  dir.create(dir_mapa, showWarnings = FALSE, recursive = TRUE)

  ativa <- pontos_edl |> filter(status == "ativa")
  edl <- ativa |> filter(!is.na(lat))

  # Bairros: um shapefile por distrito, nomeado DSI ... DSVIII.
  pasta_ds <- localizar_pasta("^BASE Distritos")
  bairros <- map_dfr(
    sort(enc2utf8(list.files(pasta_ds, "^DS[IVX]+\\.shp$", full.names = TRUE)),
         method = "radix"),
    function(arq) {
      camada <- sf::st_transform(sf::st_read(arq, quiet = TRUE), 4326)
      sf::st_sf(
        bairro = str_to_upper(str_trim(camada$EBAIRRNOME)),
        ds = match(str_remove(tools::file_path_sans_ext(basename(arq)), "^DS"),
                   DS_ROMANO),
        geometry = sf::st_geometry(camada)
      )
    }
  )

  # O retangulo de validar_no_recife() deixa passar pontos no mar ao sul do
  # municipio. Aqui, com os poligonos, eles sao separados do mapa.
  utm <- 31985  # SIRGAS 2000 / UTM 25S, em metros
  limite <- sf::st_union(sf::st_make_valid(sf::st_transform(bairros, utm)))
  pts <- sf::st_as_sf(cobertura, coords = c("lon", "lat"), crs = 4326)
  longe <- as.numeric(sf::st_distance(sf::st_transform(pts, utm), limite)) > TOLERANCIA_LIMITE_M
  fora <- cobertura[longe, ]
  readr::write_csv(select(fora, id_ovt, ds, bairro, lat, lon),
                   file.path(dir_saida, "pendencias_ovt_fora_do_recife.csv"))

  arm <- armadilhas_no_periodo(tidy, cobertura, raio_m, excluir = fora$id_ovt)
  janela <- attr(arm, "janela")

  pontos_sf <- function(df) sf::st_as_sf(df, coords = c("lon", "lat"), crs = 4326, remove = FALSE)
  gravar <- function(obj, nome, casas) {
    arq <- file.path(dir_mapa, paste0(nome, ".geojson"))
    sf::st_write(obj, arq, driver = "GeoJSON", delete_dsn = TRUE, quiet = TRUE,
                 layer_options = paste0("COORDINATE_PRECISION=", casas))
    arq
  }
  arq_bairros <- gravar(bairros, "bairros", 5)
  gravar(pontos_sf(edl), "edl", 6)
  gravar(pontos_sf(arm), "ovt", 6)

  ranking <- prioridade_bairros(arm, raio_m)
  readr::write_csv(ranking, file.path(dir_mapa, "prioridade_bairros.csv"))

  meta <- list(
    raio_m = raio_m,
    janela = format(janela),
    corte_ido_quente = round(attr(arm, "corte"), 1),
    ovitrampas = nrow(arm),
    # so as armadilhas com coleta no periodo do mapa: as que existiram so
    # em 2024 e 2025 nao estariam no mapa de qualquer jeito
    ovt_sem_coord = n_distinct(tidy$id_ovt[is.na(tidy$lat) & !is.na(tidy$dt_coleta) &
                                             tidy$dt_coleta >= janela[1] & tidy$dt_coleta <= janela[2]]),
    ovt_fora_do_recife = nrow(fora),
    edl_locais = nrow(edl),
    edl_sem_coord = sum(is.na(ativa$lat)),
    pct_ovt_coberta = round(100 * mean(arm$dist_edl_m <= raio_m), 1),
    pontos_prioridade = sum(arm$prioridade)
  )

  # Linhas compactas para a pagina: o JSON fica ~40% menor que o GeoJSON.
  na_null <- function(x) if (length(x) == 0 || is.na(x)) NULL else x
  linhas_ovt <- pmap(arm, function(...) {
    a <- list(...)
    list(a$lat, a$lon, a$id_ovt, match(a$ds, DS_ROMANO), a$bairro,
         na_null(round(a$ido, 1)), na_null(round(a$ipo, 1)),
         a$examinadas, a$positivas, a$ovos, a$edl_oculta_no_bairro)
  })
  linhas_edl <- pmap(edl, function(...) {
    e <- list(...)
    list(e$lat, e$lon, e$id_edl, match(e$ds, DS_ROMANO), na_null(e$categoria),
         # posicao 7 fica vazia: o endereco nao vai para o app publicado,
         # mas o indice precisa ser preservado porque o JS le por posicao
         na_null(e$nome_pe), NULL, na_null(e$bairro), e$qt_edl,
         na_null(if (is.na(e$data_instalacao)) NA else format(e$data_instalacao)),
         na_null(e$data_precisao))
  })
  json <- paste0(
    '{"meta":', jsonlite::toJSON(meta, auto_unbox = TRUE),
    ',"bairros":', paste(readLines(arq_bairros, encoding = "UTF-8", warn = FALSE), collapse = ""),
    ',"ovt":', jsonlite::toJSON(linhas_ovt, auto_unbox = TRUE, null = "null", digits = NA),
    ',"edl":', jsonlite::toJSON(linhas_edl, auto_unbox = TRUE, null = "null", digits = NA),
    "}"
  )
  json <- gsub("</", "<\\/", json, fixed = TRUE)

  modelo <- paste(readLines(TEMPLATE_MAPA, encoding = "UTF-8", warn = FALSE), collapse = "\n")
  pagina <- sub("/*DATA*/null", json, modelo, fixed = TRUE)
  arq_pagina <- file.path(dir_mapa, "mapa_cobertura.html")
  writeLines(pagina, arq_pagina, useBytes = TRUE)

  list(meta = meta, ranking = ranking, pagina = arq_pagina, armadilhas = arm,
       # o mesmo bloco de dados, para o app (R/07_app.R) embutir sem recalcular
       json = substring(json, 2, nchar(json) - 1))
}
