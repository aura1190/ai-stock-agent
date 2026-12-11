# Phase A — 오픈소스 라이브러리 조사 (2026-12-11 확인)

웹 검색 및 GitHub 페이지 직접 확인 기준. 최신 릴리스는 설치 시 PyPI에서 재확인할 것.

| 라이브러리 | Repo URL | 주요 기능 | 최근 업데이트 | 라이선스 | 설치 | API/데이터 제한 | 유지 상태 |
|---|---|---|---|---|---|---|---|
| yfinance | https://github.com/ranaroussi/yfinance | Yahoo Finance 주가·재무·옵션·스크리너 | 1.8.0 (2026-08 릴리스 계열), 마지막 푸시 2026-11 | Apache-2.0 | `pip install yfinance` | API 키 불필요. 비공식 Yahoo API. 과다 요청 시 429. 분봉 60일, 1분봉 7일 제한 | 적극 유지 중 |
| FinanceDataReader | https://github.com/FinanceData/FinanceDataReader | KRX·NASDAQ·NYSE 종목 리스팅, 주가·지수·환율·FRED·ECOS | PyPI 0.9.208 (2026-05~12) | MIT | `pip install finance-datareader` | API 키 불필요. 크롤러 방식이라 상류 소스 변경에 취약 | 유지 중 (릴리스 빈도 낮음) |
| pandas | https://github.com/pandas-dev/pandas | DataFrame·시계열 분석 표준 | 3.1.2 (2026-11-30) | BSD-3-Clause | `pip install pandas` | 제한 없음. pandas 3.x는 NumPy 2 필수 | 적극 유지 중 |
| numpy | https://github.com/numpy/numpy | 수치·배열 연산 기반 | 2.5.5 (2026-11-15) | BSD-3-Clause | `pip install numpy` | 제한 없음 | 적극 유지 중 |
| pandas-ta | https://github.com/twopirllc/pandas-ta | 130+ 기술지표 | 마지막 PyPI 0.4.71b0 (2025-09). **저장소가 404로 삭제됨** | MIT | 설치 금지 | 소스 저장소·문서 소실, 공급망 우려 | **유지 중단 — 사용 금지** |
| pandas-ta-classic | https://github.com/xgboosted/pandas-ta-classic | pandas-ta 포크, 224개 지표 | 0.8.32 (2026-09-14) | MIT | `pip install pandas-ta-classic` | 제한 없음 | 유지 중 (대안 후보) |
| ta | https://github.com/bukosabino/ta | 순수 pandas 기술지표 | 0.11.0 (2023-11) 이후 릴리스 없음 | MIT | `pip install ta` | 제한 없음 | 휴면 상태 (테스트 교차검증용으로만 사용) |
| plotly | https://github.com/plotly/plotly.py | 인터랙티브 차트, 캔들 차트 | 7.2.0 (2026-11-24) | MIT | `pip install plotly` | 제한 없음. 정적 이미지 내보내기는 kaleido 별도 필요 | 적극 유지 중 |
| backtesting.py | https://github.com/kernc/backtesting.py | 단일 종목 백테스트, 성과 통계 | 0.6.6 (2026-07-22) | **AGPL-3.0** | `pip install backtesting` | 데이터 소스 없음, OHLCV 입력 | 유지 중이나 둔화 |
| Streamlit | https://github.com/streamlit/streamlit | Python 스크립트만으로 대시보드 | 1.68.0 (2026-12-01) | Apache-2.0 | `pip install streamlit` | 제한 없음. 릴리스 잦아 버전 고정 권장 | 적극 유지 중 |
| pykrx | https://github.com/sharebook-kr/pykrx | KRX 시세·재무(PER/PBR) | 2026년 확인 | MIT | `pip install pykrx` | KRX 크롤링 기반 | **이 환경에서 동작하지 않음 (아래 참조)** |

## 선정 결정

- **채택: pandas + numpy + FinanceDataReader + yfinance + plotly + Streamlit**
- **기술지표: 순수 pandas 직접 구현** (`analysis/technical.py`). pandas-ta 원본이 삭제되어 사용 불가하고, 직접 구현이 공식을 검증 가능하게 하며 의존성을 줄인다. `ta` 라이브러리는 테스트 교차검증용으로만 사용한다.
- **백테스팅: backtesting.py 미사용 (AGPL-3.0).** 웹 서비스로 공개 시 소스 공개 의무가 발생할 수 있어, pandas 기반 자체 백테스터(`analysis/backtest.py`, Phase C)를 구현한다.
- **데이터 전략:** 한국 주식은 FinanceDataReader 1순위, 미국·글로벌은 yfinance 1순위, 서로 폴백. yfinance는 429 대응을 위해 지연·재시도를 넣었다.

## 직접 실행 테스트 결과 (2026-12-11, 이 VM)

- FinanceDataReader KRX 리스팅: 2,876행 성공. 삼성전자(005930) 2026-12-11 종가 179,500원 수집 성공.
- yfinance 미국: ^GSPC, ^IXIC, ^DJI, ^VIX, ^TNX, KRW=X, AAPL, NVDA 등 수집 성공.
- yfinance 한국 종목(`005930.KS`, `^KS11`): NaN/타임아웃 — 한국은 FinanceDataReader를 쓴다.
- pykrx `get_market_fundamental`: KRX 엔드포인트가 비-JSON 응답을 반환해 실패. **한국 PER/PBR/EPS는 이 환경에서 수집 불가**로 기록한다. Yahoo도 한국 종목의 PER/PBR을 반환하지 않는다(시가총액은 반환). 한국 재무지표는 DART 공시 직접 조회가 필요하며 Phase A 범위 밖이다.
