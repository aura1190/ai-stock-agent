# 남은 항목 설정 가이드 (2026-12-16 점검)

실제 매매 주문은 실행하지 않으며, 이 문서는 설정 방법만 정리한다.
자격증명 값은 이 문서나 Git에 적지 않는다.

## 1. GitHub 워크플로 업로드 — 차단됨

- 로컬 파일 4개: `.github/workflows/daily.yml`, `daily-report.yml`,
  `tests.yml`, `instagram-daily.yml` (YAML 파싱 정상 확인)
- 원격 `aura1190/ai-stock-agent` main 최신 커밋은 `28fed16`이며
  `.github/workflows`가 원격에 없음을 확인했다.
- 2026-12-16에 Muse GitHub 연동으로 4개 파일 푸시를 시도했으나
  `403 Resource not accessible by integration`으로 거절됐다.
  Muse GitHub App에 워크플로 파일 쓰기 권한이 없는 것으로 보인다.
- 카드 이미지(JPG 등 바이너리)는 연동 푸시가 UTF-8 텍스트 전용이라
  올릴 수 없다. 로컬 카드 38장, 릴스 포함 약 15MB가 미푸시 상태이다.
- 사용자가 직접 하는 방법 (둘 중 하나):
  1. PC에서 저장소를 클론한 뒤 로컬 프로젝트의 `.github/workflows/`
     4개 파일을 복사해 커밋·푸시한다.
  2. github.com에서 저장소 → Add file → Upload files로
     `.github/workflows/` 경로에 4개 파일을 올린다.
- 업로드 후 Actions 탭에서 Tests 워크플로가 도는지 확인한다.
  daily 계열은 매일 07:00/07:30 UTC에 자동 실행된다.
  NEWS_API_KEY와 DART_API_KEY를 Actions 수집에서도 쓰려면 Settings →
  Secrets and variables → Actions에 같은 이름으로 등록한다
  (`daily.yml` 수집 단계가 두 값을 환경변수로 받는다. 없어도 기본
  동작은 된다). SMTP 값은 워크플로에 연결돼 있지 않으며, 이메일
  알림은 로컬 `.env` 기준으로만 동작한다.

## 2. DART API 키 — 연동 코드 완료, 키 발급·입력만 남음

- 연동 코드는 구현돼 있다 (`data/collectors/dart.py`). 수집·분석 시
  한국 종목 quote에서 PER/PBR/EPS가 비어 있으면 최신 사업보고서
  (연결 CFS 우선, 없으면 OFS)의 기본주당이익·자본총계 등으로 채운다.
  PER은 현재가/EPS, PBR은 시가총액/자본총계 기준이다. 키가 없으면
  이 단계는 조용히 건너뛰고 기존 동작 그대로이다.
- 남은 사용자 단계:
  1. https://opendart.fss.or.kr 회원가입 → 인증키 신청/관리에서
     API 키 발급 (무료).
  2. 프로젝트 루트 `.env`에 `DART_API_KEY=<발급키>` 한 줄 추가
     (`.env.example` 참고, `.env`는 커밋되지 않음).
     GitHub Actions에서도 쓰려면 Secrets에 같은 이름으로 등록한다.
- 확인 방법:
  - `.venv/bin/python scripts/check_integrations.py` — 설정 여부만
    표시하고 네트워크 호출은 하지 않는다.
  - `.venv/bin/python scripts/check_integrations.py --dart 005930` —
    실제 DART 조회로 EPS 등과 사업연도를 확인한다
    (`--price <현재가>`를 붙이면 PER/PBR까지 계산한다).

## 3. SMTP 이메일 알림 — 발송 코드 완료, 설정값 입력만 남음

- 발송 코드는 구현돼 있다 (`automation/email_alerts.py`). 모니터링
  (`check_watchlist`, `python -m app.main monitor`)에서 새 알림이
  생기면 실행당 요약 메일 1통을 보낸다. 설정이 없으면 발송하지 않고
  대시보드 알림만 동작한다.
- 남은 사용자 단계: 프로젝트 루트 `.env`에 아래 값을 입력한다
  (Git 커밋 금지).
  - `SMTP_HOST` 예: smtp.gmail.com
  - `SMTP_PORT` 예: 587 (465는 SSL, 그 외는 STARTTLS)
  - `SMTP_USER` 발송 계정 주소
  - `SMTP_PASSWORD` 계정 비밀번호가 아닌 앱 비밀번호 권장
    (Gmail은 2단계 인증 후 앱 비밀번호 발급)
  - `ALERT_EMAIL_TO` 알림 받을 주소 (쉼표로 여러 명 가능)
- 확인 방법:
  - `.venv/bin/python scripts/check_integrations.py` — 누락된 변수
    이름만 표시하고 메일은 보내지 않는다.
  - `.venv/bin/python scripts/check_integrations.py --send-test-email`
    — 테스트 메일 1통을 실제로 보내 수신을 확인한다.

## 4. Windows 실행 확인 — 이 환경에서 검증 불가

BAT 5종 점검 결과 (문법·인코딩·경로 수준):
- `install_windows.bat`: py 확인 → .venv 생성 → pip 설치 →
  .env 복사 → Streamlit 임포트 검증 순서 정상.
- `AI_Stock_Agent.bat`: .venv 확인 후 대시보드 실행, 로그 기록 정상.
- `start_windows.bat`: collect 실패 시에도 대시보드 계속 시작.
- `update_windows.bat`: git pull 후 의존성 재설치.
- `backup_windows.bat`: DB와 reports/output 백업, PowerShell 타임스탬프.
- 전부 UTF-8 BOM + chcp 65001이라 한글 깨짐 방지 설정이 있다.

사용자 확인 순서:
1. Python 3.12 설치 시 "Add python.exe to PATH" 체크, Git 설치.
2. 저장소 클론 또는 ZIP 해제 후 `install_windows.bat` 더블 클릭,
   "설치 성공!" 확인. 실패 시 `logs\install.log` 확인.
3. `start_windows.bat` 실행 후 브라우저에서 http://localhost:8501 접속,
   대시보드 표시 확인.
4. 종료는 실행 창에서 Ctrl+C. 이후에는 `AI_Stock_Agent.bat`만으로 실행.
5. 문제가 있으면 `logs\` 폴더 로그 내용을 공유하면 수정할 수 있다.
