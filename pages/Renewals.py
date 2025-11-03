# pages/Renewals.py
import streamlit as st
from datetime import datetime, timezone, timedelta
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Renewals (expiring soon)", layout="wide")
st.header("Renewals (expiring soon)")

sb = get_supabase()

def load_closed_users():
    """
    Prefer a view `closed_users` that already includes phone and days_left.
    Fallback: compute days_left from profiles where plan='closed'.
    """
    try:
        r = sb.table("closed_users").select("*").order("days_left", desc=False).execute()
        return r.data or []
    except Exception:
        sel = "user_id,username,first_name,last_name,phone_e164,plan_started_at,plan_expires_at"
        r = sb.table("profiles").select(sel).eq("plan", "closed").execute()
        rows = r.data or []
        out = []
        now = datetime.now(timezone.utc)
        for x in rows:
            exp = x.get("plan_expires_at")
            days_left = 999999
            if exp:
                try:
                    diff = datetime.fromisoformat(exp) - now
                    days_left = max(0, int((diff.total_seconds() + 86399)//86400))
                except Exception:
                    pass
            y = dict(x)
            y["days_left"] = days_left
            out.append(y)
        out.sort(key=lambda z: z["days_left"])
        return out

def extend(uid: str, days: int):
    p = sb.table("profiles").select("plan_started_at,plan_expires_at").eq("user_id", uid).single().execute().data
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(p["plan_started_at"]) if p and p.get("plan_started_at") else now
    exp   = datetime.fromisoformat(p["plan_expires_at"]) if p and p.get("plan_expires_at") else start
    new_exp = exp + timedelta(days=days)
    sb.table("profiles").update({
        "plan": "closed",
        "plan_started_at": start.isoformat(),
        "plan_expires_at": new_exp.isoformat()
    }).eq("user_id", uid).execute()

def revoke(uid: str):
    sb.table("profiles").update({
        "plan": "open",
        "plan_started_at": None,
        "plan_expires_at": None
    }).eq("user_id", uid).execute()

rows = load_closed_users()
if not rows:
    st.info("No CLOSED users yet.")
else:
    for u in rows:
        with st.container(border=True):
            c = st.columns([1.4, 1.0, 0.8, 1.0, 1.2, 1.0])
            with c[0]:
                st.markdown(f"**{u.get('username','—')}**")
                st.caption(f"{(u.get('first_name') or '')} {(u.get('last_name') or '')}".strip())
                st.caption(f"user_id: `{u['user_id']}`")
                if u.get("phone_e164"):
                    st.caption(f"📱 {u['phone_e164']}")

            with c[1]:
                st.markdown("**Start**")
                st.write(u.get("plan_started_at") or "—")

            with c[2]:
                st.markdown("**Days left**")
                st.write(u.get("days_left", "—"))

            with c[3]:
                st.markdown("**Expires**")
                st.write(u.get("plan_expires_at") or "—")

            with c[4]:
                st.markdown("**Actions**")
                colA, colB, colC = st.columns(3)
                if colA.button("+1m", key=f"a1_{u['user_id']}"):
                    extend(u["user_id"], 30); st.rerun()
                if colB.button("+3m", key=f"a3_{u['user_id']}"):
                    extend(u["user_id"], 90); st.rerun()
                if colC.button("Revoke (set OPEN)", key=f"rv_{u['user_id']}"):
                    revoke(u["user_id"]); st.rerun()

            with c[5]:
                st.markdown("**WhatsApp**")
                if u.get("phone_e164"):
                    wa_link = f"https://wa.me/{u['phone_e164'][1:]}"
                    st.link_button("Message on WhatsApp", wa_link)
                else:
                    st.caption("No phone")
