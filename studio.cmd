@echo off
cd /d "%~dp0"
set "PATH=%CD%\.local\node-v24.24.0-win-x64;%CD%\.local\node_modules\.bin;%PATH%"
call pnpm.cmd dev --open
if errorlevel 1 pause
