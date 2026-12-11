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
| `instagram-daily.yml` | 매일 07:30 UTC (한국 16:30, 미 동부 02:30) + 수동 실행 | 인스타그램 카드 생성·검증·커밋 — 한국 기준·미국 기준 두 세트 모두 (**게시 안 함**, 아래 참조) |

## Instagram 일일 카드 뉴스 (@stock.sum)

매일 시장 요약 카드 8장(1080×1350, 4:5)을 기준별로 두 세트로 만들어
인스타그램 캐러셀로 게시하는 기능입니다. 모듈은 `instagram_report/`에
있습니다. 카드 1 제목은 두 세트 모두 "오늘의 시장요약"이며, 카드에는
기준일·출처 표시가 없고 세트 라벨("한국 기준" / "미국 기준")도
표시되지 않습니다(2026-12-11 사용자의 요청으로 오른쪽 상단 라벨 삭제).
모든 카드 하단 왼쪽에는 희미한 "@stock.sum" 워터마크만
작게 표시됩니다(오른쪽 아래 인스타그램 아이콘 + "stock.sum" ID는
2026-12-11 사용자의 요청으로 삭제했습니다).

**시장 엄격 분리(핵심 규칙): 한국 기준 세트에는 한국 시장 내용만,
미국 기준 세트에는 미국 시장 내용만 들어갑니다.** 한 세트에 다른
시장의 지수·종목·뉴스·매크로가 하나라도 들어가면 검증이 실패합니다.

| 카드 | 한국 기준 세트 | 미국 기준 세트 |
|---|---|---|
| 1 | 오늘의 시장요약 (KOSPI, KOSDAQ, 원/달러) | 오늘의 시장요약 (S&P 500, NASDAQ, Dow, VIX, 미국 10년 금리) |
| 2 | 한국 주요 지수 (KOSPI, KOSDAQ — 1일 수치 없음, 5일·20일 바는 숫자 있음, 원/달러) | 미국 주요 지수 (S&P 500, NASDAQ, Dow — 1일 수치 없음, 5일·20일 바는 숫자 있음, VIX, 미국 10년 금리) |
| 3 | 관심 종목 5선 — 한국 종목만 (종가, 등락률, 변형 A: RSI·MACD + 쉬운 설명 / 변형 B: 5일·20일 변동률) | 관심 종목 5선 — 미국 종목만 (종가, 등락률, 변형 A: RSI·MACD + 쉬운 설명 / 변형 B: 5일·20일 변동률) |

| 세트 | 기준 |
|---|---|
| 한국 기준 (`--set kr`) | 보고일 한국 종가(15:30 KST). KOSPI·KOSDAQ·한국 종목·원/달러만 수집. 뉴스 미수집. |
| 미국 기준 (`--set us`) | 어제 미국 종가(보고일 이전 마지막 미국 장 종가, 16:00 EST). S&P 500·NASDAQ·Dow·미국 종목·VIX·미국 10년 금리·미국 뉴스만 수집. 당일 미국 장 마감 전에도 만들 수 있습니다. |

데이터는 기존 수집기(FinanceDataReader, yfinance, Google News RSS)와
기술적 지표(`analysis/technical.py`)를 재사용합니다. 누락된 값은
"데이터 없음"으로 표시합니다. 장중 스냅샷은 사용하지 않습니다. 각 값의
기준일은 실행 로그(`instagram_report/runs/<날짜>/<kr|us>/validation.json`의
`data_basis`)에만 기록하고 카드에는 표시하지 않습니다. 두 세트는 기준이
다른 값은 실제로 다르게 수집하며, 같은 숫자를 복사하지 않습니다. 검증은
지수 기준일을 세트별로 엄격히 대조합니다(한국 기준 세트에 미국 종가
날짜가 들어가거나 그 반대면 검증 실패).

