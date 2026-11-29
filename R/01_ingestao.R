# 01_ingestao.R ---------------------------------------------------------
# Le as tres bases do MVP e devolve data frames em memoria, sem tratamento
# alem do necessario para a leitura ser correta.
#
#   F1  leituras de ovitrampa      -> ler_leituras()
#   F2  georreferenciamento        -> ler_georreferencia()
#   F3  pontos estrategicos e EDL  -> ler_pontos_edl()

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readxl)
  library(stringr)
  library(tidyr)
})

DIR_BRUTOS <- file.path("data", "raw")
# Pastas de antes de 20/11/2026: quem ainda tem dados/brutos continua rodando.
if (!dir.exists(DIR_BRUTOS) && dir.exists(file.path("dados", "brutos"))) {
  DIR_BRUTOS <- file.path("dados", "brutos")
  message("Usando a pasta antiga dados/brutos. O padrao agora e data/raw.")
}

# O readxl infere o tipo de cada coluna pelas primeiras 1.000 linhas. Em
# DT_ENVIO_DS a primeira celula preenchida e a linha 17.767: com o padrao,
# a coluna inteira vira logical e os 13.687 valores somem sem erro. Este
# limite alto desliga o atalho.
LINHAS_PARA_INFERIR_TIPO <- 1e5


#' Localiza uma pasta de data/raw pelo padrao do nome. Os nomes tem acento
#' ("ESTAÇÕES", "sanitários"), e alguns descompactadores trocam a grafia; o
#' padrao so usa letras sem acento.
localizar_pasta <- function(padrao) {
  achadas <- list.dirs(DIR_BRUTOS, recursive = FALSE, full.names = TRUE)
  achadas <- achadas[grepl(padrao, basename(achadas), ignore.case = TRUE)]
  if (length(achadas) == 0) return(file.path(DIR_BRUTOS, "(pasta nao encontrada)"))
  achadas[1]
}


#' Localiza um arquivo pelo padrao do nome.
#'
#' Os nomes originais da GEVACZ sao longos e tem acentos e espacos
#' irregulares, entao o pipeline procura por padrao em vez de depender da
#' grafia exata.
localizar <- function(padrao) {
  achados <- list.files(
    DIR_BRUTOS, pattern = padrao, ignore.case = TRUE, full.names = TRUE
  )
  if (length(achados) == 0) {
    stop(
      "Nenhum arquivo em ", DIR_BRUTOS, " casa com o padrao: ", padrao,
      "\nVeja data/raw/README.md para a lista esperada.",
      call. = FALSE
    )
  }
  if (length(achados) > 1) {
    warning(
      "Mais de um arquivo casa com '", padrao, "'. Usando: ",
      basename(achados[1]),
      "\nO acervo tem copias duplicadas com conteudo divergente ",
      "(anomalia A6 do dicionario).",
      call. = FALSE
    )
  }
  achados[1]
}


#' F1: leituras de ovitrampa.
#'
#' A aba chama-se "CICLO 1" mas contem os 12 ciclos de 2026. A segunda aba
#' esta vazia.
ler_leituras <- function() {
  caminho <- localizar("PLANILHA.*GERAL.*OVT.*\\.xlsx$")
  log_etapa("lendo leituras: ", basename(caminho))

  bruto <- read_excel(caminho, sheet = 1, .name_repair = "minimal",
                      guess_max = LINHAS_PARA_INFERIR_TIPO)

  # O cabecalho da coluna de observacao traz a legenda inteira junto, entao
  # ela e localizada pelo prefixo e nao pelo nome completo.
  idx_obs <- which(str_starts(names(bruto), "OBS"))[1]
  obs_bruta <- if (is.na(idx_obs)) {
    rep(NA_character_, nrow(bruto))
  } else {
    as.character(bruto[[idx_obs]])
  }

  tibble::tibble(
    ano         = as.integer(bruto[["Ano"]]),
    ciclo       = as.integer(bruto[["CICLOS"]]),
    ds          = str_trim(as.character(bruto[["DS"]])),
    bairro      = str_trim(as.character(bruto[["BAIRRO"]])),
    bairro_area = str_trim(as.character(bruto[["BAIRRO_AREA"]])),
    id_ovt_cru  = as.character(bruto[["ID_OVT"]]),
    id_ovt      = normalizar_id_ovt(bruto[["ID_OVT"]]),
    n_ovos      = suppressWarnings(as.numeric(bruto[["N_OVOS"]])),
    obs         = str_to_upper(str_trim(obs_bruta)),
    dt_coleta   = como_data(bruto[["DT_COLETA"]]),
    dt_leitura  = como_data(bruto[["DT_LEITURA"]]),
    dt_dig      = como_data(bruto[["DT_DIG"]]),
    dt_envio_ds = como_data(bruto[["DT_ENVIO_DS"]])
  ) |>
    mutate(obs = na_if(obs, "NA"))
}


