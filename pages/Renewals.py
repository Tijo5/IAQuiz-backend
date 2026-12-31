# pages/Renewals.py
import re
from datetime import datetime, timedelta, timezone
import streamlit as st
from utils.supabase_client import get_supabase
from utils.auth import require_admin_password


st.set_page_config(page_title="Renewals (expiring soon)", layout="wide")

require_admin_password()
st.header("Renewals (expiring soon)")

sb = get_supabase()

# ---------- helpers ----------
def parse_iso_dt(dts: str | None) -> datetime | None:
    if not dts:
        return None
    try:
        dt = datetime.fromisoformat(dts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None

def fmt_date(dts: str | None) -> str:
    dt = parse_iso_dt(dts)
    return dt.strftime("%Y-%m-%d") if dt else "—"

def normalize_phone_digits(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    return digits if len(digits) >= 7 else None

@st.cache_data(ttl=30)
def load_closed_users() -> list[dict]:
    """Charge directement les comptes plan='closed' depuis profiles et calcule days_left."""
    sel = "user_id,username,first_name,last_name,phone_e164,email,plan_started_at,plan_expires_at"
    r = sb.table("profiles").select(sel).eq("plan", "closed").execute()
    rows = r.data or []

    now = datetime.now(timezone.utc)
    out = []
    for x in rows:
        exp_dt = parse_iso_dt(x.get("plan_expires_at"))
        if exp_dt is None:
            days_left = None  # accès sans date d'expiration
        else:
            diff_sec = (exp_dt - now).total_seconds()
            days_left = int(diff_sec // 86400)  # négatif si déjà expiré

        y = dict(x)
        y["days_left"] = days_left
        out.append(y)

    # Trier : les plus urgents / expirés en premier, ceux sans expiration à la fin
    out.sort(key=lambda z: (z["days_left"] is None, z["days_left"] if z["days_left"] is not None else 0))
    return out

def clear_cache():
    load_closed_users.clear()

def log_plan_audit(
    user_id: str,
    action: str,
    prev_plan: str | None,
    new_plan: str | None,
    prev_expires_at: str | None,
    new_expires_at: str | None,
    note: str | None = None,
):
    try:
        sb.table("user_plan_audit").insert({
            "user_id": user_id,
            "action": action,
            "prev_plan": prev_plan,
            "new_plan": new_plan,
            "prev_expires_at": prev_expires_at,
            "new_expires_at": new_expires_at,
            "note": note,
        }).execute()
    except Exception:
        pass

def extend(user_row: dict, days: int):
    uid = user_row["user_id"]
    now = datetime.now(timezone.utc)
    start = parse_iso_dt(user_row.get("plan_started_at")) or now
    cur_exp = parse_iso_dt(user_row.get("plan_expires_at"))
    base_exp = cur_exp if (cur_exp and cur_exp > now) else now
    new_exp = base_exp + timedelta(days=days)

    new_exp_iso = new_exp.isoformat()
    sb.table("profiles").update({
        "plan": "closed",
        "plan_started_at": start.isoformat(),
        "plan_expires_at": new_exp_iso,
    }).eq("user_id", uid).execute()

    log_plan_audit(
        user_id=uid,
        action=f"renew_{days}d",
        prev_plan="closed",
        new_plan="closed",
        prev_expires_at=user_row.get("plan_expires_at"),
        new_expires_at=new_exp_iso,
        note="Renewals page",
    )

def revoke(user_row: dict):
    uid = user_row["user_id"]
    sb.table("profiles").update({
        "plan": "open",
        "plan_started_at": None,
        "plan_expires_at": None,
    }).eq("user_id", uid).execute()

    log_plan_audit(
        user_id=uid,
        action="revoke_closed",
        prev_plan="closed",
        new_plan="open",
        prev_expires_at=user_row.get("plan_expires_at"),
        new_expires_at=None,
        note="Renewals page",
    )

# ---------- UI ----------
c_flt, c_ref = st.columns([3, 1])
with c_flt:
    filt = st.selectbox(
        "Filter",
        ["All CLOSED users", "Expired or ≤ 7 days", "Expired or ≤ 30 days", "Expired only"],
        index=0,
    )
with c_ref:
    st.write("")
    st.write("")
    if st.button("Refresh", use_container_width=True):
        clear_cache()
        st.rerun()

rows = load_closed_users()

if filt == "Expired or ≤ 7 days":
    rows = [r for r in rows if r["days_left"] is not None and r["days_left"] <= 7]
elif filt == "Expired or ≤ 30 days":
    rows = [r for r in rows if r["days_left"] is not None and r["days_left"] <= 30]
elif filt == "Expired only":
    rows = [r for r in rows if r["days_left"] is not None and r["days_left"] < 0]

if not rows:
    st.info("No matching CLOSED users.")
    st.stop()

st.caption(f"{len(rows)} user(s)")

for u in rows:
    uid = u["user_id"]
    days_left = u["days_left"]
    phone_raw = u.get("phone_e164")
    phone_digits = normalize_phone_digits(phone_raw)

    with st.container(border=True):
        c = st.columns([1.4, 0.9, 0.9, 0.9, 1.35, 0.95])
        with c[0]:
            st.markdown(f"**{u.get('username') or '—'}**")
            full = f"{(u.get('first_name') or '')} {(u.get('last_name') or '')}".strip()
            if full:
                st.caption(full)
            st.caption(f"`{uid[:8]}…`" + (f" · {phone_raw}" if phone_raw else ""))

        with c[1]:
            st.markdown("**Start**")
            st.write(fmt_date(u.get("plan_started_at")))

        with c[2]:
            st.markdown("**Days left**")
            if days_left is None:
                st.info("∞")
            elif days_left < 0:
                st.error(f"Expired ({abs(days_left)}d)")
            elif days_left <= 7:
                st.warning(f"{days_left}d")
            else:
                st.success(f"{days_left}d")

        with c[3]:
            st.markdown("**Expires**")
            st.write(fmt_date(u.get("plan_expires_at")))

        with c[4]:
            st.markdown("**Actions**")
            colA, colB, colC = st.columns(3)
            if colA.button("+1m", key=f"a1_{uid}", use_container_width=True):
                extend(u, 30)
                clear_cache()
                st.toast(f"{u.get('username')}: +30 days")
                st.rerun()
            if colB.button("+3m", key=f"a3_{uid}", use_container_width=True):
                extend(u, 90)
                clear_cache()
                st.toast(f"{u.get('username')}: +90 days")
                st.rerun()
            if colC.button("Revoke", key=f"rv_{uid}", use_container_width=True):
                revoke(u)
                clear_cache()
                st.toast(f"{u.get('username')}: set to OPEN")
                st.rerun()

        with c[5]:
            st.markdown("**WhatsApp**")
            if phone_digits:
                st.link_button("Message", f"https://wa.me/{phone_digits}", use_container_width=True)
            else:
                st.caption("No phone")