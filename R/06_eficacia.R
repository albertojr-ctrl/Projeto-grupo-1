# 06_eficacia.R ---------------------------------------------------------
# As EDLs funcionaram? Diferenca-em-diferencas com coortes por data de
# instalacao.
#
# Para cada data de instalacao d:
#   tratadas = armadilhas cuja EDL mais antiga no raio foi instalada em d
#   controle = armadilhas sem nenhuma EDL no raio (nem EDL oculta no bairro)
#   antes    = coletas em [d - JANELA_ANTES_D, d - 1]
#   depois   = coletas em [d + DEFASAGEM_D, d + DEFASAGEM_D + JANELA_DEPOIS_D - 1]
#
#   efeito = (IDO tratadas depois / IDO tratadas antes)
#          / (IDO controle depois / IDO controle antes) - 1
#
# Dividir pela variacao do controle desconta a sazonalidade, que no Recife
# move o IDO mais do que qualquer intervencao (DECISOES item 22).

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(tidyr)
})

JANELA_ANTES_D  <- 42   # seis semanas antes da instalacao
DEFASAGEM_D     <- 28   # o piriproxifeno age sobre a emergencia do adulto:
                        # menos ovos so aparecem uma geracao depois
JANELA_DEPOIS_D <- 42
N_BOOTSTRAP     <- 1000
SEMENTE         <- 20261201
RAIOS_SENSIBILIDADE <- c(250, 350, 500)


#' Grupo de cada armadilha (tratada, controle ou fora) e data da primeira EDL.
#'
#' Uma armadilha com qualquer EDL sem data no raio fica fora: nao da para
#' saber quando o efeito comecaria. Uma armadilha sem EDL no raio, mas em
#' bairro com EDL sem coordenada, tambem fica fora do controle.
grupos_eficacia <- function(cobertura, pontos_edl, raio_m = RAIO_PADRAO_M) {
  edl <- pontos_edl |>
    filter(status == "ativa", !is.na(lat), qt_edl > 0)
  arm <- cobertura |> filter(!is.na(lat))

  vizinhas <- map2(arm$lat, arm$lon, function(la, lo) {
    which(distancia_m(la, lo, edl$lat, edl$lon) <= raio_m)
  })
  arm |>
    mutate(
      n_edl_raio = lengths(vizinhas),
      tem_edl_sem_data = map_lgl(vizinhas, ~ any(is.na(edl$data_instalacao[.x]))),
      primeira_instalacao = as.Date(map_dbl(vizinhas, function(v) {
        d <- edl$data_instalacao[v]
        if (length(d) == 0 || any(is.na(d))) NA_real_ else as.numeric(min(d))
      }), origin = "1970-01-01"),
      grupo = case_when(
        n_edl_raio == 0 & !edl_oculta_no_bairro          ~ "controle",
        n_edl_raio > 0 & !tem_edl_sem_data               ~ "tratada",
        TRUE                                             ~ "fora"
      )
    ) |>
    select(id_ovt, ds, bairro, lat, lon, n_edl_raio, tem_edl_sem_data,
           primeira_instalacao, grupo)
}