#' F1b: leituras de 2024 e 2025, nas planilhas antigas.
#'
#' Ate 2025 cada distrito tinha a sua planilha .xls, numa pasta por ano
#' ("OVITRAMPAS 2024/Planilha OVT DS-I.xls"), com uma aba por bairro e os
#' ciclos lado a lado em colunas:
#'
#'            |        |        | CICLO 1 |        |     | CICLO 2 | ...
#'   BAIRRO   | AGENTE | QT | ID. OVT | DATA | NUMERO OVOS | OBS | DATA | ...
#'
#' A funcao acha o cabecalho pelo conteudo ("ID. OVT"), le cada bloco de
#' ciclo pela linha de cima e devolve uma linha por armadilha e ciclo, no
#' mesmo formato de ler_leituras(). Essas planilhas nao tem data de
#' digitacao nem de envio: as colunas ficam vazias e o atraso de digitacao
#' continua sendo medido so em 2026.
ler_leituras_historicas <- function() {
  arquivos <- enc2utf8(list.files(DIR_BRUTOS, pattern = "^Planilha OVT DS-[IVX]+\\.xls$",
                                  recursive = TRUE, full.names = TRUE, ignore.case = TRUE))
  arquivos <- arquivos[str_detect(dirname(arquivos), "OVITRAMPAS \\d{4}$")]
  if (length(arquivos) == 0) {
    warning("Nenhuma planilha de anos anteriores em data/raw/OVITRAMPAS <ano>/. ",
            "O pipeline segue so com 2026.", call. = FALSE)
    return(NULL)
  }

  map_dfr(sort(arquivos), function(arq) {
    ano <- as.integer(str_extract(basename(dirname(arq)), "\\d{4}"))
    ds  <- str_match(str_to_upper(basename(arq)), "DS-([IVX]+)")[, 2]
    map_dfr(excel_sheets(arq), function(aba) {
      bruto <- suppressMessages(read_excel(arq, sheet = aba, col_names = FALSE,
                                           col_types = "text", .name_repair = "minimal"))
      if (nrow(bruto) < 3) return(NULL)
      m <- as.matrix(bruto)
      hdr <- which(apply(m, 1, function(r) any(str_detect(r, "^ID\\.? ?OVT"), na.rm = TRUE)))[1]
      if (is.na(hdr) || hdr < 2) return(NULL)

      cab <- str_to_upper(str_squish(m[hdr, ]))
      col_id <- which(str_detect(cab, "^ID\\.? ?OVT"))[1]
      inicio <- which(str_detect(str_to_upper(m[hdr - 1, ]), "CICLO\\s*\\d+"))
      # Bloco de ciclo: DATA, NUMERO OVOS, OBS. Em Sitio dos Pintos e Brasilia
      # Teimosa o cabecalho de um ciclo esta incompleto (DATA ou NUMERO OVOS
      # em branco), mas os dados estao la: o bloco vale se a primeira coluna
      # diz DATA ou esta em branco.
      inicio <- inicio[inicio + 2 <= ncol(m)]
      inicio <- inicio[is.na(cab[inicio]) | str_detect(cab[inicio], "DATA") %in% TRUE]
      if (length(inicio) == 0) return(NULL)
      ciclo <- as.integer(str_extract(m[hdr - 1, inicio], "\\d+"))

      corpo <- m[-(1:hdr), , drop = FALSE]
      # O DS-II grava o codigo com barra ("ROS/2001"); em 2026 ele e ROS2001.
      id_cru <- str_squish(corpo[, col_id])
      id <- str_squish(str_remove_all(id_cru, "[/-]"))
      # Rodape (totais, legenda) nao tem identificador de armadilha.
      manter <- !is.na(id) & str_detect(id, "^[A-Za-z]+\\s*\\d+$")
      corpo <- corpo[manter, , drop = FALSE]; id <- id[manter]; id_cru <- id_cru[manter]
      if (nrow(corpo) == 0) return(NULL)
      bairro <- na.omit(str_squish(corpo[, 1]))[1]
      if (is.na(bairro)) bairro <- str_squish(aba)

      map_dfr(seq_along(inicio), function(k) {
        j <- inicio[k]
        tibble::tibble(
          ano = ano, ciclo = ciclo[k], ds = ds,
          bairro = str_to_upper(bairro), bairro_area = str_to_upper(str_squish(aba)),
          id_ovt_cru = id_cru,
          id_ovt = normalizar_id_ovt(id),
          n_ovos = suppressWarnings(as.numeric(corpo[, j + 1])),
          obs = na_if(str_to_upper(str_squish(corpo[, j + 2])), ""),
          dt_coleta = como_data(corpo[, j]),
          dt_leitura = as.Date(NA), dt_dig = as.Date(NA), dt_envio_ds = as.Date(NA),
          fonte = paste0(basename(dirname(arq)), "/", basename(arq), " [", aba, "]")
        )
      }) |>
        filter(!is.na(n_ovos) | !is.na(obs) | !is.na(dt_coleta))
    })
  }) |>
    limpar_obs_historica() |>
    corrigir_ano_coleta() |>
    remover_duplicadas()
}


