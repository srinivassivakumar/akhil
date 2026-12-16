@echo off
if "%~1"=="" (
    start "" /b pythonw "%~dp0tools\akhil.py"
    exit /b
)
python "%~dp0tools\akhil.py" %*
