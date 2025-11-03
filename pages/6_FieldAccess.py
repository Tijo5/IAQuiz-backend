# pages/6_FieldAccess.py
import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Fields (Open / Closed toggle)", layout="wide")
st.header("Fields — Open for everyone / Closed (members-only)")

sb = get_supabase()

def load_fields():
    r = sb.table("fields").select(
        "id, name_en, name_fr, name_ar, sort_order, open_for_all, replay_version"
    ).order("sort_order").execute()
    return r.data or []

def set_field_open(field_id: str, is_open: bool):
    return sb.table("fields").update({"open_for_all": bool(is_open)}).eq("id", field_id).execute()

def bump_replay_version(field_id: str):
    cur = sb.table("fields").select("replay_version").eq("id", field_id).single().execute().data
    ver = int((cur or {}).get("replay_version") or 1) + 1
    return sb.table("fields").update({"replay_version": ver}).eq("id", field_id).execute()

with st.container(border=True):
    st.caption(
        "Toggle a field to **OPEN** (everyone can access all 10 quizzes) or **CLOSED** "
        "(only users with plan=closed get full access). "
        "Use **Reset retakes** to let everyone replay quizzes in that field (scores keep accumulating)."
    )
    rows = load_fields()
    if not rows:
        st.info("No fields yet.")
    else:
        for r in rows:
            with st.container(border=True):
                c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1.2, 0.8, 0.8])
                with c1:
                    st.markdown(f"**{r['name_en']}**")
                    st.caption(f"ID: `{r['id']}` • order {r.get('sort_order') or 0}")
                with c2:
                    st.caption("FR")
                    st.write(r["name_fr"])
                with c3:
                    st.caption("AR")
                    st.write(r["name_ar"])
                with c4:
                    is_open_now = bool(r.get("open_for_all"))
                    new_val = st.toggle("OPEN", value=is_open_now, key=f"open_{r['id']}")
                    if new_val != is_open_now:
                        set_field_open(r["id"], new_val)
                        st.success("Saved")
                        st.rerun()
                with c5:
                    st.caption("Retakes")
                    st.write(f"v{int(r.get('replay_version') or 1)}")
                    if st.button("Reset retakes", key=f"reset_{r['id']}"):
                        bump_replay_version(r["id"])
                        st.success("Retakes reset for this field")
                        st.rerun()

st.divider()
colA, colB, colC = st.columns([1,1,1])
with colA:
    if st.button("Set ALL fields to OPEN"):
        for r in load_fields():
            set_field_open(r["id"], True)
        st.success("All fields set to OPEN")
        st.rerun()
with colB:
    if st.button("Set ALL fields to CLOSED"):
        for r in load_fields():
            set_field_open(r["id"], False)
        st.warning("All fields set to CLOSED")
        st.rerun()
with colC:
    if st.button("Reset retakes for ALL fields"):
        for r in load_fields():
            bump_replay_version(r["id"])
        st.success("Retakes reset for ALL fields")
        st.rerun()
