# Windows 설치 및 실행 가이드

> **검증 상태 (정직한 고지): Windows에서의 실행은 이 Linux 환경에서 검증되지 않았습니다.**
> 이 문서와 BAT 파일은 Windows 10/11 기준으로 작성되었으나, 실제 Windows PC에서의
> 동작 확인은 아직 이루어지지 않았습니다. Windows에서 실행해 보고 문제가 있으면
> `logs\` 폴더의 로그 파일과 함께 이슈로 알려 주세요.

## 1. 사전 준비

| 항목 | 요구 사항 |
| --- | --- |
| 운영체제 | Windows 10 또는 Windows 11 (64비트) |
| Python | Python 3.12 (https://www.python.org/downloads/ 에서 설치) |
| Git | https://git-scm.com/download/win 에서 설치 (업데이트 기능에 필요) |
| 디스크 | 최소 1GB 여유 공간 (가상환경 + 데이터) |

Python 설치 시 **"Add python.exe to PATH"를 반드시 체크**하세요. 체크하지 않으면
`py` 명령을 찾을 수 없어 설치 스크립트가 실패합니다.

설치가 되었는지 확인하려면 명령 프롬프트(cmd)를 열고 다음을 실행하세요.

```cmd
py --version
git --version
```

둘 다 버전이 출력되면 준비가 된 것입니다.

## 2. 설치

1. 이 저장소를 원하는 폴더에 클론하거나 ZIP으로 내려받아 압축을 풉니다.
2. `install_windows.bat`을 더블 클릭합니다.
3. 스크립트가 순서대로 다음을 수행합니다.
   - Python 설치 확인 (`py --version`)
   - 가상환경 `.venv` 생성
   - `pip install -r requirements.txt`로 의존성 설치
   - `.env` 파일이 없으면 `.env.example`에서 복사 (선택 키는 비워 두어도 됩니다)
   - Streamlit 임포트 검증
4. "설치 성공!"이 나오면 완료입니다. 실패하면 화면에 표시된 `logs\install.log`를 확인하세요.

## 3. 각 BAT 파일의 용도

| 파일 | 용도 |
| --- | --- |
| `install_windows.bat` | 최초 1회 설치 (가상환경 생성, 의존성 설치, `.env` 생성, Streamlit 검증) |
| `AI_Stock_Agent.bat` | **더블 클릭 진입점.** 가상환경을 확인하고 대시보드를 바로 시작합니다. 데이터 수집은 하지 않습니다. |
| `start_windows.bat` | 데이터 수동 업데이트(`python -m app.main collect`) 후 대시보드를 시작합니다. |
| `update_windows.bat` | `git pull origin main`으로 최신 코드를 받고 의존성을 다시 설치합니다. |
| `backup_windows.bat` | 데이터베이스와 리포트를 `backups\`에 백업합니다. |

모든 BAT 파일은 UTF-8 출력(`chcp 65001`)을 사용하며, 오류는 `logs\` 폴더에 기록됩니다.

## 4. 첫 실행 환경 점검

설치 직후 다음 순서로 확인하세요.

1. `install_windows.bat` 실행 후 "설치 성공!" 확인
2. `AI_Stock_Agent.bat` 실행 후 브라우저에서 http://localhost:8501 접속 확인
3. 대시보드가 뜨지 않으면 `logs\dashboard.log` 확인
4. `.env` 파일이 만들어졌는지 확인 (선택 키는 비워 두어도 동작합니다)

## 5. 수동 명령어

BAT 파일 없이 명령 프롬프트에서 직접 실행할 수도 있습니다.
먼저 가상환경을 활성화하세요.

```cmd
.venv\Scripts\activate
```

| 작업 | 명령어 |
| --- | --- |
| 데이터 수동 업데이트 | `python -m app.main collect` |
| AI 분석 질문 | `python -m app.main ask "오늘 미국 증시 상황 분석해줘"` |
| 일일 리포트 생성 | `python -m app.main report` |
| 스크리닝 및 시그널 | `python -m app.main screen` |
| 백테스트 | `python -m app.main backtest AAPL` |
| 대시보드 시작 | `streamlit run app/dashboard.py` |

대시보드는 http://localhost:8501 에서 열립니다.

## 6. 데이터베이스 백업

`backup_windows.bat`을 실행하면 다음이 백업됩니다.

- `data\stock_agent.db` → `backups\stock_agent_YYYYMMDD_HHMMSS.db`
- `reports\output` 폴더가 있으면 → `backups\reports_output_YYYYMMDD_HHMMSS\`

백업은 정기적으로 실행하는 것을 권장합니다. DB 파일(`*.db`)은 Git에 커밋되지 않으므로
(`.gitignore` 참조), 로컬 백업이 유일한 복구 수단입니다.
자세한 내용은 [docs/ACTIONS_PERSISTENCE.md](ACTIONS_PERSISTENCE.md)를 참조하세요.

## 7. 작업 스케줄러로 매일 자동 모니터링

Windows 작업 스케줄러(Task Scheduler)를 이용해 매일 정해진 시간에
데이터 업데이트를 자동 실행할 수 있습니다. 아래는 매일 16:30에
`start_windows.bat`을 실행하는 예시입니다 (관리자 권한 명령 프롬프트에서 실행).

```cmd
schtasks /create /tn "AI Stock Agent Daily" /tr "C:\경로\ai-stock-agent\start_windows.bat" /sc daily /st 16:30
```

- `/tn`: 작업 이름
- `/tr`: 실행할 BAT 파일의 전체 경로 (본인의 실제 경로로 바꾸세요)
- `/sc daily /st 16:30`: 매일 16:30 실행
- 작업 삭제: `schtasks /delete /tn "AI Stock Agent Daily" /f`
- 작업 목록 확인: `schtasks /query /tn "AI Stock Agent Daily"`

주의: `start_windows.bat`은 대시보드(Streamlit)를 시작하므로, 스케줄러로 실행하면
백그라운드에 Streamlit 프로세스가 남을 수 있습니다. 데이터 수집만 자동으로 하고
대시보드는 직접 실행하고 싶다면, 스케줄러 작업으로 `collect`만 실행하는 별도
BAT 파일을 만드는 것을 권장합니다.

## 8. 문제 해결

| 증상 | 확인 사항 |
| --- | --- |
| `py`를 찾을 수 없음 | Python 재설치 시 "Add python.exe to PATH" 체크 |
| `.venv`를 찾을 수 없음 | `install_windows.bat`을 먼저 실행 |
| 의존성 설치 실패 | `logs\install.log` 확인, 인터넷 연결 확인 |
| 대시보드가 열리지 않음 | `logs\dashboard.log` 확인, 8501 포트 충돌 여부 확인 |
| 데이터 업데이트 실패 | `logs\collect.log` 확인 (네트워크 문제일 수 있으며, 대시보드는 기존 데이터로 계속 동작합니다) |
| `git pull` 실패 | `logs\update.log` 확인, 로컬 변경 사항이 있으면 먼저 커밋하거나 stash |
