@echo off
setlocal

:: Ordner der BAT-Datei (Projektwurzel)
set "APP_DIR=%~dp0"
pushd "%APP_DIR%"

:: Port frei wählen (optional): 8501 Standard, sonst 8502 eintragen
set "APP_PORT=8501"

echo.
echo === KMU KW-Planung: Start ===
echo Projektordner: %APP_DIR%
echo Port: %APP_PORT%
echo.

:: Python prüfen
where python >nul 2>&1
if errorlevel 1 (
  echo [FEHLER] Python nicht gefunden. Bitte Python installieren und PATH setzen.
  pause
  exit /b 1
)

:: Virtuelle Umgebung anlegen, falls nicht vorhanden
if not exist ".venv" (
  echo [Info] Virtuelle Umgebung wird angelegt ...
  python -m venv .venv
)

:: venv aktivieren
call ".venv\Scripts\activate.bat"

:: Pip upgraden (leise)
python -m pip install --upgrade pip >nul 2>&1

:: Requirements installieren
echo [Info] Abhaengigkeiten installieren ...
pip install -r requirements.txt
if errorlevel 1 (
  echo [FEHLER] Installation der Abhaengigkeiten fehlgeschlagen.
  pause
  exit /b 1
)

:: Streamlit starten (neues Fenster), Terminal bleibt frei
echo.
echo [Start] Oeffne Browser unter: http://localhost:%APP_PORT%
start "" cmd /c "streamlit run app.py --server.port %APP_PORT%"

echo.
echo [Hinweis] Dieses Fenster kann jetzt geschlossen werden.
echo          Zum Stoppen kannst du 'stop_app.bat' verwenden.
echo.
pause
popd
endlocal
