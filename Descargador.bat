@echo off
setlocal
title Descargador de YouTube Music
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
set "SYSPY="

echo.
echo  Revisando lo necesario...

rem --- Entorno propio en .venv: no toca el Python del sistema ni pide permisos ---
"%PY%" -c "import sys" >nul 2>nul
if not errorlevel 1 goto :deps
call :find_python || goto :fail
echo  Preparando el programa, solo la primera vez...
"%SYSPY%" -m venv --clear .venv || goto :fail

:deps
rem --- yt-dlp y mutagen; yt-dlp se actualiza en cada arranque porque YouTube cambia seguido ---
"%PY%" -c "import yt_dlp, mutagen" >nul 2>nul
if errorlevel 1 (
  echo  Instalando yt-dlp y mutagen, solo la primera vez...
  "%PY%" -m pip install -q --disable-pip-version-check -r requirements.txt || goto :fail
) else (
  "%PY%" -m pip install -q -U --disable-pip-version-check --retries 0 --timeout 5 yt-dlp >nul 2>nul
)

rem --- FFmpeg: misma busqueda que usa el servidor ---
"%PY%" -c "import server, sys; sys.exit(not server.find_ffmpeg())" >nul 2>nul
if errorlevel 1 (
  call :need_winget || goto :fail
  echo  Instalando FFmpeg, solo la primera vez...
  winget install --exact --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements
)

echo.
echo  Listo. Iniciando servidor local... el navegador se abre solo.
echo  Cierra esta ventana para detener el servidor.
echo.
"%PY%" server.py %*
echo.
pause
exit /b 0

rem ------------------------------------------------------------------

:find_python
rem Python 3.10+ del PATH, o el que winget instala por usuario. El alias de
rem Microsoft Store falla en la prueba de version, asi que no engana.
call :try_python python
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try_python "%%d\python.exe"
if defined SYSPY exit /b 0
call :need_winget || exit /b 1
echo  Instalando Python, solo la primera vez...
winget install --exact --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try_python "%%d\python.exe"
if defined SYSPY exit /b 0
echo  No se pudo instalar Python. Instalalo desde https://www.python.org y vuelve a abrir este archivo.
exit /b 1

:try_python
if defined SYSPY exit /b 0
"%~1" -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "SYSPY=%~1"
exit /b 0

:need_winget
where winget >nul 2>nul && exit /b 0
echo  Falta winget (App Installer). Instalalo desde Microsoft Store, o instala
echo  Python 3.10+ y FFmpeg a mano y vuelve a abrir este archivo.
exit /b 1

:fail
echo.
pause
exit /b 1
