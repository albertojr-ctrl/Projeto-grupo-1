@echo off
rem MIRAVEC - roda o pipeline e abre a pagina de resultados (Windows). De dois cliques.
rem Precisa do Python 3.10+ (python.org, marque "Add python.exe to PATH" na instalacao).
setlocal
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src"

echo ==============================================================
echo  MIRAVEC - pipeline
echo ==============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ERRO] O Python nao foi encontrado. Instale em https://www.python.org/downloads/
  echo e marque "Add python.exe to PATH" na primeira tela do instalador.
  goto fim_erro
)

rem Com o .env.local (banco Neon) o pipeline le tudo do banco; sem ele, as planilhas.
if exist ".env.local" goto dados_ok
if not exist "data\raw\TOTAL DE EDL POR DS.xlsx" (
  echo [ERRO] As planilhas da GEVACZ nao estao em data\raw\ dentro desta pasta.
  echo O arquivo "TOTAL DE EDL POR DS.xlsx" precisa estar em:
  echo   %CD%\data\raw\
  echo Veja docs\COMO-EXECUTAR.md.
  goto fim_erro
)
:dados_ok

echo Passo 1 de 3: instalando o que falta (so demora na primeira vez)...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt || goto fim_erro
echo.
echo Passo 2 de 3: atualizando casos, chuva e populacao (precisa de internet; se falhar, segue)...
set "NEON="
if exist ".env.local" set "NEON=--neon"
python -m pipeline.extracao.externas %NEON%
echo.
echo Passo 3 de 3: rodando o pipeline (menos de 1 minuto)...
python main.py || goto fim_erro

echo.
echo Pronto. Abrindo a pagina de resultados. Para o app com login: scripts\abrir_app.bat
start "" "data\processed\miravec_app.html"
pause
exit /b 0

:fim_erro
echo.
echo A execucao parou. Leia a mensagem acima e veja a secao
echo "Se der erro" de docs\COMO-EXECUTAR.md.
pause
exit /b 1
