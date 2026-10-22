@echo off
cd /d "%~dp0"
title Smart Waste Bin IoT System - BIN_01 (FastAPI and Dashboard)

echo ======================================================================
echo    HE THONG THUNG RAC THONG MINH TU DONG MO NAP VA BAO DAY (BIN_01)
echo    Nhom 13: Vo Minh Canh (2001230065) - Ho Thi Thanh Nha (2001230592)
echo ======================================================================
echo.

echo [1/3] Kiem tra moi truong Python...
set PYTHON_EXE=
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
    echo   - Tim thay moi truong ao: .venv
) else (
    where python >nul 2>nul
    if %errorlevel% equ 0 (
        set "PYTHON_EXE=python"
        echo   - Su dung Python he thong
    )
)

if "%PYTHON_EXE%"=="" (
    echo.
    echo [LOI] Khong tim thay Python tren may tinh!
    echo Vui long cai dat Python 3.10+ hoac tao lai moi truong .venv.
    echo.
    pause
    exit /b 1
)

%PYTHON_EXE% --version
echo.

echo [2/3] Tu dong mo giao dien Dashboard sau 3 giay...
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:8000/dashboard"

echo.
echo [3/3] Dang khoi dong Backend FastAPI va MQTT Engine...
echo       - Server API:    http://localhost:8000
echo       - Dashboard Web: http://localhost:8000/dashboard
echo       - MQTT Broker:   broker.emqx.io:1883
echo       - Telegram Bot:  @Mjnhhcanhh_bot
echo ======================================================================
echo.
echo Nhan Ctrl + C de dung he thong.
echo.

%PYTHON_EXE% main.py
if %errorlevel% neq 0 (
    echo.
    echo [CANH BAO] He thong da dung lai voi ma loi: %errorlevel%
)
pause