# Contagens reais vao ate uns 4.700 ovos por palheta.
LIMITE_OVOS <- 10000

#' Contagem de ovos que e erro de digitacao vira vazia.
#'
#' Dois padroes aparecem nas planilhas: uma data do Excel digitada na coluna
#' de ovos (45533 ovos) e o numero do proprio codigo da armadilha (EM4012
#' com 4.012 ovos). A contagem original fica em n_ovos_original e a regra em
#' regra_ovos, para a auditoria.
limpar_contagens <- function(l) {
  num_id <- suppressWarnings(as.numeric(str_extract(l$id_ovt, "\\d+$")))
  l$n_ovos_original <- l$n_ovos
  l$regra_ovos <- case_when(
    is.na(l$n_ovos)                          ~ NA_character_,
    l$n_ovos > LIMITE_OVOS                   ~ "descartada: acima de 10.000 (data do Excel?)",
    !is.na(num_id) & l$n_ovos == num_id      ~ "descartada: igual ao codigo da armadilha",
    TRUE                                     ~ NA_character_
  )
  l$n_ovos[!is.na(l$regra_ovos)] <- NA_real_
  l
}


#' A mesma armadilha no mesmo ciclo aparece em duas abas em 14 casos. Fica a
#' linha que tem contagem de ovos; se as duas tem, a primeira.
remover_duplicadas <- function(h) {
  n0 <- nrow(h)
  h <- h |>
    arrange(is.na(n_ovos)) |>
    distinct(ano, ciclo, id_ovt, .keep_all = TRUE) |>
    arrange(ano, ds, ciclo, id_ovt)
  attr(h, "duplicadas_removidas") <- n0 - nrow(h)
  h
}


