# 09_bi.R ---------------------------------------------------------------
# Modelo estrela para o dashboard de BI (Power BI), gerado a cada execucao.
#
#   fato_leituras    uma linha por armadilha, ano e ciclo (o grao da base tidy)
#   dim_calendario   um dia por linha, de 01/01 do primeiro ano a 31/12 do ultimo;
#                    deve ser MARCADA como tabela de datas no Power BI
#   dim_armadilha    uma linha por armadilha: bairro, distrito, coordenada e cobertura
#   dim_distrito     os oito distritos sanitarios
#   dim_edl          uma linha por local de EDL: quantidade, data de instalacao, status
#   pontos_mapa      ovitrampas da janela do mapa (faixa do IDO) e EDLs ativas, para o
#                    mapa do Power BI; ds -> dim_distrito
#   eficacia_coortes      uma linha por data de instalacao (coorte do DiD), sem relacao
#   eficacia_sensibilidade uma linha por raio testado, sem relacao
#   diag_itens       um numero do diagnostico desta execucao por linha, sem relacao
#   diag_verificacoes uma verificacao automatica por linha, sem relacao
#
# Relacoes (todas um-para-muitos, filtro num sentido so):
#   dim_calendario[data]  1 -> * fato_leituras[data_coleta]
#   dim_armadilha[id_ovt] 1 -> * fato_leituras[id_ovt]
#   dim_distrito[ds]      1 -> * dim_armadilha[ds]
#   dim_distrito[ds]      1 -> * dim_edl[ds]
#   dim_calendario[data]  1 -> * dim_edl[data_instalacao]   (relacao INATIVA, usada
#                                                            so com USERELATIONSHIP)
#
# As medidas estao em bi/medidas.dax; o passo a passo em bi/GUIA-POWERBI.md.

suppressPackageStartupMessages({
  library(dplyr)
})

DIR_BI <- file.path("data", "processed", "bi")

MESES_PT <- c("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
              "agosto", "setembro", "outubro", "novembro", "dezembro")

# As faixas de ovos e de distancia estao em R/utils.R: o app corta nas mesmas.

