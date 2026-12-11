@echo off
REM AI Stock Investment Agent - Windows 백업 스크립트
REM data\stock_agent.db를 backups\stock_agent_YYYYMMDD_HHMMSS.db로 복사하고,
REM reports\output이 있으면 함께 백업합니다.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo  AI Stock Investment Agent - 백업
echo ============================================
echo.

if not exist backups mkdir backups

REM 타임스탬프 생성 (PowerShell, 로케일에 관계없이 YYYYMMDD_HHMMSS 형식)
for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%T
if "%TS%"=="" (
    echo [오류] 타임스탬프 생성에 실패했습니다. PowerShell이 필요합니다.
    pause
    exit /b 1
)

set BACKED_UP=0

if exist data\stock_agent.db (
    copy data\stock_agent.db "backups\stock_agent_%TS%.db" >nul
    if errorlevel 1 (
        echo [오류] 데이터베이스 백업에 실패했습니다.
        pause
        exit /b 1
    )
    echo 백업 완료: backups\stock_agent_%TS%.db
    set BACKED_UP=1
) else (
    echo [경고] data\stock_agent.db 파일을 찾을 수 없습니다. DB 백업을 건너뜁니다.
)

if exist reports\output (
    if not exist "backups\reports_output_%TS%" mkdir "backups\reports_output_%TS%"
    xcopy /E /Y /Q reports\output\* "backups\reports_output_%TS%\" >nul
    if errorlevel 1 (
        echo [경고] 리포트 백업에 실패했습니다.
    ) else (
        echo 백업 완료: backups\reports_output_%TS%\
        set BACKED_UP=1
    )
) else (
    echo reports\output 폴더가 없어 리포트 백업을 건너뜁니다.
)

echo.
if "%BACKED_UP%"=="1" (
    echo ============================================
    echo  백업 성공. 백업 위치: backups\
    echo ============================================
) else (
    echo 백업할 항목이 없습니다.
)
pause
exit /b 0