#' O campo OBS das planilhas antigas so deveria ter os codigos da legenda
#' (F, E, R, D, REC). Ha tambem lixo de digitacao: numeros, seriais de data
#' e pontuacao (".REC", "+"). O que nao e codigo vira vazio.
limpar_obs_historica <- function(h) {
  cod <- str_remove_all(h$obs, "[^A-Z]")
  h$obs <- if_else(cod %in% c("F", "E", "R", "D", "REC"), cod, NA_character_)
  h
}


# Os ciclos sao quinzenais e seguem em ordem: o ciclo 1 cai em janeiro e o
# 24 no comeco de janeiro do ano seguinte.
DIA_CICLO_1 <- "01-15"
DIAS_POR_CICLO <- 15.2
TOLERANCIA_CICLO_D <- 60

#' Corrige o ano digitado errado na data de coleta das planilhas antigas.
#'
#' Nos ultimos ciclos de 2024 e 2025 o ano foi digitado adiantado: 3.859
#' coletas do fim de 2024 aparecem como dezembro de 2025, e 7 mil do fim de
#' 2025 como novembro e dezembro de 2026, no futuro. A regra:
#'   1. a data esperada do ciclo e 15/jan do ano + 15,2 dias por ciclo;
#'   2. entre o ano digitado e os anos vizinhos, fica o que deixa a data
#'      mais perto da esperada;
#'   3. se nem assim a data fica a ate 60 dias da esperada, ela e descartada.
#' Dia e mes nunca sao alterados. A coluna regra_data diz o que foi feito e
#' alimenta a tabela de auditoria.
corrigir_ano_coleta <- function(h) {
  esperada <- as.Date(paste0(h$ano, "-", DIA_CICLO_1)) + round((h$ciclo - 1) * DIAS_POR_CICLO)
  original <- h$dt_coleta
  trocar_ano <- function(d, a) {
    md <- format(d, "%m-%d")
    md[md == "02-29"] <- "02-28"
    as.Date(paste0(a, "-", md), format = "%Y-%m-%d")  # NA continua NA
  }
  cand <- lapply(c(-1, 0, 1), function(k) trocar_ano(original, h$ano + k))
  dist <- sapply(cand, function(d) abs(as.numeric(d - esperada)))
  dist <- matrix(dist, ncol = 3)
  dist[is.na(dist)] <- Inf
  melhor <- max.col(-dist, ties.method = "first")
  corrigida <- as.Date(ifelse(melhor == 1, cand[[1]], ifelse(melhor == 2, cand[[2]], cand[[3]])))
  d_orig <- abs(as.numeric(original - esperada))
  d_corr <- dist[cbind(seq_len(nrow(dist)), melhor)]

  h$dt_coleta_original <- original
  h$regra_data <- case_when(
    is.na(original)                     ~ "sem data",
    d_orig <= TOLERANCIA_CICLO_D        ~ "original",
    d_corr <= TOLERANCIA_CICLO_D        ~ "ano corrigido pelo ciclo",
    TRUE                                ~ "descartada: longe do ciclo"
  )
  h$dt_coleta <- case_when(
    h$regra_data == "original" ~ original,
    h$regra_data == "ano corrigido pelo ciclo" ~ corrigida,
    TRUE ~ as.Date(NA)
  )
  h
}


