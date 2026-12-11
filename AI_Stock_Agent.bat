@echo off
REM AI Stock Investment Agent - 더블 클릭 진입점
REM 가상환경을 확인하고 Streamlit 대시보드를 바로 시작합니다.
REM (데이터 수집 단계는 포함하지 않습니다. 데이터 갱신이 필요하면 start_windows.bat을 사용하세요.)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs

echo ============================================
echo  AI Stock Investment Agent
echo ============================================
echo.

if not exist .venv\Scripts\python.exe (
    echo [오류] 가상환경(.venv)을 찾을 수 없습니다.
    echo 먼저 install_windows.bat을 실행해 설치를 완료하세요.
    pause
    exit /b 1
)

echo 대시보드 시작 중...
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
