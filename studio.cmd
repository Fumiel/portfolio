@echo off
setlocal
cd /d "%~dp0"

rem Look for the local Node.js and pnpm here, then in the main checkout when
rem this folder is a git worktree. Otherwise use the ones installed on the PC.
set "TOOLS=%CD%\.local"
if not exist "%TOOLS%\node-v24.24.0-win-x64\node.exe" (
  for /f "delims=" %%G in ('git rev-parse --path-format^=absolute --git-common-dir 2^>nul') do set "TOOLS=%%~dpG.local"
)
if exist "%TOOLS%\node-v24.24.0-win-x64\node.exe" set "PATH=%TOOLS%\node-v24.24.0-win-x64;%TOOLS%\node_modules\.bin;%PATH%"

where pnpm.cmd >nul 2>nul
if errorlevel 1 (
  echo pnpm was not found. See README.md for the setup steps.
  pause
  exit /b 1
)
if not exist "apps\studio\node_modules" (
  echo Dependencies are not installed. Run: pnpm.cmd install --frozen-lockfile
  pause
  exit /b 1
)
call pnpm.cmd dev:studio --open
if errorlevel 1 pause
