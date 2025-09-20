@echo off
echo.
echo === KMU KW-Planung: Stop ===
:: Versuche zuerst streamlit.exe zu beenden (wenn als eigenstaendige EXE laeuft)
taskkill /IM streamlit.exe /F >nul 2>&1

:: Dann Python-Prozesse mit Streamlit-Command beenden (falls ueber python gestartet)
for /f "tokens=2 delims=," %%P in ('wmic process where "CommandLine like '%%streamlit%%run%%app.py%%'" get ProcessId /format:csv ^| findstr /i /r "^[0-9]"') do (
  echo Beende Prozess-ID %%P ...
  taskkill /PID %%P /F >nul 2>&1
)

:: Fallback: (optional) alle python.exe killen – ACHTUNG beendet evtl. andere Python-Jobs
:: taskkill /IM python.exe /F >nul 2>&1

echo Fertig.
echo.
pause
