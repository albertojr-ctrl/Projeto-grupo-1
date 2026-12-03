@echo off
rem MIRAVEC - abre o app com login (Windows). De dois cliques.
rem Precisa do Python 3.10+ (python.org, marque "Add python.exe to PATH" na instalacao).
setlocal
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src"

echo ==============================================================
echo  MIRAVEC - app com login
echo ==============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ERRO] O Python nao foi encontrado. Instale em https://www.python.org/downloads/
  echo e marque "Add python.exe to PATH" na primeira tela do instalador.
  goto fim_erro
)

if not exist "data\processed\miravec.sqlite" (
  echo [ERRO] Falta rodar o pipeline: de dois cliques em scripts\executar_windows.bat antes.
  goto fim_erro
)

echo Instalando o que o app precisa (so demora na primeira vez)...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fim_erro

echo.
echo Na tela de login, os botoes de demonstracao entram sem senha.
echo O app vai abrir no navegador. Para fechar, feche esta janela.
python -m streamlit run streamlit_app.py
exit /b 0

:fim_erro
echo.
echo A execucao parou. Leia a mensagem acima.
pause
exit /b 1
