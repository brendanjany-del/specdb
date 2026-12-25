@echo off
rem specdb - lance l'appli locale. Utilise le Python du poste, sinon celui fourni dans outils\.
setlocal
cd /d "%~dp0"
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto lancer
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto lancer
if exist "outils\python\python.exe" goto fourni
echo Python n'est pas installe sur ce poste : preparation du Python fourni avec specdb...
mkdir "outils\python" 2>nul
tar -xf "outils\python-3.13.17-embed-amd64.zip" -C "outils\python"
if errorlevel 1 goto erreur
(echo python313.zip& echo .& echo ..\..)> "outils\python\python313._pth"
:fourni
set "PY=outils\python\python.exe"
:lancer
%PY% -m specdb %*
if errorlevel 1 pause
goto :eof
:erreur
echo.
echo Impossible de preparer Python. Installe Python 3.8 ou plus, puis relance.
pause
