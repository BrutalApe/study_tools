@echo off
rem Starts Bible Study. Double-click this file.
rem It checks that Python is ready, then starts the program without a
rem console window. Errors after start-up go to error_log.txt.
rem   "Start Bible Study.bat" --check   only does the checks.

title Bible Study
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Bible Study needs Python, which isn't installed ^(or isn't on this PC's path^).
    echo.
    echo  1. Download Python from https://www.python.org/downloads/
    echo  2. Run the installer. Keep "tcl/tk and IDLE" ticked, and tick
    echo     "Add python.exe to PATH" if it's offered.
    echo  3. Double-click this file again.
    goto :fail
)

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if errorlevel 1 (
    echo Bible Study needs Python 3.9 or newer. This PC has:
    py -3 --version
    echo Download a newer one from https://www.python.org/downloads/
    goto :fail
)

py -3 -c "import tkinter; tkinter.Tcl()" >nul 2>nul
if errorlevel 1 (
    echo Python is installed, but without tkinter, which draws the windows.
    echo Run the Python installer again, choose Modify, tick "tcl/tk and IDLE",
    echo and finish. Then double-click this file again.
    goto :fail
)

rem Load the program once with a console, so a start-up error stays readable.
py -3 -c "import bible_study"
if errorlevel 1 (
    echo.
    echo Bible Study couldn't start. The error is shown above.
    goto :fail
)

if /i "%~1"=="--check" (
    echo All checks passed.
    exit /b 0
)

start "" pyw -3 bible_study.py
exit /b 0

:fail
echo.
pause
exit /b 1
