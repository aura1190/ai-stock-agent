# GitHub Actions와 데이터 영속성

## 1. 문제: Actions 러너는 휘발성(Ephemeral)이다

GitHub Actions 러너는 워크플로우가 실행될 때마다 새로 만들어지고,
실행이 끝나면 완전히 삭제되는 일회용 가상머신입니다.
따라서 러너 안에 저장된 파일은 다음 실행으로 이어지지 않습니다.

이 프로젝트의 SQLite 데이터베이스(`data/stock_agent.db`)는
러너에서 수집(`python -m app.main collect`)할 때마다 새로 만들어지지만,
워크플로우가 끝나면 러너와 함께 사라집니다.
즉, **Actions만으로는 DB를 누적할 수 없습니다.**

## 2. 설계: DB는 커밋하지 않고, 스냅샷과 리포트만 커밋한다

이 문제를 피하기 위해 다음과 같이 설계했습니다.

| 항목 | 처리 방식 | 이유 |
| --- | --- | --- |
| `data/stock_agent.db` (`*.db`) | **절대 커밋하지 않음** (`.gitignore`에 `*.db`, `data/*.db` 지정) | 바이너리 파일이라 Git diff/병합이 안 되고, 커밋할 때마다 저장소가 비대해지며, 개인정보·로컬 상태가 섞일 수 있기 때문 |
| `data/phase_a_snapshot.json` | Actions에서 커밋 (`daily.yml`) | 수집 결과를 사람이 읽을 수 있는 JSON 스냅샷으로 남겨, 다음 실행과 로컬에서 같은 데이터를 볼 수 있게 함 |
| `reports/output/` | Actions에서 커밋 (`daily.yml`, `daily-report.yml`) | 생성된 일일 리포트를 저장소에 남겨 기록으로 보존 |
| `reports/output/` (아티팩트) | upload-artifact로 30일 보관 | 저장소에 커밋되는 것과 별개로, Actions 실행 결과물을 30일간 내려받을 수 있게 함 |

정리하면, **Git 저장소에 남는 것은 스냅샷 JSON과 리포트뿐**이며,
**DB 파일 자체는 어떤 워크플로우에서도 커밋되거나 업로드되지 않습니다.**

## 3. 로컬 DB가 Source of Truth이다

- 로컬 PC의 `data/stock_agent.db`가 누적된 전체 데이터의 원본(Source of Truth)입니다.
- Actions는 매일 새로운 러너에서 수집하고 스냅샷·리포트를 남기는 역할만 합니다.
  Actions 실행이 DB를 누적하거나 로컬 DB를 덮어쓰지 않습니다.
- 대시보드와 분석은 로컬 DB를 기준으로 동작합니다.
  Actions에서 만든 스냅샷(`data/phase_a_snapshot.json`)은 참고용이며,
  로컬 DB를 대체하지 않습니다.

## 4. 복원 및 동기화 방법

### 로컬 DB가 사라진 경우

1. `git pull`로 최신 `data/phase_a_snapshot.json`을 받습니다.
2. 스냅샷은 최근 수집 시점의 요약 데이터이므로, 전체 이력 DB를 그대로
   복원할 수는 없습니다. 이는 설계상 한계입니다.
3. `python -m app.main collect`를 실행하면 현재 시점 기준으로
   새로운 DB가 다시 만들어집니다.
4. 앞으로는 `backup_windows.bat`(Windows) 또는 수동 복사로
   `data/stock_agent.db`를 정기적으로 백업해 두는 것을 권장합니다.

### 로컬과 Actions의 데이터가 다른 경우

- 정상적인 상태입니다. 로컬 DB는 로컬에서 수집한 누적 데이터,
  Actions 스냅샷은 Actions 러너에서 수집한 해당 날짜의 데이터입니다.
- 두 데이터가 다르면 어느 한쪽이 틀린 것이 아니라, 수집 시점과 환경이
  다르기 때문입니다. 판단 기준은 로컬 DB입니다.

### 백업에서 복원하는 경우

1. 백업 파일(`backups/stock_agent_YYYYMMDD_HHMMSS.db`)을
   `data/stock_agent.db`로 복사합니다.
2. 대시보드를 다시 시작하면 복원된 DB 기준으로 동작합니다.
3. 백업 이후에 수집된 데이터는 복원 시 사라지므로, 복원 전에
   현재 DB도 백업해 두는 것이 안전합니다.
