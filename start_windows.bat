@echo off
REM AI Stock Investment Agent - Windows 시작 스크립트 (데이터 수동 업데이트 포함)
REM 1) python -m app.main collect 로 데이터를 갱신한 뒤
REM 2) Streamlit 대시보드를 시작합니다. (http://localhost:8501)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs

echo ============================================
echo  AI Stock Investment Agent - 시작
echo ============================================
echo.

REM --- 가상환경 확인 ---
if not exist .venv\Scripts\python.exe (
    echo [오류] 가상환경(.venv)을 찾을 수 없습니다.
    echo 먼저 install_windows.bat을 실행해 설치를 완료하세요.
    pause
    exit /b 1
)

REM --- 데이터 수동 업데이트 (best effort: 실패해도 대시보드는 계속 시작) ---
echo [1/2] 데이터 업데이트 중 (python -m app.main collect)...
.venv\Scripts\python.exe -m app.main collect >>logs\collect.log 2>&1
if errorlevel 1 (
    echo [경고] 데이터 업데이트에 실패했습니다. 기존 데이터로 대시보드를 시작합니다.
    echo 자세한 내용: logs\collect.log
) else (
    echo 데이터 업데이트 완료.
)
echo.

REM --- 대시보드 시작 ---
echo [2/2] 대시보드 시작 중...
echo 브라우저에서 http://localhost:8501 을 여세요.
echo 종료하려면 이 창에서 Ctrl+C를 누르세요.
echo.
.venv\Scripts\python.exe -m streamlit run app/dashboard.py >>logs\dashboard.log 2>&1
if errorlevel 1 (
    echo [오류] 대시보드 시작에 실패했습니다. 자세한 내용: logs\dashboard.log
    pause
    exit /b 1
)
exit /b 0
