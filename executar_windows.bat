@echo off
rem MIRAVEC - gera o app e abre no navegador (Windows).
rem De dois cliques neste arquivo. Ele precisa estar na pasta miravec-main.
setlocal
cd /d "%~dp0"

echo ==============================================================
echo  MIRAVEC - gerando o app
echo ==============================================================
echo.

rem 1. Procura o R: primeiro no PATH, depois nas pastas padrao de instalacao.
set "RSCRIPT="
where Rscript >nul 2>nul && set "RSCRIPT=Rscript"
if not defined RSCRIPT for /d %%D in ("%ProgramFiles%\R\R-*") do if exist "%%D\bin\Rscript.exe" set "RSCRIPT=%%D\bin\Rscript.exe"
if not defined RSCRIPT for /d %%D in ("%LOCALAPPDATA%\Programs\R\R-*") do if exist "%%D\bin\Rscript.exe" set "RSCRIPT=%%D\bin\Rscript.exe"
if not defined RSCRIPT (
  echo [ERRO] O R nao foi encontrado neste computador.
  echo Instale em https://cran.r-project.org/bin/windows/base/ e rode este arquivo de novo.
  goto fim_erro
)
echo R encontrado: %RSCRIPT%
echo.

rem 2. Confere se os dados da GEVACZ estao no lugar.
if not exist "data\raw\TOTAL DE EDL POR DS.xlsx" if not exist "dados\brutos\TOTAL DE EDL POR DS.xlsx" (
  echo [ERRO] As planilhas da GEVACZ nao estao em data\raw\ dentro desta pasta.
  echo O arquivo "TOTAL DE EDL POR DS.xlsx" precisa estar em:
  echo   %CD%\data\raw\
  echo Veja a parte 1 de COMO-EXECUTAR.md.
  goto fim_erro
)

rem 3. Instala o que faltar e roda o pipeline.
echo Passo 1 de 2: conferindo os pacotes do R...
"%RSCRIPT%" instalar_pacotes.R || goto fim_erro
echo.
echo Passo 2 de 2: rodando o pipeline (cerca de 3 minutos)...
"%RSCRIPT%" executar_pipeline.R || goto fim_erro

rem 4. Aponta o projeto do Power BI para a pasta deste computador (nao e obrigatorio).
powershell -NoProfile -ExecutionPolicy Bypass -File "bi\apontar_pasta_dados.ps1" >nul 2>nul

rem 5. Abre o app no navegador padrao.
echo.
echo Pronto. Abrindo o app no navegador...
start "" "data\processed\miravec_app.html"
pause
exit /b 0

:fim_erro
echo.
echo A execucao parou. Leia a mensagem acima e veja a secao
echo "Se der erro" do arquivo COMO-EXECUTAR.md.
pause
exit /b 1
