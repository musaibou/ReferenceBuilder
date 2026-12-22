@echo off
setlocal
cd /d "%~dp0"
set "RUNPY="
for /f "delims=" %%I in ('py -3 check_runtime.py 2^>nul') do if exist "%%I" set "RUNPY=%%I"
if defined RUNPY goto launch
for /f "delims=" %%I in ('python check_runtime.py 2^>nul') do if exist "%%I" set "RUNPY=%%I"
if defined RUNPY goto launch
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
 if exist "%%~fD\python.exe" (
   "%%~fD\python.exe" check_runtime.py >nul 2>&1 && set "RUNPY=%%~fD\python.exe"
 )
)
if defined RUNPY goto launch
echo Python 3.11+ with Tcl/Tk and SQLite is required on Windows.
echo Install the official 64-bit Windows installer with Tcl/Tk enabled.
echo Then run Start.cmd again.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1
:launch
for %%I in ("%RUNPY%") do set "GUI=%%~dpIpythonw.exe"
if exist "%GUI%" (
 start "" "%GUI%" "ReferenceBuilder.pyw"
 exit /b 0
)
"%RUNPY%" "ReferenceBuilder.pyw"
if errorlevel 1 pause
