# AI Stock Investment Agent

한국 및 미국 주식시장을 분석하는 AI 주식 투자 에이전트입니다. GitHub 오픈소스
(yfinance, FinanceDataReader, pandas, plotly, Streamlit)를 활용해 실제 금융
데이터를 수집하고, 기술적·기본적 분석, 뉴스 분석, 종목 발굴, 투자 참고 신호,
백테스팅, 일일 보고서를 제공합니다.

> **투자 참고 정보입니다.** 매수·매도 판단의 근거가 될 수 있으나 수익률을
> 보장하지 않으며, 실제 매매 주문은 실행하지 않습니다. 증권계좌를 연결하지
> 않습니다.

## Phase 상태

| Phase | 상태 | 비고 |
|---|---|---|
| Phase A — AI Stock Analyst | COMPLETED | 2026-12-11 검증 완료. 단, 한국 종목 PER/PBR/EPS 수집은 BLOCKED (아래 참조) |
| Phase B — AI Stock Analysis Platform | COMPLETED | 2026-12-11 검증 완료. 10개 메뉴 대시보드, 서비스/데이터베이스 계층, HTML 보고서, 워크플로 3종, Windows BAT 포함. GitHub Actions 클라우드 실행은 푸시 후 검증 예정 |
| Phase C — AI Stock Investment Agent | COMPLETED | 2026-12-11 검증 완료. INSUFFICIENT_DATA 신호, 알림 중복 방지, Windows 알림 포함. 이메일 알림은 미설정(자격증명 필요) |

Phase C 준비 상태: **READY** — Phase B의 필수 기능과 테스트가 모두 완료되었습니다.

## 설치

```bash
git clone https://github.com/aura1190/ai-stock-agent.git
cd ai-stock-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Python 3.12 이상이 필요합니다. API 키는 기본 동작에 필요 없습니다
(yfinance, FinanceDataReader, Google News RSS는 키 없이 동작합니다).

Windows PC에서는 `install_windows.bat`을 더블클릭하면 위 과정을 자동으로
수행합니다. 자세한 내용은 `docs/WINDOWS.md`를 참조하세요.

## 실행 방법

```bash
# 1. 데이터 수집 (한국/미국 지수·종목·거시지표·뉴스 → SQLite)
python -m app.main collect

# 2. AI 질의응답
python -m app.main ask "오늘 미국 증시 상황 분석해줘"
python -m app.main ask "삼성전자 최근 주가 흐름 분석해줘"
python -m app.main ask "엔비디아의 상승 요인과 위험 요인은?"

# 3. 일일 보고서 생성 (reports/output/daily-YYYY-MM-DD.md + .html)
python -m app.main report

# 4. 종목 스크리닝 + 투자 참고 신호
python -m app.main screen

# 5. 백테스트 (자체 pandas 백테스터, 수수료·슬리피지 반영)
python -m app.main backtest AAPL
python -m app.main backtest 005930

# 6. 관심 종목 모니터링 (알림 생성)
python -m app.main monitor

# 7. 7개 에이전트 통합 보고서
python -m app.main multiagent

# 8. 테스트
python -m pytest tests/ -v

# 9. 웹 대시보드
streamlit run app/dashboard.py
```

## 대시보드 접속

```bash
streamlit run app/dashboard.py
```

브라우저에서 `http://localhost:8501`로 접속합니다. 사이드바에 10개 메뉴가
있습니다.

| 메뉴 | 내용 |
|---|---|
| 시장 현황 | KOSPI, KOSDAQ, S&P 500, NASDAQ, Dow, USD/KRW, VIX (최신값·기준일·출처) |
| 한국 주식 | 검색, 최신 종가, 등락률, 거래량, 기술적 지표, 재무 요약 |
| 미국 주식 | 검색, 최신 종가, 등락률, 거래량, 기술적 지표, 재무 요약 |
| 종목 분석 | 캔들·거래량·RSI·MACD·볼린저 차트, 기간 변경, 지표 토글, 재무·뉴스·AI 분석 |
| 종목 스크리너 | 거래량 급증, RSI 과매수/과매도, 이동평균선 돌파, 최근 상승/하락 (검색 범위는 설정된 KR 10종목 + US 10종목으로 명시) |
| 관심 종목 | 등록/삭제, 최신가, 등락률, 지표, 뉴스, 알림 |
| 뉴스 분석 | 경제 뉴스, 종목별 뉴스, 출처, 규칙 기반 요약 |
| AI 인사이트 | 자연어 질의, 데이터 기준 시각과 근거 표시 |
| 일일 보고서 | 생성된 Markdown/HTML 보고서 조회 |
| 시스템 상태 | 마지막 수집/분석 시각, API 상태, 최근 오류, 자동화 상태 |

