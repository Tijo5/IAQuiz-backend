# pages/1_Fields.py (ou le nom actuel de ton fichier Fields)
import re
import streamlit as st
from utils.supabase_client import get_supabase
from utils.auth import require_admin_password


st.set_page_config(page_title="Fields", layout="wide")
require_admin_password()
st.header("Fields")

sb = get_supabase()

# ---------- cache & helpers ----------
@st.cache_data(ttl=60)
def load_fields():
    r = sb.table("fields").select("*").order("sort_order").execute()
    return r.data or []

def clear_fields_cache():
    load_fields.clear()

def normalize_slug(raw_id: str) -> str:
    s = (raw_id or "").strip().lower()
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"[^a-z0-9_-]", "", s)
    # Nettoie les underscores / tirets en début et fin, et les doublons
    s = re.sub(r"_+", "_", s).strip("_-")
    return s

def insert_field(payload: dict):
    data = {k: (v.strip() if isinstance(v, str) else v) for k, v in payload.items()}
    return sb.table("fields").insert(data).execute()

def upsert_field(payload: dict):
    data = {k: (v.strip() if isinstance(v, str) else v) for k, v in payload.items()}
    return sb.table("fields").upsert(data).execute()

def update_field_flags(field_id: str, updates: dict):
    return sb.table("fields").update(updates).eq("id", field_id).execute()

def delete_field_cascade(field_id: str):
    """Supprime un domaine et toutes ses données liées dans le bon ordre."""
    # 1. Supprimer les attempt_answers liés aux tentatives de ce domaine
    attempts = sb.table("quiz_attempts").select("id").eq("field_id", field_id).execute().data or []
    attempt_ids = [a["id"] for a in attempts]
    if attempt_ids:
        sb.table("attempt_answers").delete().in_("attempt_id", attempt_ids).execute()

    # 2. Supprimer les tentatives
    sb.table("quiz_attempts").delete().eq("field_id", field_id).execute()

    # 3. Supprimer les questions de tous les quiz du domaine
    quizzes = sb.table("quizzes").select("id").eq("field_id", field_id).execute().data or []
    quiz_ids = [q["id"] for q in quizzes]
    if quiz_ids:
        sb.table("questions").delete().in_("quiz_id", quiz_ids).execute()

    # 4. Supprimer les quiz puis le domaine
    sb.table("quizzes").delete().eq("field_id", field_id).execute()
    sb.table("fields").delete().eq("id", field_id).execute()

