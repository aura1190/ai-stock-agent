# 서버 직접 배포 가이드 (GitHub 경유 없음, Always Free 유지)

전제: GCP project-c23d4132-b400-4194-b28, ai-stock-vm / us-west1-b, e2-micro,
pd-standard 20GB, 외부 IPv4 없음, IPv6+WARP tunnel_only, IAP SSH만 허용.
외부 IPv4 할당, 디스크 타입/크기 변경, 유료 서비스 추가를 하지 않습니다.
월 아웃바운드 1GB 한도를 위해 번들은 코드만 포함(.env/DB/미디어 제외)합니다.

## 1. 번들 만들기 (로컬)
```bash
cd ~/workspace/ai-stock-agent && .venv/bin/python scripts/make_server_bundle.py
```
출력된 tar.gz 경로와 sha256을 확인합니다.

## 2. IAP로 업로드 (PC/로컬에서, IPv4 불필요)
```bash
gcloud compute scp ai-stock-agent-server-*.tar.gz ai-stock-vm:~/ --zone=us-west1-b --tunnel-through-iap --project=project-c23d4132-b400-4194-b28
gcloud compute ssh ai-stock-vm --zone=us-west1-b --tunnel-through-iap --project=project-c23d4132-b400-4194-b28
```
## 3. 서버에서 백업 후 교체 ( .env와 data/ 보존 )
```bash
cd ~ && cp -a ai-stock-agent ai-stock-agent.bak-$(date +%Y%m%d-%H%M%S)
tar xzf ai-stock-agent-server-*.tar.gz -C /tmp
rsync -a --exclude .env --exclude data/ /tmp/ai-stock-agent/ ~/ai-stock-agent/
cd ~/ai-stock-agent && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/test_trading_health.py tests/test_backtest.py -q
.venv/bin/python scripts/health_check.py
.venv/bin/python scripts/paper_trade.py status
sudo systemctl restart ai-stock-agent-dashboard
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8501/
```
실패 시 백업 디렉터리로 되돌리고 서비스를 재시작합니다(롤백).

## 4. 보안/자원 (systemd override 예시)
```ini
# /etc/systemd/system/ai-stock-agent-dashboard.service.d/limits.conf
[Service]
MemoryMax=700M
CPUQuota=80%
```
`.env`에 DASHBOARD_PASSWORD_HASH(sha256)를 설정한 뒤 터널을 공개하세요.
실전 주문 버튼은 대시보드에 없습니다. TRADING_MODE 기본값은 paper이며,
live는 ALLOW_LIVE_TRADING=1이어도 KIS 연결 전까지 주문이 나가지 않습니다.
긴급 중지: `touch ~/ai-stock-agent/data/TRADING_HALT` (삭제하면 재개)

## 5. 상태 감시 타이머 (선택, 가벼움)
health_check.py를 systemd timer로 하루 2회 실행하면 디스크/메모리/스왑 경고 시
SMTP 설정이 있을 때만 이메일 1회(24시간 쿨다운) 발송합니다. 로그/리포트는
30일/200MB 기준으로 자동 정리됩니다.
