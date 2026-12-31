# pages/6_FieldAccess.py
import streamlit as st
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password
from utils.auth import require_admin_password

st.set_page_config(page_title="Fields (Open / Closed toggle)", layout="wide")

require_admin_password()
st.header("Fields — Open for everyone / Closed (members-only)")

sb = get_supabase()

# ---------- cache & helpers ----------
@st.cache_data(ttl=60)
def load_fields():
    r = (
        sb.table("fields")
        .select("id,name_en,name_fr,name_ar,sort_order,open_for_all,replay_version")
        .order("sort_order")
        .execute()
    )
    return r.data or []

def clear_fields_cache():
    load_fields.clear()

def set_field_open(field_id: str, is_open: bool):
    return sb.table("fields").update({"open_for_all": bool(is_open)}).eq("id", field_id).execute()

def set_all_fields_open(field_ids: list[str], is_open: bool):
    if not field_ids:
        return None
    return sb.table("fields").update({"open_for_all": bool(is_open)}).in_("id", field_ids).execute()

def bump_replay_version(field_id: str, current_version: int):
    new_ver = int(current_version or 1) + 1
    return sb.table("fields").update({"replay_version": new_ver}).eq("id", field_id).execute()

# ---------- UI ----------
c_cap, c_ref = st.columns([4, 1])
with c_cap:
    st.caption(
        "Toggle a field to **OPEN** (everyone can access all 10 quizzes) or **CLOSED** "
        "(only users with `plan = closed` get full access, Quiz 1 remains free). "
        "Use **Reset retakes** to bump `replay_version` so everyone can replay quizzes in that field."
    )
with c_ref:
    if st.button("Refresh", use_container_width=True):
        clear_fields_cache()
        st.rerun()

rows = load_fields()

if not rows:
    st.info("No fields yet.")
    st.stop()

with st.container(border=True):
    for r in rows:
        fid = r["id"]
        cur_ver = int(r.get("replay_version") or 1)
        is_open_now = bool(r.get("open_for_all"))

        with st.container(border=True):
            c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1.2, 0.8, 0.9])
            with c1:
                st.markdown(f"**{r.get('name_en') or '—'}**")
                st.caption(f"ID: `{fid}` • order {r.get('sort_order') or 0}")
            with c2:
                st.caption("FR")
                st.write(r.get("name_fr") or "—")
            with c3:
                st.caption("AR")
                st.write(r.get("name_ar") or "—")
            with c4:
                new_val = st.toggle("OPEN", value=is_open_now, key=f"open_{fid}")
                if new_val != is_open_now:
                    set_field_open(fid, new_val)
                    clear_fields_cache()
                    st.toast(f"{fid}: {'OPEN' if new_val else 'CLOSED'}")
                    st.rerun()
            with c5:
                st.caption(f"Retakes · **v{cur_ver}**")
                if st.button("Reset retakes", key=f"reset_{fid}", use_container_width=True):
                    bump_replay_version(fid, cur_ver)
                    clear_fields_cache()
                    st.success(f"{fid}: retakes reset to v{cur_ver + 1}")
                    st.rerun()

st.divider()
st.subheader("Bulk actions")
confirm_bulk = st.checkbox("Confirm bulk action (applies to ALL fields)", value=False)
all_ids = [r["id"] for r in rows]

colA, colB, colC = st.columns(3)
with colA:
    if st.button("Set ALL fields to OPEN", use_container_width=True, disabled=not confirm_bulk):
        set_all_fields_open(all_ids, True)
        clear_fields_cache()
        st.success("All fields set to OPEN")
        st.rerun()
with colB:
    if st.button("Set ALL fields to CLOSED", use_container_width=True, disabled=not confirm_bulk):
        set_all_fields_open(all_ids, False)
        clear_fields_cache()
        st.warning("All fields set to CLOSED")
        st.rerun()
with colC:
    if st.button("Reset retakes for ALL fields", use_container_width=True, disabled=not confirm_bulk):
        for r in rows:
            bump_replay_version(r["id"], int(r.get("replay_version") or 1))
        clear_fields_cache()
        st.success("Retakes reset for ALL fields")
        st.rerun()