gerar_modelo_bi <- function(tidy, cobertura, pontos_edl, eficacia = NULL,
                            diag = NULL) {
  dir.create(DIR_BI, showWarnings = FALSE, recursive = TRUE)

  fato <- tidy |>
    filter(!is.na(dt_coleta)) |>
    transmute(id_ovt, data_coleta = dt_coleta, ano, ciclo, ds,
              n_ovos, examinada = as.integer(examinada), positiva = as.integer(positiva %in% TRUE),
              ovos_positiva = if_else(positiva %in% TRUE, n_ovos, 0),
              dias_ate_digitacao = as.numeric(dt_dig - dt_coleta)) |>
    # faixa de ovos da palheta positiva (distribuicao do notebook, grafico 5)
    mutate(faixa_ovos_ordem = if_else(positiva == 1L,
                                      as.integer(cut(n_ovos, FAIXAS_OVOS, right = TRUE)), NA_integer_),
           faixa_ovos = ROTULOS_OVOS[faixa_ovos_ordem])

  anos <- range(as.integer(format(fato$data_coleta, "%Y")))
  dias <- seq(as.Date(paste0(anos[1], "-01-01")), as.Date(paste0(anos[2], "-12-31")), by = "day")
  cal <- tibble::tibble(
    data = dias,
    ano = as.integer(format(dias, "%Y")),
    mes = as.integer(format(dias, "%m")),
    nome_mes = MESES_PT[as.integer(format(dias, "%m"))],
    mes_abrev = substr(MESES_PT[as.integer(format(dias, "%m"))], 1, 3),
    ano_mes = format(dias, "%Y-%m"),
    trimestre = paste0("T", (as.integer(format(dias, "%m")) - 1) %/% 3 + 1),
    semestre = if_else(as.integer(format(dias, "%m")) <= 6, "1º semestre", "2º semestre"),
    dia_do_ano = as.integer(format(dias, "%j")),
    # ciclo aproximado pelo calendario (15 dias); o ciclo oficial fica no fato
    ciclo_aprox = pmin(24L, (as.integer(format(dias, "%j")) - 1L) %/% 15L + 1L),
    # mesma janela do mapa do app (05_mapa.R): os ultimos 90 dias de coleta. A
    # pagina de cobertura do Power BI filtra por esta coluna
    janela_mapa = if_else(dias > max(fato$data_coleta) - JANELA_MAPA_DIAS &
                            dias <= max(fato$data_coleta), "sim", "não")
  )

  arm <- cobertura |>
    transmute(id_ovt, ds, bairro, lat, lon, dist_edl_m = round(dist_edl_m),
              cobertura, edls_no_raio)
  # armadilhas que tem leitura mas nao tem coordenada entram sem posicao, para
  # nenhuma linha do fato ficar sem dimensao
  sem_geo <- fato |> distinct(id_ovt, ds) |> anti_join(arm, by = "id_ovt") |>
    mutate(cobertura = "sem coordenada")
  arm <- bind_rows(arm, sem_geo) |> distinct(id_ovt, .keep_all = TRUE)
  # coordenada fora do municipio (erro de origem, 05_mapa.R): o app tira do mapa e do
  # corte do ponto quente; o Power BI faz o mesmo por esta coluna
  arq_fora <- file.path("data", "processed", "pendencias_ovt_fora_do_recife.csv")
  fora <- if (file.exists(arq_fora)) readr::read_csv(arq_fora, show_col_types = FALSE)$id_ovt else character()
  arm <- arm |> mutate(no_recife = if_else(id_ovt %in% fora, "não", "sim"),
                       # faixas de distancia do grafico 3 do relatorio Quarto
                       faixa_distancia_ordem = as.integer(cut(dist_edl_m, FAIXAS_DIST,
                                                              right = FALSE)),
                       faixa_distancia = ROTULOS_DIST[faixa_distancia_ordem])

  # pontos do mapa: as ovitrampas da janela do app (90 dias, so dentro do Recife) com a
  # faixa do IDO em quartis, como no app, e as EDLs ativas com coordenada
  janela <- armadilhas_no_periodo(tidy, cobertura, excluir = fora)
  q <- stats::quantile(janela$ido, c(0.25, 0.5, 0.75), na.rm = TRUE, type = 7, names = FALSE)
  classe_txt <- c(paste("1º quartil: até", round(q[1])), paste("2º quartil:", round(q[1]), "a", round(q[2])),
                  paste("3º quartil:", round(q[2]), "a", round(q[3])),
                  paste("4º quartil (ponto quente):", round(q[3]), "ou mais"))
  pontos_mapa <- bind_rows(
    janela |> transmute(
      id = id_ovt, tipo = "ovitrampa", ds, bairro, lat, lon, ido = round(ido, 1),
      classe_ordem = if_else(is.na(ido), 0L, as.integer(findInterval(ido, q)) + 1L),
      prioridade = if_else(prioridade %in% TRUE, "sim", "não")),
    pontos_edl |> filter(status == "ativa", !is.na(lat), !is.na(lon)) |>
      transmute(id = id_edl, tipo = "EDL", ds, bairro, lat, lon, ido = NA_real_,
                classe_ordem = 5L, prioridade = "não")) |>
    mutate(classe = c("sem leitura válida", classe_txt, "EDL ativa")[classe_ordem + 1L])

  dist <- tibble::tibble(ds = DS_ROMANO, distrito = paste("DS", DS_ROMANO), ordem = seq_along(DS_ROMANO))

  edl <- pontos_edl |>
    transmute(id_edl, ds, bairro, nome = nome_pe, categoria, tipo = tipo_pe,
              logradouro, qt_edl, lat, lon,
              data_instalacao, precisao_data = data_precisao, status,
              coordenada = coalesce(coord_fonte, "sem coordenada"))

  tabelas <- list(fato_leituras = fato, dim_calendario = cal, dim_armadilha = arm,
                  dim_distrito = dist, dim_edl = edl, pontos_mapa = pontos_mapa)
  # tabelas soltas da pagina de eficacia (resultado do DiD, ja agregado)
  if (!is.null(eficacia)) {
    tabelas$eficacia_coortes <- eficacia$coortes |>
      transmute(coorte = as.Date(coorte), armadilhas_tratadas, variacao_tratadas,
                variacao_controle, efeito_ido, efeito_ipo_pp)
    tabelas$eficacia_sensibilidade <- eficacia$sensibilidade |>
      transmute(raio_m = as.integer(raio_m), raio = paste(raio_m, "m"), armadilhas_tratadas,
                armadilhas_controle, efeito_ido, ic95_inf, ic95_sup)
  }
  # Tabelas da pagina Qualidade: os numeros do diagnostico desta execucao.
  # Sao soltas, sem relacao: cada linha e um numero sobre a base inteira, nao
  # um fato filtravel por distrito ou periodo. Relacionar levaria o usuario a
  # filtrar um numero que nao responde a filtro.
  if (!is.null(diag)) {
    secoes <- c(leituras = "Leituras", juncao = "Junção da chave",
                espacial = "Cobertura espacial")
    partes <- list()
    for (chave in names(secoes)) {
      tab <- diag[[chave]]
      if (is.null(tab)) next
      partes[[chave]] <- tibble::tibble(
        secao = secoes[[chave]],
        item  = as.character(tab$item),
        valor = suppressWarnings(as.numeric(tab$valor)))
    }
    # "O que o tratamento corrigiu" da aba Qualidade do app: os problemas
    # achados nas planilhas de origem e o efeito de cada correcao nesta
    # execucao. Vem do historico montado no executar_pipeline.R.
    if (!is.null(diag$historico)) {
      h <- diag$historico
      um <- function(x) if (is.null(x) || length(x) == 0) NA_real_ else as.numeric(x[[1]])
      por_ano <- if (is.null(h$por_ano) || length(h$por_ano) == 0) {
        stats::setNames(numeric(0), character(0))
      } else {
        stats::setNames(vapply(h$por_ano, function(v) as.numeric(v[[1]]), numeric(1)),
                        paste("leituras de", names(h$por_ano)))
      }
      corrigidos <- stats::setNames(
        c(um(h$datas_corrigidas), um(h$datas_descartadas), um(h$duplicadas),
          um(h$ds2_barra), um(h$contagens_descartadas)),
        c("datas corrigidas pelo ciclo", "datas descartadas: longe do ciclo",
          "leituras duplicadas removidas", "IDs com barra normalizados (DS II)",
          "contagens de ovos descartadas"))
      tratados <- c(por_ano, corrigidos)
      partes$historico <- tibble::tibble(
        secao = "Tratamento das planilhas antigas",
        item  = names(tratados),
        valor = unname(tratados))
    }
    if (length(partes) > 0) {
      tabelas$diag_itens <- bind_rows(partes) |> mutate(ordem = row_number())
    }
    if (!is.null(diag$verificacoes)) {
      tabelas$diag_verificacoes <- diag$verificacoes |>
        transmute(verificacao = as.character(verificacao),
                  resultado = as.character(resultado),
                  passou = as.integer(resultado == "passou"),
                  ordem = row_number())
    }
  }

  for (n in names(tabelas)) {
    readr::write_csv(tabelas[[n]], file.path(DIR_BI, paste0(n, ".csv")), na = "")
  }
  vapply(tabelas, nrow, integer(1))
}
