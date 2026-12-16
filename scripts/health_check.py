import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from automation.health import health_report, prune_old_files, should_alert
from config.settings import PROJECT_ROOT
if __name__=="__main__":
    r=health_report(PROJECT_ROOT)
    r["pruned_reports"]=prune_old_files(PROJECT_ROOT/"reports"/"output")
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if r["warnings"] and should_alert(PROJECT_ROOT/"data"/"health_alert_state.json","health"):
        try:
            from automation.email_alerts import send_email_alert
            send_email_alert("[AI Stock Agent] 서버 상태 경고","\n".join(r["warnings"]))
        except Exception: pass
    raise SystemExit(0 if r["ok"] else 1)