#' F2: coordenada de cada ovitrampa, uma aba por distrito.
#'
#' O cabecalho esta na linha 2 em todas as abas, mas a busca e feita por
#' conteudo para o pipeline nao quebrar se isso mudar. As coordenadas usam
#' os mesmos formatos sujos do cadastro de EDL.
ler_georreferencia <- function() {
  caminho <- localizar("GEORREFERENCIAMENTO.*OVT.*\\.xlsx$")
  log_etapa("lendo georreferenciamento: ", basename(caminho))

  abas <- excel_sheets(caminho)

  map_dfr(abas, function(aba) {
    linha_hdr <- achar_cabecalho(
      caminho, aba, c("ID OVT", "LATITUDE", "LONGITUDE"), minimo = 2
    )
    if (is.na(linha_hdr)) return(NULL)

    tabela <- suppressMessages(
      read_excel(caminho, sheet = aba, skip = linha_hdr - 1,
                 .name_repair = "minimal",
                 guess_max = LINHAS_PARA_INFERIR_TIPO)
    )
    names(tabela) <- str_to_upper(str_trim(names(tabela)))
    if (!all(c("ID OVT", "LATITUDE", "LONGITUDE") %in% names(tabela))) {
      return(NULL)
    }

    tabela |>
      filter(!is.na(.data[["ID OVT"]])) |>
      transmute(
        # O identificador cru e guardado para que o diagnostico possa
        # medir quanto a normalizacao da chave recupera.
        id_ovt_cru = as.character(.data[["ID OVT"]]),
        id_ovt = normalizar_id_ovt(.data[["ID OVT"]]),
        lat = map_dbl(LATITUDE,  ~ para_sul_oeste(ler_coordenada(.x, GRAU_LAT))),
        lon = map_dbl(LONGITUDE, ~ para_sul_oeste(ler_coordenada(.x, GRAU_LON))),
        # o texto original fica para a tabela de auditoria de coordenadas
        lat_texto = as.character(LATITUDE),
        lon_texto = as.character(LONGITUDE)
      )
  }) |>
    distinct(id_ovt, .keep_all = TRUE) |>
    validar_no_recife()
}


#' F3: cadastro de estacoes disseminadoras (EDL), um local por linha.
#'
#' Uma aba por distrito. Cada aba tem secoes ("EDL - PONTOS ESTRATEGICOS",
#' "EDL - OUTROS EQUIPAMENTOS", unidades de saude), uma linha TOTAL e, abaixo
#' dela, estacoes ja retiradas. Um local pode ter varias EDLs: o peso e o
#' valor de QUANT. DE EDL REAL.
#'
#' A linha so entra se tiver quantidade de EDL e nome ou logradouro. Ela NAO
#' depende da coluna No: as secoes de unidade de saude do DS 5 e parte do
#' DS 1 e do DS 8 nao sao numeradas, e filtrar por ela perdia 157 EDLs.
#' Ver DECISOES-DE-LIMPEZA.md, item 14.
ler_pontos_edl <- function() {
  caminho <- localizar("TOTAL.*EDL.*POR.*DS.*\\.xlsx$")
  log_etapa("lendo cadastro de EDL: ", basename(caminho))

  abas <- excel_sheets(caminho)

  pontos <- map_dfr(seq_along(DS_ROMANO), function(i) {
    aba <- abas[str_trim(abas) == paste0("DS ", i, " - TOTAL")]
    if (length(aba) == 0) return(NULL)
    aba <- aba[1]

    linha_hdr <- achar_cabecalho(
      caminho, aba,
      c("TIPO PE", "LOGRADOURO", "BAIRRO", "COORDENADA"), minimo = 3
    )
    if (is.na(linha_hdr)) return(NULL)

    # Tudo como texto: as colunas misturam numero, data e anotacao livre, e
    # a inferencia de tipo descartaria parte delas.
    bruto <- suppressMessages(
      read_excel(caminho, sheet = aba, col_names = FALSE, col_types = "text",
                 .name_repair = "minimal")
    )
    hdr <- str_to_upper(coalesce(unlist(bruto[linha_hdr, ]), ""))
    coluna <- function(padrao) which(str_detect(hdr, padrao))[1]
    c_tipo <- coluna("TIPO PE"); c_nome <- coluna("FANTASIA")
    c_logr <- coluna("LOGRADOURO"); c_bairro <- coluna("BAIRRO")
    c_coord <- coluna("COORDENADA"); c_real <- coluna("EDL REAL")

    categoria <- NA_character_
    depois_total <- FALSE
    linhas <- list()
    for (k in seq(linha_hdr + 1, nrow(bruto))) {
      v <- unlist(bruto[k, ], use.names = FALSE)
      if (!is.na(v[1]) && str_detect(str_to_upper(v[1]), "^EDL")) {
        categoria <- str_to_title(str_trim(str_split_fixed(v[1], "-", 2)[, 2]))
        next
      }
      if (any(str_to_upper(str_trim(v)) == "TOTAL", na.rm = TRUE)) {
        depois_total <- TRUE   # abaixo do TOTAL ficam as estacoes retiradas
        next
      }
      qt <- suppressWarnings(as.numeric(v[c_real]))
      if (is.na(qt) || (is.na(v[c_nome]) && is.na(v[c_logr]))) next

      par <- ler_par_coord_flex(v[c_coord], v[c_coord + 1])
      anotacoes <- if (c_real < length(v)) v[(c_real + 1):length(v)] else character()
      inst <- ler_data_instalacao(anotacoes)

      linhas[[length(linhas) + 1]] <- tibble::tibble(
        ds = DS_ROMANO[i], categoria = categoria,
        tipo_pe = str_to_upper(str_trim(v[c_tipo])),
        nome_pe = str_trim(v[c_nome]), logradouro = str_trim(v[c_logr]),
        bairro = str_to_upper(str_trim(v[c_bairro])),
        qt_edl = qt, lat = par$lat, lon = par$lon,
        data_instalacao = inst$data, data_precisao = inst$precisao,
        status = if (depois_total) "retirada" else "ativa",
        anotacao_original = paste(na.omit(anotacoes), collapse = " | ")
      )
    }
    bind_rows(linhas) |>
      mutate(id_edl = sprintf("DS%d-%03d", i, row_number()), .before = 1)
  }) |>
    validar_no_recife() |>
    mutate(coord_fonte = if_else(is.na(lat), NA_character_, "planilha"),
           match_score = NA_real_)

  # Data no futuro e erro de digitacao (dia e mes trocados, provavelmente):
  # fica no cadastro, marcada, para a GEVACZ corrigir.
  futura <- !is.na(pontos$data_instalacao) & pontos$data_instalacao > Sys.Date()
  pontos$data_precisao[futura] <- "suspeita (data futura)"

  completar_coord_shapefile(pontos)
}


