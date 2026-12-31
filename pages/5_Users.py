# pages/Users.py
import math
import re
from datetime import date, datetime, timedelta, timezone
import streamlit as st
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password


st.set_page_config(page_title="Users (grant/revoke CLOSED)", layout="wide")

require_admin_password()
st.header("Users (grant/revoke CLOSED access)")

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


def to_date(dts: str | None) -> date | None:
    dt = parse_iso_dt(dts)
    return dt.date() if dt else None


def normalize_phone(raw: str) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    norm = f"+{digits}"
    if not re.match(r"^\+[1-9]\d{6,14}$", norm):
        return None
    return norm


@st.cache_data(ttl=30)
def search_users(q: str, plan_filter: str, page: int, page_size: int):
    q = (q or "").strip()
    offset = (page - 1) * page_size

    sel = (
        "user_id, username, first_name, last_name, email, "
        "plan, plan_started_at, plan_expires_at, phone_e164, total_score, total_coins"
    )
    req = sb.table("profiles").select(sel, count="exact").order("created_at", desc=True)

    if plan_filter in ("open", "closed"):
        req = req.eq("plan", plan_filter)
    if q:
        req = req.or_(
            f"username.ilike.%{q}%,first_name.ilike.%{q}%,last_name.ilike.%{q}%,email.ilike.%{q}%"
        )

    res = req.range(offset, offset + page_size - 1).execute()
    rows = res.data or []
    total_count = res.count if res.count is not None else len(rows)

    # Récupère les vrais scores/coins depuis user_totals uniquement pour la page affichée
    if rows:
        uids = [r["user_id"] for r in rows if r.get("user_id")]
        totals_map: dict[str, dict] = {}
        try:
            tres = (
                sb.table("user_totals")
                .select("user_id, total_score, total_coins")
                .in_("user_id", uids)
                .execute()
            )
            for t in tres.data or []:
                totals_map[t["user_id"]] = t
        except Exception:
            pass

        for r in rows:
            t = totals_map.get(r["user_id"])
            if t:
                r["real_score"] = t.get("total_score") or 0
                r["real_coins"] = t.get("total_coins") or 0
            else:
                r["real_score"] = r.get("total_score") or 0
                r["real_coins"] = r.get("total_coins") or 0

    return rows, total_count


def clear_users_cache():
    search_users.clear()


def log_plan_audit(
    user_id: str,
    action: str,
    prev_plan: str | None,
    new_plan: str | None,
    prev_expires_at: str | None,
    new_expires_at: str | None,
    note: str | None,
):
    """Enregistre l'action dans public.user_plan_audit si la table est accessible."""
    try:
        sb.table("user_plan_audit").insert({
            "user_id": user_id,
            "action": action,
            "prev_plan": prev_plan,
            "new_plan": new_plan,
            "prev_expires_at": prev_expires_at,
            "new_expires_at": new_expires_at,
            "note": (note or "").strip() or None,
        }).execute()
    except Exception:
        pass


def set_closed_dates(
    user_row: dict,
    start_dt: datetime | None,
    exp_dt: datetime | None,
    action: str = "set_dates",
    note: str | None = None,
):
    uid = user_row["user_id"]
    start_iso = start_dt.isoformat() if start_dt else None
    exp_iso = exp_dt.isoformat() if exp_dt else None
    res = sb.table("profiles").update({
        "plan": "closed",
        "plan_started_at": start_iso,
        "plan_expires_at": exp_iso,
    }).eq("user_id", uid).execute()
    log_plan_audit(
        user_id=uid,
        action=action,
        prev_plan=user_row.get("plan"),
        new_plan="closed",
        prev_expires_at=user_row.get("plan_expires_at"),
        new_expires_at=exp_iso,
        note=note,
    )
    return res


