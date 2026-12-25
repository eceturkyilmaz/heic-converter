@echo off
where python >nul 2>nul || (echo Python is needed. Get it from https://www.python.org/downloads/ and tick 'Add to PATH'. & pause & exit /b 1)
python "%~dp0setup_menu.py" --uninstall
if errorlevel 1 echo Something went wrong, see the message above.
pause
