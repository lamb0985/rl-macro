@echo off
setlocal
set "RL_MODE=%~1"
if not defined RL_MODE set "RL_MODE=setup"
set "RL_LOG=%TEMP%\rl-macro-%RANDOM%-%RANDOM%.log"
call :setup > "%RL_LOG%" 2>&1
set "RL_STATUS=%ERRORLEVEL%"
type "%RL_LOG%"
where powershell.exe >nul 2>&1
if not errorlevel 1 (
    powershell.exe -NoProfile -Command "try { Set-Clipboard -Value ([IO.File]::ReadAllText($env:RL_LOG)); exit 0 } catch { exit 1 }"
    if not errorlevel 1 goto copied
)
where clip.exe >nul 2>&1
if not errorlevel 1 (
    clip.exe < "%RL_LOG%"
    if not errorlevel 1 goto copied
)
echo ERROR: Clipboard unavailable. Log retained at "%RL_LOG%"
goto done
:copied
echo Clipboard: output copied.
:done
echo Log: "%RL_LOG%"
pause
exit /b %RL_STATUS%

:setup
if /i not "%RL_MODE%"=="setup" if /i not "%RL_MODE%"=="build" if /i not "%RL_MODE%"=="launch" (
    echo ERROR: Invalid mode.
    exit /b 1
)
set "REPO=https://github.com/lamb0985/rl-macro.git"
set "DEST=%LOCALAPPDATA%\RL-Macro"
if defined RL_MACRO_HOME set "DEST=%RL_MACRO_HOME%"
where git.exe >nul 2>&1 || (echo ERROR: Install Git for Windows first. & exit /b 1)
if not exist "%DEST%" (
    git clone "%REPO%" "%DEST%" || exit /b 1
)
if not exist "%DEST%\.git" (
    echo ERROR: Existing destination is not a Git checkout.
    exit /b 1
)
set "ORIGIN="
for /f "delims=" %%G in ('git -C "%DEST%" remote get-url origin') do set "ORIGIN=%%G"
if not "%ORIGIN%"=="%REPO%" (
    echo ERROR: Existing checkout has an unexpected remote.
    exit /b 1
)
cd /d "%DEST%" || exit /b 1
if /i "%RL_MODE%"=="launch" goto launch
git pull --ff-only || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    where py.exe >nul 2>&1
    if not errorlevel 1 (
        py -3 -m venv .venv || exit /b 1
    ) else (
        python -m venv .venv || exit /b 1
    )
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
".venv\Scripts\python.exe" -m compileall -q rl_macro.py mapping.py action_bindings.py blueprint.py || exit /b 1
if /i "%RL_MODE%"=="build" (
    ".venv\Scripts\python.exe" -m pip install "pyinstaller>=6,<7" || exit /b 1
    ".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onedir --windowed --name RL-Macro --add-data "presets:presets" --add-data "assets:assets" rl_macro.py || exit /b 1
    echo Build: "%DEST%\dist\RL-Macro\RL-Macro.exe"
    exit /b 0
)
set "RL_DEST=%DEST%"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $dir=[Environment]::GetFolderPath('Programs'); $p=Join-Path $dir 'RL Macro.lnk'; if (-not (Test-Path $p)) { $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); $s.TargetPath=Join-Path $env:RL_DEST '.venv\Scripts\pythonw.exe'; $s.Arguments=[char]34+(Join-Path $env:RL_DEST 'rl_macro.py')+[char]34; $s.WorkingDirectory=$env:RL_DEST; $s.Save() }" || exit /b 1
echo Start Menu: RL Macro
:launch
if not exist ".venv\Scripts\pythonw.exe" (
    echo ERROR: Run setup first.
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%DEST%\rl_macro.py"
echo Launch requested. Virtual gamepad driver may require separate installation.
exit /b 0
