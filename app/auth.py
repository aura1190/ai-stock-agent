"""Optional dashboard password gate. Set DASHBOARD_PASSWORD_HASH=sha256 hex.
Generate: python -c "import hashlib,getpass;print(hashlib.sha256(getpass.getpass().encode()).hexdigest())"
If unset, dashboard stays open (local use) but shows a warning — set it before
 exposing via Cloudflare Tunnel. No order controls are exposed in the UI."""
from __future__ import annotations
import hashlib, hmac, os
def password_ok(candidate, expected_hash=None):
    expected=(expected_hash or os.environ.get("DASHBOARD_PASSWORD_HASH","")).strip().lower()
    if not expected: return True
    return hmac.compare_digest(hashlib.sha256(candidate.encode()).hexdigest(),expected)
def require_login(st):
    if not os.environ.get("DASHBOARD_PASSWORD_HASH"):
        st.warning("DASHBOARD_PASSWORD_HASH 미설정: 터널 공개 전 비밀번호를 설정하세요."); return True
    if st.session_state.get("authenticated"): return True
    pw=st.text_input("대시보드 비밀번호",type="password")
    if st.button("로그인"):
        if password_ok(pw): st.session_state["authenticated"]=True; st.rerun()
        else: st.error("비밀번호가 올바르지 않습니다.")
    return False
