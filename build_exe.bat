@echo off
setlocal
cd /d "%~dp0"

set "BUILD_PYTHON="
set "USING_CODEX_PYTHON=0"
set "CODEX_PYTHON_HOME=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python"
set "CODEX_PYTHON=%CODEX_PYTHON_HOME%\python.exe"

where py >nul 2>nul
if not errorlevel 1 (
    for %%V in (3.14 3.13 3.12 3.11 3.10) do (
        if not defined BUILD_PYTHON (
            py -%%V -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10, 1) else 1)" >nul 2>nul
            if not errorlevel 1 set "BUILD_PYTHON=py -%%V"
        )
    )
)

if not defined BUILD_PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10, 1) else 1)" >nul 2>nul
        if not errorlevel 1 set "BUILD_PYTHON=python"
    )
)

if not defined BUILD_PYTHON (
    if exist "%CODEX_PYTHON%" (
        "%CODEX_PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10, 1) else 1)" >nul 2>nul
        if not errorlevel 1 (
            set "BUILD_PYTHON=%CODEX_PYTHON%"
            set "USING_CODEX_PYTHON=1"
        )
    )
)

if not defined BUILD_PYTHON goto :unsupported_python

set "VENV_DIR=%~dp0.exe-build-env"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "BUILD_DIR=%~dp0build"
set "SPEC_FILE=%~dp0PictureSteganography.spec"
set "HOOKS_DIR=%~dp0build_hooks"

echo Using:
%BUILD_PYTHON% --version
echo.
echo Creating an isolated temporary build environment...
if exist "%VENV_DIR%" rmdir /s /q "%VENV_DIR%"
%BUILD_PYTHON% -m venv "%VENV_DIR%"
if errorlevel 1 goto :failed

echo Installing EXE build tools inside the temporary environment...
"%VENV_PYTHON%" -m pip install --disable-pip-version-check --no-cache-dir -r requirements-build.txt
if errorlevel 1 goto :failed

echo.
echo Building PictureSteganography.exe...
if "%USING_CODEX_PYTHON%"=="1" goto :build_with_manual_tk

"%VENV_PYTHON%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name PictureSteganography ^
    steganography.py
if errorlevel 1 goto :failed
goto :build_complete

:build_with_manual_tk
"%VENV_PYTHON%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name PictureSteganography ^
    --additional-hooks-dir "%HOOKS_DIR%" ^
    --hidden-import _tkinter ^
    --add-binary "%CODEX_PYTHON_HOME%\DLLs\_tkinter.pyd;." ^
    --add-binary "%CODEX_PYTHON_HOME%\DLLs\tcl86t.dll;." ^
    --add-binary "%CODEX_PYTHON_HOME%\DLLs\tk86t.dll;." ^
    --add-data "%CODEX_PYTHON_HOME%\tcl\tcl8.6;_tcl_data" ^
    --add-data "%CODEX_PYTHON_HOME%\tcl\tk8.6;_tk_data" ^
    steganography.py
if errorlevel 1 goto :failed

:build_complete
echo.
echo Removing temporary build files...
if exist "%VENV_DIR%" rmdir /s /q "%VENV_DIR%"
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%SPEC_FILE%" del /q "%SPEC_FILE%"
echo.
echo Build finished successfully.
echo Your EXE is here:
echo %~dp0dist\PictureSteganography.exe
goto :success_end

:unsupported_python
echo.
echo EXE creation requires Python 3.10.1 or newer.
echo Python 3.10.0 has an official bug that PyInstaller cannot support.
echo Install a current 64-bit Python version, then run this file again.
goto :failed_end

:failed
echo.
echo Removing temporary build files...
if exist "%VENV_DIR%" rmdir /s /q "%VENV_DIR%"
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%SPEC_FILE%" del /q "%SPEC_FILE%"
echo.
echo The EXE build failed. Read the error messages above.

:failed_end
if /i not "%~1"=="--no-pause" pause
exit /b 1


:success_end
if /i not "%~1"=="--no-pause" pause
exit /b 0