def revoke_closed(user_row: dict, note: str | None = None):
    uid = user_row["user_id"]
    res = sb.table("profiles").update({
        "plan": "open",
        "plan_started_at": None,
        "plan_expires_at": None,
    }).eq("user_id", uid).execute()
    log_plan_audit(
        user_id=uid,
        action="revoke_closed",
        prev_plan=user_row.get("plan"),
        new_plan="open",
        prev_expires_at=user_row.get("plan_expires_at"),
        new_expires_at=None,
        note=note,
    )
    return res


def extend_months(user_row: dict, months: int, note: str | None = None):
    now = datetime.now(timezone.utc)
    start = parse_iso_dt(user_row.get("plan_started_at")) or now
    cur_exp = parse_iso_dt(user_row.get("plan_expires_at"))
    base_exp = cur_exp if (cur_exp and cur_exp > now) else now
    new_exp = base_exp + timedelta(days=30 * months)
    return set_closed_dates(user_row, start, new_exp, action=f"extend_{months}m", note=note)


def save_phone(uid: str, phone: str | None):
    return sb.table("profiles").update({"phone_e164": phone or None}).eq("user_id", uid).execute()


# ---------- UI: filters ----------
f1, f2, f3, f4 = st.columns([3, 1.1, 0.9, 0.9])
with f1:
    q = st.text_input("Search by username / first / last / email (leave empty for recent)")
with f2:
    plan_filter = st.selectbox("Filter plan", ["all", "closed", "open"], index=0)
with f3:
    page_size = st.selectbox("Per page", [20, 50, 100], index=0)
with f4:
    st.write("")
    st.write("")
    if st.button("Refresh", use_container_width=True):
        clear_users_cache()
        st.rerun()

# Réinitialise la page si un filtre change
filter_sig = f"{q}|{plan_filter}|{page_size}"
if st.session_state.get("users_filter_sig") != filter_sig:
    st.session_state["users_filter_sig"] = filter_sig
    st.session_state["users_page"] = 1

page = st.session_state.get("users_page", 1)

users, total_count = search_users(q, plan_filter, page, page_size)
total_pages = max(1, math.ceil(total_count / page_size))

if page > total_pages:
    page = total_pages
    st.session_state["users_page"] = page
    users, total_count = search_users(q, plan_filter, page, page_size)

if not users:
    st.info("No users found.")
    st.stop()

# ---------- Barre de pagination ----------
p_prev, p_info, p_next = st.columns([1, 3, 1])
with p_prev:
    if st.button("◀ Prev", disabled=(page <= 1), use_container_width=True):
        st.session_state["users_page"] = page - 1
        st.rerun()
with p_info:
    start_idx = (page - 1) * page_size + 1
    end_idx = min(page * page_size, total_count)
    st.markdown(
        f"<div style='text-align:center; padding-top:6px;'>"
        f"Page <b>{page} / {total_pages}</b> — {start_idx}–{end_idx} sur <b>{total_count}</b> user(s)"
        f"</div>",
        unsafe_allow_html=True,
    )
with p_next:
    if st.button("Next ▶", disabled=(page >= total_pages), use_container_width=True):
        st.session_state["users_page"] = page + 1
        st.rerun()

st.write("")

