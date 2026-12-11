@echo off
REM AI Stock Investment Agent - Windows 설치 스크립트
REM 사용법: install_windows.bat 을 더블 클릭하거나 명령 프롬프트에서 실행
REM UTF-8 출력 (한글 깨짐 방지)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs

echo ============================================
echo  AI Stock Investment Agent - Windows 설치
echo ============================================
echo.

REM --- 1. Python 확인 ---
echo [1/5] Python 확인 중...
py --version >nul 2>>logs\install.log
if errorlevel 1 (
    echo [오류] Python을 찾을 수 없습니다. py launcher가 필요합니다.
    echo Python 3.12를 https://www.python.org/downloads/ 에서 설치하세요.
    echo 설치 시 "Add python.exe to PATH"를 체크하세요.
    echo 자세한 내용: logs\install.log
    pause
    exit /b 1
)
py --version
echo Python 확인 완료.
echo.

REM --- 2. 가상환경 생성 ---
echo [2/5] 가상환경(.venv) 생성 중...
if exist .venv (
    echo .venv가 이미 있습니다. 기존 가상환경을 사용합니다.
) else (
    py -m venv .venv >>logs\install.log 2>&1
    if errorlevel 1 (
        echo [오류] 가상환경 생성에 실패했습니다. 자세한 내용: logs\install.log
        pause
        exit /b 1
    )
    echo 가상환경 생성 완료.
)
echo.

REM --- 3. 의존성 설치 ---
echo [3/5] 의존성 설치 중 (pip install -r requirements.txt)...
.venv\Scripts\python.exe -m pip install --upgrade pip >>logs\install.log 2>&1
.venv\Scripts\python.exe -m pip install -r requirements.txt >>logs\install.log 2>&1
if errorlevel 1 (
    echo [오류] 의존성 설치에 실패했습니다. 자세한 내용: logs\install.log
    pause
    exit /b 1
)
echo 의존성 설치 완료.
echo.

REM --- 4. .env 확인 ---
echo [4/5] 환경 설정 파일(.env) 확인 중...
if exist .env (
    echo .env가 이미 있습니다.
) else (
    if exist .env.example (
        copy .env.example .env >nul
        echo .env.example에서 .env를 만들었습니다.
        echo 선택 사항: 뉴스 API 키(NEWS_API_KEY)나 이메일 알림(SMTP) 설정이 필요하면
        echo .env 파일을 메모장으로 열어 해당 항목을 채우세요. 기본 동작에는 키가 필요 없습니다.
    ) else (
        echo [경고] .env.example 파일이 없습니다. .env 없이 계속합니다.
    )
)
echo.

REM --- 5. Streamlit 임포트 검증 ---
echo [5/5] Streamlit 임포트 검증 중...
.venv\Scripts\python.exe -c "import streamlit; print('Streamlit', streamlit.__version__)" >>logs\install.log 2>&1
if errorlevel 1 (
    echo [오류] Streamlit 임포트에 실패했습니다. 자세한 내용: logs\install.log
    pause
    exit /b 1
)
.venv\Scripts\python.exe -c "import streamlit; print('Streamlit', streamlit.__version__)"
echo.
echo ============================================
echo  설치 성공! start_windows.bat 또는
echo  AI_Stock_Agent.bat을 실행해 대시보드를 시작하세요.
echo ============================================
pause
exit /b 0