**카드 디자인:** 다크 네이비 기반(#0A1930), 금색 액센트, 1080×1350.
정보 구성은 @apt_lap 계정의 인포그래픽 스타일을 참고했습니다(스타일만
참고 — 이미지·문구·자산을 복사하지 않음). 큰 헤드라인을 히어로로 두고,
관심 종목은 순위형 행(01/02/03/04/05 + 종목명 + 종가 + 등락률), 주요 지수는
변화율 바 차트(양 세트 모두 1일 수치 없음, 5일·20일 바는 숫자 있음)와
방향별 액센트 바, 섹션 제목 앞에는 작은
금색 사각 마커를 사용합니다. 모든 카드 하단 왼쪽에는 작은 "@stock.sum"
워터마크만 표시됩니다. 캡션도 같은 구조를 따릅니다(이모지 섹션
헤더, 🔵 핵심 수치, 📌 관심 종목, ▪️ 불릿, 해시태그는 세트별).

```bash
# 두 세트 모두 생성·검증 (게시 안 함, 기본 변형 A)
python -m instagram_report.run --date 2026-12-11 --set all --dry-run
# 변형 B (RSI/MACD 제거)도 같은 데이터로 생성
python -m instagram_report.run --date 2026-12-11 --set all --dry-run --variant b
# 한국 기준 세트만 / 미국 기준 세트만
python -m instagram_report.run --date 2026-12-11 --set kr --dry-run
python -m instagram_report.run --date 2026-12-11 --set us --dry-run
# 또는 환경변수 INSTAGRAM_DRY_RUN=1

# 검증 후 실제 게시 (Muse instagram-cli 사용, @stock.sum)
python -m instagram_report.run --date 2026-12-11 --set kr --post
python -m instagram_report.run --date 2026-12-11 --set us --post
```

**두 가지 변형 (`--variant a|b`, 기본값 `a`):** 카드 1의 히어로 헤드라인
아래 금색 밑줄 바는 두 변형 모두에서 제거했습니다.
- **변형 A (쉬운 설명):** RSI·MACD 히스토그램 내용을 유지하되, 각 지표
  뒤에 짧은 쉬운 한국어 설명을 붙입니다. RSI 70 이상은 "단기간 많이 오른
  상태(과열에 가까움)", 30 이하는 "단기간 많이 떨어진 상태", 그 사이는
  "어느 한쪽으로 치우치지 않은 보통 수준"이며, MACD 히스토그램 양수는
  "단기 흐름이 위쪽을 향하고 있음", 음수는 "단기 흐름이 아래쪽을 향하고
  있음"입니다. 기존 "중립 구간", "모멘텀 우세" 같은 설명 없는 전문용어
  문구는 제거했습니다.
- **변형 B (제거):** RSI·MACD 히스토그램 내용을 카드에서 완전히 제거하고,
  빈 공간은 이미 수집한 데이터로만 채웁니다. 카드 3은 종목별 5일·20일
  변동률로 채웁니다. 최근 20일·60일 평균
  가격은 카드에 표시하지 않습니다. 새 데이터를 만들지 않습니다. 관심
  종목은 두 변형 모두 5개입니다.
- **카드 2 (양 세트):** 주요 지수 옆의 1일 수치는 삭제했습니다.
  1일 바 행은 없고, 5일 바는 20일 바처럼 옆에 숫자를 표시합니다.
  카드 1의 "그 외 주요 지수" 패널과 "시장 온도" 패널(VIX·미국 10년 금리)의
  1일/5일 수치는 별도 항목이라 그대로 둡니다.
- **카드 4 삭제:** 마지막 카드(주요 리스크 요인)는 2026-12-11에 아예
  삭제했습니다. 각 세트는 카드 1~3, 총 3장으로 구성됩니다.

게시 전 검증(`instagram_report/validate.py`)이 카드의 모든 수치를
수집 데이터와 다시 대조하고, 매수·매도 추천 및 수익 보장 문구를 검사합니다.
검증 실패 시 게시가 중단됩니다. 동일 날짜·동일 세트·동일 내용의 중복 게시는
`instagram_report/posted_log.json`(날짜+세트+내용 해시)으로 차단합니다.
카드와 검증 로그는 `instagram_report/cards/<날짜>/variant-<a|b>/<kr|us>/`,
`instagram_report/runs/<날짜>/variant-<a|b>/<kr|us>/`에 저장되며, 두 세트
요약은 `instagram_report/runs/<날짜>/variant-<a|b>/validation.json`에
있습니다. 변형 A 검증은 RSI 수치와 쉬운 설명 문구가 카드에 있는지 확인하고,
변형 B 검증은 카드에 RSI/MACD 내용과 20일·60일 평균 가격 표시가 전혀
없는지, 관심 종목이 5개인지, 카드 2의 지수 옆에 1일 수치가 없는지
(5일·20일 바 모두 숫자 있음) 확인합니다(반대 변형으로 검증하면 실패합니다).
각 세트는 3장으로 구성되며, 카드 4는 존재하지 않습니다. 기존 `cards/<날짜>/<kr|us>/` 경로의 카드는 변형 도입
전 기준본으로 그대로 남아 있습니다.

> **중요 — GitHub Actions 자동 게시 불가:** `instagram-daily.yml`은 카드
> 생성·검증·커밋까지만 수행하고 게시하지 않습니다. Muse의 `instagram-cli`는
> 사용자의 Muse 연결 인스타그램 세션이 필요해 Actions 안에서 실행할 수
> 없고, stock.sum 계정은 개인 계정이라 Instagram Graph API 자동 게시도
> 현재 불가능합니다(전문가 계정 전환 + Facebook 페이지 연결 + Meta 개발자
> 앱과 장기 토큰이 필요). 게시 단계는 로컬 또는 Muse에서 별도로 실행해야
> 합니다.

> **면책:** 본 콘텐츠는 개인적인 정보 공유 목적으로 작성되었습니다. 유료
> 투자 자문이 아니며, 수익을 보장하지 않고, 실제 매매 주문을 실행하지
> 않습니다. 카드와 캡션 어디에도 직접적인 매수·매도 추천이나 수익 보장이
> 없습니다.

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
├── instagram_report/  # 일일 카드 뉴스: collect/cards/validate/caption/dedup/publish/run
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
