@echo off
title Descargador de YouTube Music
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo No encuentro Python en el PATH.
  echo Instalalo desde python.org y vuelve a intentar.
  echo.
  pause
  exit /b 1
)

echo.
echo  Iniciando servidor local... el navegador se abre solo.
echo  Cierra esta ventana para detener el servidor.
echo.

python server.py %*

echo.
pause
