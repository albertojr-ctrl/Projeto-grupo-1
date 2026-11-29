@echo off
rem MIRAVEC - abre o dashboard no Power BI Desktop (Windows).
rem De dois cliques. Precisa do Power BI Desktop instalado (Microsoft Store, gratuito).
setlocal
cd /d "%~dp0"

echo ==============================================================
echo  MIRAVEC - abrindo o dashboard no Power BI
echo ==============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "bi\apontar_pasta_dados.ps1"
if errorlevel 1 goto fim_erro

echo.
echo Abrindo bi\MIRAVEC.pbip ...
echo Se o Power BI perguntar sobre "recursos de visualizacao previa" ou PBIR,
echo veja o passo a passo em COMO-EXECUTAR.md, parte 3.
start "" "bi\MIRAVEC.pbip"
if errorlevel 1 (
  echo [ERRO] O Windows nao abriu o arquivo. O Power BI Desktop esta instalado?
  echo Instale pela Microsoft Store: procure "Power BI Desktop".
  goto fim_erro
)
timeout /t 5 >nul
exit /b 0

:fim_erro
echo.
pause
exit /b 1