#' Pontos dos shapefiles de EDL, em graus decimais.
#'
#' A projecao vem do .prj de cada arquivo (SIRGAS / UTM 25S). `texto` junta
#' os campos descritivos; `texto_nome` so o nome do local. O DS 8 nao tem
#' campo de nome: nele o nome fica embutido no tipo e no endereco.
ler_shapefile_edl <- function() {
  pasta <- localizar_pasta("^ESTA.*DISSEMINADORAS")
  if (!dir.exists(pasta)) {
    warning("Pasta de shapefiles de EDL nao encontrada: ", pasta,
            ". Coordenadas ausentes nao serao completadas.", call. = FALSE)
    return(NULL)
  }
  arquivos <- sort(enc2utf8(list.files(pasta, pattern = "\\.shp$", recursive = TRUE,
                              full.names = TRUE)), method = "radix")

  map_dfr(arquivos, function(arq) {
    camada <- sf::st_read(arq, quiet = TRUE)
    xy <- sf::st_coordinates(sf::st_transform(camada, 4326))
    atrib <- sf::st_drop_geometry(camada)
    campos <- names(atrib)
    descr <- campos[!str_to_upper(campos) %in% c("ID", "AREA", "PE_OU_PA")]
    de_nome <- campos[str_detect(str_to_upper(campos), "^(NOME|PONTO)")]
    if (length(de_nome) == 0) {
      de_nome <- campos[str_detect(str_to_upper(campos), "^(TIPO|ENDERE)")]
    }
    juntar <- function(cols) {
      apply(atrib[, cols, drop = FALSE], 1, function(r) {
        r <- str_trim(as.character(r)); paste(r[!is.na(r) & r != ""], collapse = " ")
      })
    }
    tibble::tibble(
      ds = DS_ROMANO[as.integer(str_extract(basename(dirname(arq)), "\\d"))],
      ordem = sprintf("%s/%s#%04d", basename(dirname(arq)), basename(arq),
                      seq_len(nrow(atrib)) - 1),
      lat = round(xy[, "Y"], 6), lon = round(xy[, "X"], 6),
      texto = juntar(descr), texto_nome = juntar(de_nome)
    )
  })
}