## Windows PC 실행

Windows 10/11에서 다음 BAT 파일을 더블클릭해 사용합니다. 자세한 내용은
`docs/WINDOWS.md`를 참조하세요.

| 파일 | 용도 |
|---|---|
| `install_windows.bat` | 최초 설치 (Python 확인, venv 생성, 패키지 설치, 환경설정 확인) |
| `AI_Stock_Agent.bat` | 프로그램 실행 (더블클릭하면 대시보드 실행) |
| `start_windows.bat` | 데이터 수집 후 대시보드 실행 |
| `update_windows.bat` | GitHub에서 최신 코드 가져오기 (`git pull`) |
| `backup_windows.bat` | 로컬 DB 및 보고서 백업 |

> **Windows 실행은 이 Linux 개발 환경에서 검증할 수 없어 NOT VERIFIED
> 상태입니다.** BAT 파일은 문법·인코딩 수준까지만 확인했습니다. Windows PC에서
> 직접 실행해 확인이 필요합니다.

## 환경변수 및 API Key 설정

`.env.example`을 복사해 `.env`를 만드세요. 기본 기능은 키 없이 동작합니다.

```bash
cp .env.example .env
```

| 변수 | 용도 | 필수 |
|---|---|---|
| `NEWS_API_KEY` | NewsAPI 뉴스 추가 수집 (없으면 Google News RSS만 사용) | 아니오 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` | 이메일 알림 (Phase C) | 아니오 |
| `DATA_DIR` | 데이터 디렉터리 변경 | 아니오 |

API Key와 인증정보는 절대 코드나 Git에 저장하지 않습니다. GitHub Actions에서는
GitHub Secrets로 관리합니다.

## GitHub Actions

| 워크플로 | 일정 | 용도 |
|---|---|---|
| `tests.yml` | push/PR (main) + 수동 실행 | pytest 자동 테스트 |
| `daily.yml` | 매일 07:00 UTC (한국 16:00, 미 동부 02:00) | 데이터 수집 + 일일 보고서 생성 |
| `daily-report.yml` | 매일 07:30 UTC (한국 16:30, 미 동부 02:30) | 일일 보고서 생성 |

실행 시간은 미국 장 마감 후, 한국 장 개장 전에 맞췄습니다. Actions 실행
환경은 일회성이므로, SQLite DB 파일은 커밋하지 않고 수집 스냅샷
(`data/phase_a_snapshot.json`)과 보고서(`reports/output/`)만 커밋하며,
아티팩트로 30일간 보관합니다. 자세한 내용은
`docs/ACTIONS_PERSISTENCE.md`를 참조하세요.

**참고:** 워크플로 설정 파일은 작성·검증(YAML 파싱)했으나, 저장소에 푸시한
뒤의 실제 클라우드 실행은 아직 검증하지 않았습니다.

## 프로젝트 구조

```
ai-stock-agent/
├── app/
│   ├── main.py          # CLI 진입점
│   ├── dashboard.py     # Streamlit 대시보드 (사이드바 10개 메뉴 라우터)
│   └── pages/           # 메뉴별 페이지 모듈
├── data/
│   ├── collectors/      # market.py (FDR/yfinance), news.py (RSS/NewsAPI)
│   ├── storage/         # db.py (SQLite, 중복 방지)
│   └── economic_calendar.py / economic_calendar.json  # 경제 일정 (사용자 편집, 기본 비어 있음)
├── database/            # models.py, repository.py, manager.py (마이그레이션·백업)
├── services/            # market/stock/analysis/news 서비스 (캐시·폴백)
├── analysis/
│   ├── technical.py     # SMA/EMA/RSI/MACD/볼린저/거래량MA/ATR (순수 pandas)
│   ├── fundamental.py   # 기업 재무 분석
│   ├── market.py        # 시장 요약
│   └── backtest.py      # 자체 백테스터 (수수료·슬리피지 반영)
├── agents/
│   ├── analyst.py       # AI 질의응답 (수집 데이터 기반)
│   ├── multi_agent.py   # Market/Technical/Fundamental/News/Screening/Risk/Report
│   ├── screening.py     # 종목 발굴 + 투자 참고 신호 (INSUFFICIENT_DATA 포함)
│   └── monitoring.py    # 관심 종목 모니터링·알림 (24시간 중복 방지)
├── automation/
│   ├── scheduler.py     # 스케줄러 (일일 수집·보고서)
│   └── notifier.py      # Windows 알림 (plyer/win10toast, 미지원 OS는 로그)
├── reports/
│   ├── generator.py     # 일일 보고서 생성 (Markdown)
│   ├── daily_report.py  # HTML 보고서 생성
│   └── templates/       # HTML 보고서 템플릿
├── tests/               # pytest 테스트 (81건, 2026-12-11 전원 통과)
├── config/settings.py   # 종목 유니버스·설정
├── docs/                # Phase별 조사·완료 보고서, WINDOWS.md, ACTIONS_PERSISTENCE.md
├── .github/workflows/   # tests.yml, daily.yml, daily-report.yml
├── install_windows.bat / start_windows.bat / AI_Stock_Agent.bat
├── update_windows.bat / backup_windows.bat
└── requirements.txt
```

## 활용한 오픈소스 및 선정 이유

| 라이브러리 | 라이선스 | 선정 이유 |
|---|---|---|
| yfinance | Apache-2.0 | 미국 주식·지수·거시지표, 키 불필요, 적극 유지 |
| FinanceDataReader | MIT | 한국 주식 커버리지 최강, KRX 리스팅, 키 불필요 |
| pandas / numpy | BSD | 데이터 분석 표준 |
| plotly | MIT | 인터랙티브 금융 차트 |
| Streamlit | Apache-2.0 | 대시보드 구축 |
| `ta` | MIT | 테스트 교차검증용으로만 사용 |

**사용하지 않기로 한 것:** pandas-ta (상류 저장소 삭제됨), backtesting.py
(AGPL-3.0 — 웹 공개 시 소스 공개 의무 우려, 자체 백테스터로 대체),
pykrx (이 환경에서 KRX 재무 엔드포인트 동작 실패).

자세한 조사는 `docs/PHASE_A_RESEARCH.md`를 참조하세요.

## 보안

- API Key는 환경변수·GitHub Secrets로만 관리하고 `.env`는 Git에서 제외합니다.
- SQLite DB 파일(`*.db`)은 Git에 커밋하지 않습니다.
- 입력값은 파라미터 바인딩으로 처리해 SQL Injection을 방지합니다.
- 2026-12-11 pip-audit 검사 결과: `requests` 2.33.0, `lxml` 6.1.0으로
  업그레이드한 뒤 알려진 취약점 없음. (이전 버전에서 6건 발견되어 수정)

## 알려진 제한

1. **한국 종목 PER/PBR/EPS 수집 불가.** Yahoo가 해당 필드를 반환하지 않고
   pykrx도 이 환경에서 동작하지 않습니다. 해결: DART Open API 키 연동.
2. **yfinance 한국 종목 직접 조회 불가** (`005930.KS`, `^KS11` NaN).
   FinanceDataReader로 우회합니다.
3. **데이터는 종가 기준(지연)입니다.** 실시간 시세가 아닙니다.
4. **뉴스 감성 분류는 규칙 기반 휴리스틱**이며 AI 판단이 아닙니다.
5. **백테스팅 결과는 과거 성과이며 미래 수익을 보장하지 않습니다.**
6. **이메일 알림은 SMTP 자격증명이 설정된 경우에만 동작합니다.**
7. **경제 일정 자동 수집 미연동.** 전용 캘린더 API가 없어 보고서의 경제 일정
   항목은 `data/economic_calendar.json`에 직접 입력한 일정만 표시합니다.
8. **Windows 실행 미검증.** BAT 파일은 Windows PC에서 직접 확인이 필요합니다.
9. **저장소 공개 상태.** 사용자가 직접 생성한 저장소
   (`aura1190/ai-stock-agent`)는 현재 공개(public) 상태입니다. 비공개로
   바꾸려면 GitHub 저장소 설정에서 변경하세요.

## 라이선스

이 프로젝트의 코드는 MIT 라이선스입니다. 사용한 오픈소스 라이브러리의
라이선스는 각 프로젝트를 따릅니다. 데이터는 Yahoo Finance 및 KRX/Naver 등
각 제공처의 약관을 따릅니다.
