@echo off
REM Avvio di mariaIMUF24 con un doppio clic (Windows).
REM Il programma deve essere installato nella cartella .venv (README, "Installazione").
title mariaIMUF24 - dedicato a Maria Linciano
setlocal
set "PROGRAMMA=%~dp0.venv\Scripts\mariaimuf24.exe"
if not exist "%PROGRAMMA%" (
    echo Programma non installato: seguire "Installazione" nel README.
    pause
    exit /b 1
)

REM Se la finestra e' installata si apre quella. Con MARIAIMUF24_TESTO=1 si resta qui.
if defined MARIAIMUF24_TESTO goto chiedi
if not exist "%~dp0.venv\Lib\site-packages\PySide6" goto chiedi
if not exist "%~dp0.venv\Scripts\mariaimuf24-finestra.exe" goto chiedi
start "" "%~dp0.venv\Scripts\mariaimuf24-finestra.exe"
exit /b 0

:chiedi
echo.
echo ========================================================================
echo   mariaIMUF24 - dedicato a Maria Linciano
echo.
echo   Trascinare qui il file .toml di un cliente e premere Invio: calcola.
echo   Trascinare qui un vecchio file .amn e premere Invio: crea il .toml.
echo   Scrivere E per un esempio. Solo Invio per uscire.
echo ========================================================================
set "FILE="
set /p "FILE=File: "
if not defined FILE exit /b 0
REM Windows aggiunge le virgolette ai percorsi con spazi: si tolgono.
set "FILE=%FILE:"=%"
if not defined FILE goto chiedi
if /i "%FILE%"=="E" set "FILE=%~dp0esempi\casa_e_terreno.toml"
echo.
if /i "%FILE:~-4%"==".amn" goto importa
"%PROGRAMMA%" calcola "%FILE%"
if errorlevel 1 goto chiedi
echo.
set "SCELTA="
set /p "SCELTA=Stampare l'F24 in PDF? A acconto, S saldo, U tutto insieme, Invio no: "
set "RATA="
if /i "%SCELTA%"=="A" set "RATA=acconto"
if /i "%SCELTA%"=="S" set "RATA=saldo"
if /i "%SCELTA%"=="U" set "RATA=unica"
if defined RATA "%PROGRAMMA%" f24 "%FILE%" --rata %RATA%
goto chiedi

:importa
set "ANNO="
set /p "ANNO=Anno nuovo, es. 2027 (solo Invio: anno del file): "
set "DEST="
set /p "DEST=Percorso completo del nuovo file .toml (Invio annulla): "
if not defined DEST goto chiedi
set "DEST=%DEST:"=%"
if defined ANNO (
    "%PROGRAMMA%" importa "%FILE%" -o "%DEST%" --anno "%ANNO%"
) else (
    "%PROGRAMMA%" importa "%FILE%" -o "%DEST%"
)
goto chiedi
