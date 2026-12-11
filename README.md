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
| Phase B — AI Stock Analysis Platform | COMPLETED | 2026-12-11 검증 완료. GitHub Actions는 설정 파일 작성 완료, 클라우드 실행은 미검증 |
| Phase C — AI Stock Investment Agent | COMPLETED | 2026-12-11 검증 완료. 이메일 알림은 미설정(자격증명 필요) |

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

## 실행 방법

```bash
# 1. 데이터 수집 (한국/미국 지수·종목·거시지표·뉴스 → SQLite)
python -m app.main collect

# 2. AI 질의응답
python -m app.main ask "오늘 미국 증시 상황 분석해줘"
python -m app.main ask "삼성전자 최근 주가 흐름 분석해줘"
python -m app.main ask "엔비디아의 상승 요인과 위험 요인은?"

# 3. 일일 보고서 생성 (reports/output/daily-YYYY-MM-DD.md)
python -m app.main report

# 4. 종목 스크리닝 + 투자 참고 신호
python -m app.main screen

# 5. 백테스트 (자체 pandas 백테스터, 수수료·슬리피지 반영)
python -m app.main backtest AAPL
python -m app.main backtest 005930

# 6. 테스트
python -m pytest tests/ -v

# 7. 웹 대시보드
streamlit run app/dashboard.py
```

## 대시보드 접속

```bash
streamlit run app/dashboard.py
```

브라우저에서 `http://localhost:8501`로 접속합니다. 시장 현황, 한국/미국 분석,
종목 상세, 기술적 지표 차트, 재무 분석, 뉴스, AI 분석 결과, 관심 종목,
데이터 업데이트 상태를 제공합니다.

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

`.github/workflows/daily.yml`이 매일 07:00 UTC(한국 16:00)에 데이터 수집과
일일 보고서를 실행하고, 실행 로그를 아티팩트로 저장합니다. 수동 실행도
가능합니다 (Actions → Daily collection & report → Run workflow).
Actions 실행 환경은 일회성이므로, 수집한 데이터는 보고서 아티팩트와 커밋된
스냅샷으로 남기고 SQLite는 영속 저장소로 사용하지 않습니다.
**참고:** 설정 파일 작성은 완료했으나, 이 저장소에서의 실제 클라우드 실행은
아직 검증하지 않았습니다.

## 프로젝트 구조

```
ai-stock-agent/
├── app/
│   ├── main.py          # CLI 진입점
│   └── dashboard.py     # Streamlit 대시보드
├── data/
│   ├── collectors/      # market.py (FDR/yfinance), news.py (RSS/NewsAPI)
│   └── storage/         # db.py (SQLite, 중복 방지)
├── analysis/
│   ├── technical.py     # SMA/EMA/RSI/MACD/볼린저/거래량MA/ATR (순수 pandas)
│   ├── fundamental.py   # 기업 재무 분석
│   ├── market.py        # 시장 요약
│   └── backtest.py      # 자체 백테스터 (수수료·슬리피지 반영)
├── agents/
│   ├── analyst.py       # AI 질의응답 (수집 데이터 기반)
│   ├── multi_agent.py   # Market/Technical/Fundamental/News/Screening/Risk/Report
│   └── screening.py     # 종목 발굴 + 투자 참고 신호
├── reports/
│   └── generator.py     # 일일 보고서 생성
├── automation/
│   └── scheduler.py     # 스케줄러 (일일 수집·보고서)
├── tests/               # pytest 테스트
├── config/settings.py   # 종목 유니버스·설정
├── docs/                # Phase별 조사·완료 보고서
├── .github/workflows/   # GitHub Actions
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

## 알려진 제한

1. **한국 종목 PER/PBR/EPS 수집 불가.** Yahoo가 해당 필드를 반환하지 않고
   pykrx도 이 환경에서 동작하지 않습니다. 해결: DART Open API 키 연동.
2. **yfinance 한국 종목 직접 조회 불가** (`005930.KS`, `^KS11` NaN).
   FinanceDataReader로 우회합니다.
3. **데이터는 종가 기준(지연)입니다.** 실시간 시세가 아닙니다.
4. **뉴스 감성 분류는 규칙 기반 휴리스틱**이며 AI 판단이 아닙니다.
5. **백테스팅 결과는 과거 성과이며 미래 수익을 보장하지 않습니다.**
6. **이메일 알림은 SMTP 자격증명이 설정된 경우에만 동작합니다.**

## 라이선스

이 프로젝트의 코드는 MIT 라이선스입니다. 사용한 오픈소스 라이브러리의
라이선스는 각 프로젝트를 따릅니다. 데이터는 Yahoo Finance 및 KRX/Naver 등
각 제공처의 약관을 따릅니다.