# ---------- UI: list / search ----------
with st.expander("Existing fields", expanded=True):
    c_search, c_refresh = st.columns([4, 1])
    with c_search:
        search = st.text_input("Search by ID or name", placeholder="type to filter…")
    with c_refresh:
        st.write("")
        st.write("")
        if st.button("Refresh", use_container_width=True):
            clear_fields_cache()
            st.rerun()

    rows = load_fields()

    if search:
        s = search.lower().strip()
        rows = [
            r for r in rows
            if s in (r.get("id") or "").lower()
            or s in (r.get("name_en") or "").lower()
            or s in (r.get("name_fr") or "").lower()
            or s in (r.get("name_ar") or "").lower()
        ]

    if not rows:
        st.info("No fields found.")
    else:
        for r in rows:
            fid = r["id"]
            with st.container(border=True):
                st.caption(f"ID: `{fid}`")
                c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.2, 1.6])
                with c1:
                    name_en = st.text_input("EN", value=r.get("name_en") or "", key=f"en_{fid}")
                with c2:
                    name_fr = st.text_input("FR", value=r.get("name_fr") or "", key=f"fr_{fid}")
                with c3:
                    name_ar = st.text_input("AR", value=r.get("name_ar") or "", key=f"ar_{fid}")
                with c4:
                    image_url = st.text_input(
                        "Image URL",
                        value=r.get("image_url") or "",
                        placeholder="https://...",
                        key=f"img_{fid}",
                    )

                b1, b2, b3, b4, b5 = st.columns([0.8, 0.8, 1.0, 1.0, 1.2])
                with b1:
                    sort_order = st.number_input(
                        "Order",
                        value=int(r.get("sort_order") or 0),
                        step=1,
                        key=f"ord_{fid}",
                    )
                with b2:
                    replay_version = st.number_input(
                        "Replay ver.",
                        value=int(r.get("replay_version") or 1),
                        min_value=1,
                        step=1,
                        key=f"rv_{fid}",
                    )
                with b3:
                    vis_now = bool(r.get("is_visible"))
                    new_vis = st.toggle("Published", value=vis_now, key=f"vis_{fid}")
                    if new_vis != vis_now:
                        update_field_flags(fid, {"is_visible": new_vis})
                        clear_fields_cache()
                        st.toast(f"{fid}: visibility updated")
                        st.rerun()
                with b4:
                    open_now = bool(r.get("open_for_all"))
                    new_open = st.toggle("Open for all", value=open_now, key=f"open_{fid}")
                    if new_open != open_now:
                        update_field_flags(fid, {"open_for_all": new_open})
                        clear_fields_cache()
                        st.toast(f"{fid}: open_for_all updated")
                        st.rerun()
                with b5:
                    ac1, ac2 = st.columns(2)
                    with ac1:
                        if st.button("Save", key=f"save_{fid}", use_container_width=True):
                            try:
                                upsert_field({
                                    "id": fid,
                                    "name_en": name_en,
                                    "name_fr": name_fr,
                                    "name_ar": name_ar,
                                    "image_url": image_url.strip() or None,
                                    "sort_order": int(sort_order),
                                    "replay_version": int(replay_version),
                                })
                                clear_fields_cache()
                                st.success("Saved")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Save failed: {e}")
                    with ac2:
                        if st.button("Delete", key=f"del_{fid}", use_container_width=True):
                            if st.session_state.get(f"cf_{fid}"):
                                try:
                                    delete_field_cascade(fid)
                                    clear_fields_cache()
                                    st.warning(f"Deleted `{fid}` (cascade)")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Delete failed: {e}")
                            else:
                                st.error("Tick 'Confirm' first.")
                    st.checkbox("Confirm delete", key=f"cf_{fid}")

# ---------- create ----------
st.subheader("Add a new field")
with st.form("add_field", clear_on_submit=True):
    c1, c2, c3, c4 = st.columns([1.3, 0.8, 0.8, 1.5])
    with c1:
        new_id = st.text_input("ID (slug, e.g. sport / education / culture)")
    with c2:
        new_order = st.number_input("Sort order", value=0, step=1)
    with c3:
        new_rv = st.number_input("Replay ver.", value=1, min_value=1, step=1)
    with c4:
        new_img = st.text_input("Image URL (optional)")

    c5, c6, c7, c8, c9 = st.columns([1.3, 1.3, 1.3, 0.8, 0.8])
    with c5:
        new_en = st.text_input("Name (EN)")
    with c6:
        new_fr = st.text_input("Name (FR)")
    with c7:
        new_ar = st.text_input("Name (AR)")
    with c8:
        new_visible = st.checkbox("Publish now?", value=False)
    with c9:
        new_open_all = st.checkbox("Open for all?", value=False)

    submit = st.form_submit_button("Create")
    if submit:
        clean_id = normalize_slug(new_id)
        if not (clean_id and new_en.strip() and new_fr.strip() and new_ar.strip()):
            st.error("Valid ID and all language names (EN/FR/AR) are required.")
        else:
            try:
                insert_field({
                    "id": clean_id,
                    "name_en": new_en,
                    "name_fr": new_fr,
                    "name_ar": new_ar,
                    "image_url": (new_img.strip() or None),
                    "sort_order": int(new_order),
                    "replay_version": int(new_rv),
                    "is_visible": bool(new_visible),
                    "open_for_all": bool(new_open_all),
                })
                clear_fields_cache()
                st.success(f"Field `{clean_id}` created")
                st.rerun()
            except Exception as e:
                st.error(f"Create failed: {e}")