# ---------- Liste des utilisateurs (2 lignes aérées par carte) ----------
for u in users:
    uid = u["user_id"]
    username = u.get("username") or "—"
    full = f"{u.get('first_name') or ''} {u.get('last_name') or ''}".strip() or "—"
    email = u.get("email") or "—"
    plan = u.get("plan") or "open"
    phone_current = u.get("phone_e164") or ""
    real_score = u.get("real_score", 0)
    real_coins = u.get("real_coins", 0)

    exp_dt = parse_iso_dt(u.get("plan_expires_at"))
    days_left = (exp_dt - datetime.now(timezone.utc)).days if exp_dt else None

    start_date_val = to_date(u.get("plan_started_at"))
    exp_date_val = to_date(u.get("plan_expires_at"))

    with st.container(border=True):
        # Ligne 1 : Identité | Score/Coins | Plan | Téléphone / WhatsApp
        r1 = st.columns([2.2, 1.0, 0.9, 1.8])

        with r1[0]:
            st.markdown(f"**{username}**  ·  {full}")
            st.caption(f"{email}  ·  `{uid[:8]}…`")

        with r1[1]:
            st.caption("Score / Coins")
            st.markdown(f"**{real_score:,}** pts · **{real_coins:,}** 🪙")

        with r1[2]:
            st.caption("Plan")
            if plan == "closed":
                status_txt = f"closed ({days_left}j rest.)" if (days_left is not None and days_left >= 0) else "closed (Expiré)"
                st.success(status_txt)
            else:
                st.write("open")

        with r1[3]:
            st.caption("Phone (WhatsApp)")
            cp_inp, cp_save, cp_wa = st.columns([2.0, 1.0, 1.0])
            with cp_inp:
                phone_input = st.text_input(
                    f"phone_{uid}",
                    value=phone_current,
                    placeholder="+22244112233",
                    label_visibility="collapsed",
                    key=f"phone_inp_{uid}",
                )
            with cp_save:
                if st.button("Save", key=f"save_phone_{uid}", use_container_width=True):
                    norm = normalize_phone(phone_input)
                    if phone_input.strip() and not norm:
                        st.error("Invalid E.164")
                    else:
                        save_phone(uid, norm)
                        clear_users_cache()
                        st.success("Saved")
                        st.rerun()
            with cp_wa:
                norm_link = normalize_phone(phone_input or phone_current)
                if norm_link:
                    st.link_button("WA", f"https://wa.me/{norm_link[1:]}", use_container_width=True)

        # Ligne 2 : Dates larges | Months | Audit note | Actions
        r2 = st.columns([1.4, 1.4, 0.7, 1.4, 2.1])

        with r2[0]:
            st.caption("Start date")
            start_input = st.date_input(
                f"start_{uid}",
                value=start_date_val,
                format="YYYY-MM-DD",
                label_visibility="collapsed",
                key=f"start_inp_{uid}",
            )

        with r2[1]:
            st.caption("Expires date")
            exp_input = st.date_input(
                f"exp_{uid}",
                value=exp_date_val,
                format="YYYY-MM-DD",
                label_visibility="collapsed",
                key=f"exp_inp_{uid}",
            )

        with r2[2]:
            st.caption("Months (×30j)")
            months = st.number_input(
                f"months_{uid}",
                min_value=0,
                max_value=36,
                value=0,
                step=1,
                label_visibility="collapsed",
                key=f"months_inp_{uid}",
            )

        with r2[3]:
            st.caption("Audit note")
            note_val = st.text_input(
                f"note_{uid}",
                placeholder="WhatsApp ref / txn id",
                label_visibility="collapsed",
                key=f"note_inp_{uid}",
            )

        with r2[4]:
            st.caption("Actions")
            a1, a2, a3 = st.columns(3)
            with a1:
                if st.button("Save dates", key=f"save_dates_{uid}", use_container_width=True):
                    sdt = (
                        datetime.combine(start_input, datetime.min.time(), tzinfo=timezone.utc)
                        if start_input
                        else None
                    )
                    edt = (
                        datetime.combine(exp_input, datetime.min.time(), tzinfo=timezone.utc)
                        if exp_input
                        else None
                    )
                    set_closed_dates(u, sdt, edt, action="set_dates", note=note_val)
                    clear_users_cache()
                    st.success("Dates saved")
                    st.rerun()
            with a2:
                if st.button("Grant / Ext", key=f"grant_{uid}", use_container_width=True):
                    if months > 0:
                        extend_months(u, int(months), note=note_val)
                        st.success(f"+{months}m")
                    else:
                        now = datetime.now(timezone.utc)
                        set_closed_dates(u, now, now + timedelta(days=30), action="grant_30d", note=note_val)
                        st.info("30d")
                    clear_users_cache()
                    st.rerun()
            with a3:
                if st.button("Revoke", key=f"revoke_{uid}", use_container_width=True):
                    revoke_closed(u, note=note_val)
                    clear_users_cache()
                    st.warning("OPEN")
                    st.rerun()