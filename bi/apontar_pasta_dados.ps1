# apontar_pasta_dados.ps1 ---------------------------------------------------
# Escreve no projeto do Power BI o caminho da pasta data\processed\bi DESTE
# computador (parametro PastaDados), para ninguem precisar editar a mao.
# Chamado por executar_windows.bat e abrir_dashboard.bat.

$raiz = Split-Path -Parent $PSScriptRoot
$pasta = Join-Path $raiz 'data\processed\bi'
if (-not (Test-Path (Join-Path $pasta 'fato_leituras.csv'))) {
    Write-Host "[ERRO] Nao achei as tabelas do dashboard em $pasta."
    Write-Host "Rode antes o executar_windows.bat (ele gera essas tabelas)."
    exit 1
}
$arquivo = Join-Path $PSScriptRoot 'MIRAVEC.SemanticModel\definition\expressions.tmdl'
$texto = [IO.File]::ReadAllText($arquivo)
$novo = [regex]::Replace($texto, 'expression PastaDados = "[^"]*"',
    { param($m) 'expression PastaDados = "' + $pasta + '"' })
[IO.File]::WriteAllText($arquivo, $novo, (New-Object System.Text.UTF8Encoding $false))
Write-Host "Power BI apontado para: $pasta"
exit 0
