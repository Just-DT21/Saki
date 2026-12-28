@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Saki - Local studio
cd /d "%~dp0" || exit /b 1
echo.
echo     S A K I     /     LOCAL STUDIO        Windows x64
echo     -------------------------------------------------
echo.
if not exist "studio\app.py" goto extract
if not exist "studio\windows.lock.txt" goto extract
if not exist "studio\index.html" goto extract
if defined PROCESSOR_ARCHITEW6432 goto arch
if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto arch
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "VIRTUAL_ENV="
set "UV_PYTHON_INSTALL_DIR=%CD%\.engine\python"
set "UV_PYTHON_BIN_DIR=%CD%\.engine\bin"
set "UV_CACHE_DIR=%CD%\.engine\cache"
set "UV_HTTP_TIMEOUT=300"
set "UV_HTTP_RETRIES=5"
set "UV_NO_CONFIG=1"
set "UV_INDEX="
set "UV_DEFAULT_INDEX=https://pypi.org/simple"
set "UV_INDEX_URL="
set "UV_EXTRA_INDEX_URL="
set "UV_OFFLINE="
set "UV_PYTHON_DOWNLOADS=automatic"
set "UV_NO_PROGRESS="
set "UV_NO_PYTHON_DOWNLOADS="
set "UV_PYTHON="
set "UV_TOOL_BIN_DIR=%CD%\.engine\bin"
set "PIP_CONFIG_FILE=NUL"
set "SAKI_CACHE=%CD%"
if exist "..\studio\model.json" if exist "..\.engine\env\Scripts\python.exe" if exist "..\models\WAI-v15" for %%G in ("..") do set "SAKI_CACHE=%%~fG"
set "PY=.engine\env\Scripts\python.exe"
if /I not "%SAKI_CACHE%"=="%CD%" goto shared
if not exist ".engine" mkdir ".engine"
if not exist ".engine" goto failed
if exist "%PY%" goto tryenv
goto setup
:tryenv
"%PY%" -I -c "import sys;sys.exit(sys.version_info[:2] != (3,12))" >nul 2>&1
if not errorlevel 1 goto launch
:setup
echo Preparing private Python 3.12. First run needs internet.
echo       Model files download only when you use each feature.
echo       Keep this window open. No admin rights or API key needed.
echo.
if exist ".engine\uv.exe" goto createenv
"%SystemRoot%\System32\curl.exe" --fail --location --retry 4 --connect-timeout 25 --output ".engine\uv.zip" "https://files.pythonhosted.org/packages/07/5d/eb80c6eff2a9f7d5cf35ec84fda323b74aa0054145db28baf72d35a7a301/uv-0.9.26-py3-none-win_amd64.whl"
if errorlevel 1 goto failed
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $src=Join-Path (Get-Location).Path '.engine\uv.zip'; if((Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash -ne '0315fc321f5644b12118f9928086513363ed9b29d74d99f1539fda1b6b5478ab'){throw 'uv download failed verification'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; $archive=[IO.Compression.ZipFile]::OpenRead($src); try{[IO.Compression.ZipFileExtensions]::ExtractToFile($archive.GetEntry('uv-0.9.26.data/scripts/uv.exe'),(Join-Path (Get-Location).Path '.engine\uv.tmp'),$true)}finally{$archive.Dispose()}"
if errorlevel 1 goto failed
move /y ".engine\uv.tmp" ".engine\uv.exe" >nul
if errorlevel 1 goto failed
del /q ".engine\uv.zip"
:createenv
".engine\uv.exe" --no-config venv --managed-python --python 3.12 --allow-existing ".engine\env"
if errorlevel 1 goto failed
:launch
set "PY=%CD%\.engine\env\Scripts\python.exe"
goto ensure
:shared
set "PY=%SAKI_CACHE%\.engine\env\Scripts\python.exe"
:ensure
"%PY%" -I -c "import PIL" >nul 2>&1
if errorlevel 1 "%SAKI_CACHE%\.engine\uv.exe" --no-config pip install --python "%PY%" --require-hashes --only-binary :all: -r "studio\base.lock.txt"
if errorlevel 1 goto failed
set "MODE="
if /I "%~1"=="--repair" set "MODE=--repair"
"%PY%" -u -B -s "studio\app.py" %MODE%
if errorlevel 1 goto failed
exit /b 0
:extract
echo Extract the entire ZIP into a short local folder such as D:\AI\Saki.
goto failed
:arch
echo This edition requires 64-bit Windows on an Intel or AMD processor.
:failed
echo.
echo Startup stopped. See the error above and README.md.
echo When fixed, run START.cmd again. Completed model files are kept.
pause
exit /b 1
