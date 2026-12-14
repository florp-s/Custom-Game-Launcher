@echo off
cd /d "%~dp0"
set APP=
for /f "delims=" %%F in ('dir /b /a-d /o:d "game_hub*.py*" 2^>nul') do set "APP=%%F"
if not defined APP goto noapp
set PY=
for %%P in (py python python3) do if not defined PY %%P -c "import sys" >nul 2>&1 && set PY=%%P
if not defined PY for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do if exist "%%D\python.exe" set PY="%%D\python.exe"
if not defined PY goto nopython
%PY% -m pip install pyinstaller || goto failed
%PY% -m PyInstaller --onefile --windowed --noconfirm --name "Game Hub" "%APP%" || goto failed
echo.
echo Done. Your app is "Game Hub.exe" in the dist folder.
pause
exit /b
:failed
echo.
echo Something went wrong. Send a screenshot of this window.
pause
exit /b
:nopython
echo Python was not found. Install it from python.org and tick "Add python.exe to PATH".
pause
exit /b
:noapp
echo game_hub.pyw is not in this folder:
echo %CD%
echo Move it next to build_app.bat, then run this again.
pause
