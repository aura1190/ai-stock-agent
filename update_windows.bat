@echo off
REM AI Stock Investment Agent - Windows 업데이트 스크립트
REM origin main에서 최신 코드를 받아오고, 바뀐 의존성을 설치합니다.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs

echo ============================================
echo  AI Stock Investment Agent - 업데이트
echo ============================================
echo.

REM --- Git 확인 ---
git --version >nul 2>>logs\update.log
if errorlevel 1 (
    echo [오류] Git을 찾을 수 없습니다. https://git-scm.com/download/win 에서 Git을 설치하세요.
    echo 자세한 내용: logs\update.log
    pause
    exit /b 1
)

REM --- git pull ---
echo [1/2] 최신 코드 가져오는 중 (git pull origin main)...
git pull origin main >>logs\update.log 2>&1
if errorlevel 1 (
    echo [오류] git pull에 실패했습니다. 자세한 내용: logs\update.log
    echo 로컬 변경 사항이 있으면 먼저 커밋하거나 stash 하세요.
    pause
    exit /b 1
)
echo 코드 업데이트 완료.
echo.

REM --- 의존성 재설치 ---
echo [2/2] 의존성 설치 중 (pip install -r requirements.txt)...
if not exist .venv\Scripts\python.exe (
    echo [오류] 가상환경(.venv)을 찾을 수 없습니다. 먼저 install_windows.bat을 실행하세요.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt >>logs\update.log 2>&1
if errorlevel 1 (
    echo [오류] 의존성 설치에 실패했습니다. 자세한 내용: logs\update.log
    pause
    exit /b 1
)
echo.
echo ============================================
echo  업데이트 성공! AI_Stock_Agent.bat으로 시작하세요.
echo ============================================
pause
exit /b 0