#' Soma de ovos, positivas e examinadas por armadilha, coorte e janela.
somas_por_coorte <- function(tidy, grupos) {
  inicio <- min(tidy$dt_coleta, na.rm = TRUE)
  fim    <- max(tidy$dt_coleta, na.rm = TRUE)

  # So entra a coorte com as duas janelas inteiras dentro da base.
  coortes <- grupos |>
    filter(grupo == "tratada") |>
    distinct(data = primeira_instalacao) |>
    filter(data - JANELA_ANTES_D >= inicio,
           data + DEFASAGEM_D + JANELA_DEPOIS_D - 1 <= fim) |>
    arrange(data) |>
    pull(data)

  # So leitura com contagem de ovos: sem ela a armadilha nao entra no IDO e
  # nao deve contar como armadilha tratada ou de controle da coorte.
  leituras <- tidy |>
    filter(!is.na(dt_coleta), examinada) |>
    inner_join(select(grupos, id_ovt, grupo, primeira_instalacao), by = "id_ovt") |>
    filter(grupo != "fora")

  map_dfr(coortes, function(d) {
    leituras |>
      filter(grupo == "controle" | primeira_instalacao == d) |>
      mutate(janela = case_when(
        dt_coleta >= d - JANELA_ANTES_D & dt_coleta <= d - 1 ~ "antes",
        dt_coleta >= d + DEFASAGEM_D &
          dt_coleta <= d + DEFASAGEM_D + JANELA_DEPOIS_D - 1 ~ "depois",
        TRUE ~ NA_character_
      )) |>
      filter(!is.na(janela)) |>
      group_by(coorte = d, id_ovt, grupo, janela) |>
      summarise(ovos = sum(n_ovos, na.rm = TRUE),
                positivas = sum(positiva, na.rm = TRUE),
                examinadas = sum(examinada, na.rm = TRUE),
                .groups = "drop")
  }) |>
    # Sem armadilha positiva numa das quatro celulas (tratada/controle x
    # antes/depois) o IDO dessa celula nao existe e a coorte nao tem efeito.
    group_by(coorte) |>
    filter(n_distinct(paste(grupo, janela)[positivas > 0]) == 4) |>
    ungroup()
}


#' Efeito por coorte a partir das somas por armadilha.
efeito_por_coorte <- function(somas) {
  somas |>
    group_by(coorte, grupo, janela) |>
    summarise(armadilhas = n_distinct(id_ovt), ovos = sum(ovos),
              positivas = sum(positivas), examinadas = sum(examinadas),
              .groups = "drop") |>
    mutate(ido = ovos / positivas, ipo = 100 * positivas / examinadas) |>
    pivot_wider(id_cols = coorte, names_from = c(grupo, janela),
                values_from = c(armadilhas, ido, ipo)) |>
    mutate(
      armadilhas_tratadas = pmax(armadilhas_tratada_antes, armadilhas_tratada_depois),
      variacao_tratadas = ido_tratada_depois / ido_tratada_antes - 1,
      variacao_controle = ido_controle_depois / ido_controle_antes - 1,
      efeito_ido = (ido_tratada_depois / ido_tratada_antes) /
        (ido_controle_depois / ido_controle_antes) - 1,
      efeito_ipo_pp = (ipo_tratada_depois - ipo_tratada_antes) -
        (ipo_controle_depois - ipo_controle_antes)
    )
}


#' Efeito geral: media das coortes ponderada pelo numero de armadilhas
#' tratadas, sobre o log da razao (simetrico para quedas e altas).
efeito_geral <- function(coortes) {
  w <- coortes$armadilhas_tratadas
  exp(sum(w * log1p(coortes$efeito_ido)) / sum(w)) - 1
}


#' Intervalo de 95% por bootstrap das armadilhas.
#'
#' Reamostra armadilhas tratadas (dentro de cada coorte) e armadilhas de
#' controle, com reposicao, e recalcula o efeito geral. A unidade e a
#' armadilha, nao a leitura, porque leituras da mesma armadilha nao sao
#' independentes.
bootstrap_eficacia <- function(somas, n = N_BOOTSTRAP, semente = SEMENTE) {
  set.seed(semente)
  por_arm <- somas |>
    pivot_wider(id_cols = c(coorte, id_ovt, grupo), names_from = janela,
                values_from = c(ovos, positivas), values_fill = 0)
  controle_ids <- unique(por_arm$id_ovt[por_arm$grupo == "controle"])

  replicate(n, {
    ctrl <- sample(controle_ids, replace = TRUE)
    amostra <- por_arm |>
      group_by(coorte) |>
      group_modify(function(df, ...) {
        trat <- df[df$grupo == "tratada", ]
        trat <- trat[sample(nrow(trat), replace = TRUE), ]
        ctl <- df[match(ctrl, df$id_ovt), ]
        ctl <- ctl[!is.na(ctl$id_ovt), ]
        tibble::tibble(
          armadilhas_tratadas = nrow(trat),
          efeito_ido = (sum(trat$ovos_depois) / sum(trat$positivas_depois)) /
            (sum(trat$ovos_antes) / sum(trat$positivas_antes)) /
            ((sum(ctl$ovos_depois) / sum(ctl$positivas_depois)) /
               (sum(ctl$ovos_antes) / sum(ctl$positivas_antes))) - 1
        )
      }) |>
      ungroup()
    efeito_geral(amostra)
  })
}


