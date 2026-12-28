@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 1
echo Repair will reinstall the local packages for NVIDIA media.
echo This may download PyTorch again. Your images are kept.
call START.cmd --repair
