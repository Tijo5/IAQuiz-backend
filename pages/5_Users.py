# pages/Users.py
import streamlit as st
from datetime import datetime, date, timedelta, timezone
from utils.supabase_client import get_supabase
import re

st.set_page_config(page_title="Users (grant/revoke CLOSED)", layout="wide")
st.header("Users (grant/revoke CLOSED access)")

sb = get_supabase()

def search_users(q: str | None):
    q = (q or "").strip()
    sel = "user_id, username, first_name, last_name, plan, plan_started_at, plan_expires_at, phone_e164"
    r = sb.table("profiles").select(sel).order("created_at", desc=True)
    if q:
        r = r.or_(f"username.ilike.%{q}%,first_name.ilike.%{q}%,last_name.ilike.%{q}%")
    return r.limit(50).execute().data or []

def set_closed_dates(uid: str, start_dt: datetime | None, exp_dt: datetime | None):
    payload = {"plan": "closed"}
    payload["plan_started_at"] = start_dt.isoformat() if start_dt else None
    payload["plan_expires_at"]  = exp_dt.isoformat() if exp_dt else None
    return sb.table("profiles").update(payload).eq("user_id", uid).execute()

def save_phone(uid: str, phone: str | None):
    return sb.table("profiles").update({"phone_e164": phone or None}).eq("user_id", uid).execute()

def revoke_closed(uid: str):
    return sb.table("profiles").update({
        "plan": "open",
        "plan_started_at": None,
        "plan_expires_at": None
    }).eq("user_id", uid).execute()

def extend_months(uid: str, months: int):
    prof = sb.table("profiles").select("plan_started_at,plan_expires_at").eq("user_id", uid).single().execute().data
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(prof["plan_started_at"]) if prof and prof.get("plan_started_at") else now
    exp   = datetime.fromisoformat(prof["plan_expires_at"]) if prof and prof.get("plan_expires_at") else start
    new_exp = exp + timedelta(days=30*months)
    return set_closed_dates(uid, start, new_exp)

def to_date(dts: str | None) -> date | None:
    if not dts: return None
    try:
        return datetime.fromisoformat(dts).date()
    except Exception:
        return None

def normalize_phone(raw: str) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    # Remove spaces and dashes, keep leading +
    raw = '+' + re.sub(r'\D', '', raw)
    raw = re.sub(r'^\++', '+', raw)
    # Basic E.164 check
    if not re.match(r'^\+[1-9]\d{6,14}$', raw):
        return None
    return raw

q = st.text_input("Search by username / first / last (leave empty to list recent)")
users = search_users(q)

if not users:
    st.info("No users found.")
else:
    for u in users:
        with st.container(border=True):
            cols = st.columns([1.25, 0.7, 1.05, 1.05, 0.9, 0.9, 1.3, 1.2])

            uid = u["user_id"]
            username = u.get("username") or "—"
            full = f"{u.get('first_name') or ''} {u.get('last_name') or ''}".strip() or "—"
            phone_current = u.get("phone_e164") or ""

            with cols[0]:
                st.markdown(f"**{username}**")
                st.caption(full)
                st.caption(f"user_id: `{uid}`")

            with cols[1]:
                st.markdown("**Plan**")
                st.write(u.get("plan") or "—")  # values: open / closed

            # Dates
            start_date_val = to_date(u.get("plan_started_at"))
            exp_date_val   = to_date(u.get("plan_expires_at"))

            with cols[2]:
                st.markdown("**Start**")
                start_input = st.date_input(
                    f"start_{uid}", value=start_date_val, format="YYYY-MM-DD",
                    label_visibility="collapsed", key=f"start_inp_{uid}"
                )
            with cols[3]:
                st.markdown("**Expires**")
                exp_input = st.date_input(
                    f"exp_{uid}", value=exp_date_val, format="YYYY-MM-DD",
                    label_visibility="collapsed", key=f"exp_inp_{uid}"
                )

            with cols[4]:
                st.markdown("**Months**")
                months = st.number_input(
                    f"months_{uid}", min_value=0, max_value=36, value=0, step=1, label_visibility="collapsed"
                )
                st.caption("Use **Save dates** for exact dates.\nThis adds N×30 days.")

            with cols[5]:
                st.markdown("**Actions**")
                if st.button("Save dates", key=f"save_dates_{uid}"):
                    sdt = datetime.combine(start_input, datetime.min.time(), tzinfo=timezone.utc) if start_input else None
                    edt = datetime.combine(exp_input,   datetime.min.time(), tzinfo=timezone.utc) if exp_input   else None
                    set_closed_dates(uid, sdt, edt)
                    st.success("Dates saved")
                    st.rerun()

                if st.button("Grant/Extend CLOSED", key=f"grant_{uid}"):
                    if months > 0:
                        extend_months(uid, int(months))
                        st.success(f"Extended by {months} month(s)")
                    else:
                        now = datetime.now(timezone.utc)
                        set_closed_dates(uid, now, now + timedelta(days=30))
                        st.info("Set CLOSED for 30 days (use Save dates for exact)")
                    st.rerun()

                if st.button("Revoke CLOSED (set OPEN)", key=f"revoke_{uid}"):
                    revoke_closed(uid)
                    st.warning("Revoked (set to OPEN)")
                    st.rerun()

            # Phone entry + save + WhatsApp link
            with cols[6]:
                st.markdown("**Phone (WhatsApp)**")
                phone_input = st.text_input(
                    f"phone_{uid}", value=phone_current, placeholder="+22244112233",
                    label_visibility="collapsed", key=f"phone_inp_{uid}"
                )
                colp1, colp2 = st.columns([1, 1])
                if colp1.button("Save phone", key=f"save_phone_{uid}"):
                    norm = normalize_phone(phone_input)
                    if phone_input and not norm:
                        st.error("Invalid phone. Use E.164 like +22244112233")
                    else:
                        save_phone(uid, norm)
                        st.success("Phone saved")
                        st.rerun()
                if (phone_current or phone_input) and normalize_phone(phone_input or phone_current):
                    number = normalize_phone(phone_input or phone_current)
                    wa_link = f"https://wa.me/{number[1:]}"
                    colp2.link_button("Open WhatsApp", wa_link)

            with cols[7]:
                st.markdown("**Notes**")
                st.text_input(
                    f"note_{uid}", placeholder="WhatsApp ref / txn id",
                    label_visibility="collapsed", key=f"note_inp_{uid}"
                )