#' Executa a analise de eficacia e grava os resultados.
analisar_eficacia <- function(tidy, cobertura, pontos_edl, dir_saida,
                              raio_m = RAIO_PADRAO_M) {
  grupos <- grupos_eficacia(cobertura, pontos_edl, raio_m)
  somas  <- somas_por_coorte(tidy, grupos)
  coortes <- efeito_por_coorte(somas)

  geral <- efeito_geral(coortes)
  boot  <- bootstrap_eficacia(somas)
  ic    <- stats::quantile(boot, c(0.025, 0.975), names = FALSE, na.rm = TRUE)

  resumo <- tibble::tibble(
    raio_m = raio_m,
    janela_antes_d = JANELA_ANTES_D, defasagem_d = DEFASAGEM_D,
    janela_depois_d = JANELA_DEPOIS_D,
    n_coortes = nrow(coortes),
    armadilhas_tratadas = sum(coortes$armadilhas_tratadas),
    armadilhas_controle = sum(grupos$grupo == "controle"),
    armadilhas_fora = sum(grupos$grupo == "fora"),
    efeito_ido = geral, ic95_inf = ic[1], ic95_sup = ic[2],
    conclusao = case_when(
      ic[2] < 0 ~ "queda do IDO atribuivel as EDLs",
      ic[1] > 0 ~ "alta do IDO apesar das EDLs",
      TRUE      ~ "inconclusivo: o intervalo inclui zero"
    )
  )

  # Sensibilidade ao raio: se o efeito e da EDL, deve ser mais forte perto
  # dela. O resultado principal nao e apresentado sem esta tabela.
  sensibilidade <- map_dfr(RAIOS_SENSIBILIDADE, function(r) {
    g <- grupos_eficacia(cobertura, pontos_edl, r)
    s <- somas_por_coorte(tidy, g)
    c <- efeito_por_coorte(s)
    b <- bootstrap_eficacia(s, n = N_BOOTSTRAP)
    tibble::tibble(
      raio_m = r, armadilhas_tratadas = sum(c$armadilhas_tratadas),
      armadilhas_controle = sum(g$grupo == "controle"),
      efeito_ido = efeito_geral(c),
      ic95_inf = stats::quantile(b, 0.025, names = FALSE, na.rm = TRUE),
      ic95_sup = stats::quantile(b, 0.975, names = FALSE, na.rm = TRUE)
    )
  })
  resumo$efeito_cresce_perto_da_edl <- with(
    sensibilidade[order(sensibilidade$raio_m), ],
    all(diff(efeito_ido) >= 0)  # raio menor -> efeito mais negativo
  )

  readr::write_csv(sensibilidade, file.path(dir_saida, "eficacia_sensibilidade.csv"))
  readr::write_csv(grupos, file.path(dir_saida, "eficacia_grupos.csv"))
  readr::write_csv(coortes, file.path(dir_saida, "eficacia_coortes.csv"))
  readr::write_csv(resumo, file.path(dir_saida, "eficacia_resumo.csv"))
  list(grupos = grupos, coortes = coortes, resumo = resumo,
       sensibilidade = sensibilidade)
}
