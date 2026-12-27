@echo off
setlocal
cd /d "%~dp0"
set "NMS_CORVETTE_DEBUG_PAIRING=1"
if not exist "libNOM\Windows\libNOM.io.cli.exe" (
    echo The Windows converter is missing. See the Git clone setup in README.md.
    goto done
)
if exist "python\Windows\python.exe" (
    "python\Windows\python.exe" -B "ship_viewer.py" %*
    goto done
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -B "ship_viewer.py" %*
    goto done
)
where py.exe >nul 2>&1
if not errorlevel 1 (
    py.exe -3 -B "ship_viewer.py" %*
    goto done
)
where python.exe >nul 2>&1
if not errorlevel 1 (
    python.exe -B "ship_viewer.py" %*
    goto done
)
echo Python 3 was not found. See the Git clone setup in README.md.
:done
pause
