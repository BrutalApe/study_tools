@echo off
rem Builds dist\Greek Analysis Tool.exe
rem Needs Python 3.9+ from python.org (includes tkinter). Run from this folder.
cd /d "%~dp0"

if not exist "data\nt.sqlite" (
    echo Building word database from build\source ...
    py build\build_db.py || goto :error
)

py -m pip install --upgrade pyinstaller || goto :error
py -m PyInstaller --noconfirm greek_analysis_tool.spec || goto :error

echo.
echo Done: dist\Greek Analysis Tool.exe
goto :eof

:error
echo Build failed.
exit /b 1
