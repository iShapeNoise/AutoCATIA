@echo off
<<<<<<< HEAD
:: Wait for user session to settle after login  
timeout /t 15 /nobreak >nul  

:: Start CATIA if not running (adjust path to your cnext.exe)  
tasklist | find /i "CNEXT.exe" >nul  
if errorlevel 1 (  
    start "" "C:\Program Files\Dassault Systemes\BXY\win_b64\code\bin\cnext.exe" -env CATIA.V5-6R20XX.dft  
    :: wait for CATIA to register in the ROT  
    timeout /t 45 /nobreak >nul  
)  

:: Change directory to the folder where this batch file is located
cd /d "%~dp0"

call env\Scripts\activate.bat

=======
:: Change directory to the folder where this batch file is located
cd /d "%~dp0"

:: Set the Flask application variable
set FLASK_APP=application.py

:: Set debug mode
set FLASK_DEBUG=1

:: Run the Flask development server
flask run --debug

:: Pause to see output
<<<<<<< HEAD
pause


@echo off
=======
pause