#' Completa a coordenada ausente com o ponto do shapefile do mesmo distrito.
#'
#' Duas passadas, sempre com cada ponto do shapefile usado no maximo uma vez:
#'
#' 1. Nota = fracao das palavras do nome e do logradouro do cadastro que
#'    aparecem no ponto. Exige nota >= 0,6, pelo menos duas palavras em
#'    comum e, se o local tem nome, uma palavra do nome no campo de nome do
#'    ponto (sem isso, dois locais da mesma avenida se confundem). Os pares
#'    sao atribuidos da maior nota para a menor.
#' 2. Para o que sobrou: todas as palavras do nome (duas ou mais) contidas
#'    no nome de um unico ponto ainda livre.
#'
#' A mesma regra esta em referencia/python/constroi_base.py; os 151
#' casamentos da primeira versao foram conferidos a mao.
completar_coord_shapefile <- function(pontos, nota_minima = 0.6) {
  shp <- ler_shapefile_edl()
  if (is.null(shp) || nrow(shp) == 0) return(pontos)

  shp$pal <- lapply(shp$texto, palavras)
  shp$pal_nome <- lapply(shp$texto_nome, palavras)
  alvo <- which(is.na(pontos$lat) & pontos$status == "ativa")

  pares <- list()
  for (i in alvo) {
    chave <- palavras(paste(coalesce(pontos$nome_pe[i], ""),
                            coalesce(pontos$logradouro[i], "")))
    do_nome <- palavras(pontos$nome_pe[i])
    if (length(chave) == 0) next
    for (j in which(shp$ds == pontos$ds[i])) {
      comum <- length(intersect(chave, shp$pal[[j]]))
      nota <- comum / length(chave)
      nome_ok <- length(do_nome) == 0 ||
        length(intersect(do_nome, shp$pal_nome[[j]])) > 0
      if (nota >= nota_minima && comum >= 2 && nome_ok) {
        pares[[length(pares) + 1]] <- tibble::tibble(
          i = i, j = j, nota = nota, id = pontos$id_edl[i], ordem = shp$ordem[j]
        )
      }
    }
  }
  pares <- bind_rows(pares)

  usado_i <- integer(); usado_j <- integer()
  if (nrow(pares) > 0) {
    pares <- pares[order(-pares$nota, pares$id, pares$ordem, method = "radix"), ]
    for (r in seq_len(nrow(pares))) {
      if (pares$i[r] %in% usado_i || pares$j[r] %in% usado_j) next
      usado_i <- c(usado_i, pares$i[r]); usado_j <- c(usado_j, pares$j[r])
      pontos[pares$i[r], c("lat", "lon")] <- shp[pares$j[r], c("lat", "lon")]
      pontos$coord_fonte[pares$i[r]] <- "shapefile"
      pontos$match_score[pares$i[r]] <- round(pares$nota[r], 2)
    }
  }

  for (i in setdiff(alvo, usado_i)) {
    nome <- palavras(pontos$nome_pe[i])
    if (length(nome) < 2) next
    livres <- setdiff(which(shp$ds == pontos$ds[i]), usado_j)
    cabe <- livres[vapply(livres, function(j) all(nome %in% shp$pal_nome[[j]]), logical(1))]
    if (length(cabe) == 1) {
      usado_j <- c(usado_j, cabe)
      pontos[i, c("lat", "lon")] <- shp[cabe, c("lat", "lon")]
      pontos$coord_fonte[i] <- "shapefile"
      pontos$match_score[i] <- 1
    }
  }
  pontos
}
