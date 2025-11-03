import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Fields", layout="wide")
st.header("Fields")

sb = get_supabase()

# ---------- helpers ----------
def load_fields():
    r = sb.table("fields").select("*").order("sort_order").execute()
    return r.data or []

def upsert_field(payload: dict):
    # payload keys: id, name_en, name_fr, name_ar, image_url, sort_order, is_visible?
    data = {k: (v.strip() if isinstance(v, str) else v) for k, v in payload.items()}
    if not data.get("id"):  # if id empty -> insert (id is TEXT PK), else update
        data.pop("id", None)
    return sb.table("fields").upsert(data).execute()

def set_field_visible(field_id: str, visible: bool):
    return sb.table("fields").update({"is_visible": bool(visible)}).eq("id", field_id).execute()

def delete_field_cascade(field_id: str):
    """Delete a field and everything under it in the right order."""
    sb.table("quiz_attempts").delete().eq("field_id", field_id).execute()
    quizzes = sb.table("quizzes").select("id").eq("field_id", field_id).execute().data or []
    for q in quizzes:
        sb.table("questions").delete().eq("quiz_id", q["id"]).execute()
    sb.table("quizzes").delete().eq("field_id", field_id).execute()
    sb.table("fields").delete().eq("id", field_id).execute()

# ---------- UI: list / search ----------
with st.expander("Existing fields", expanded=True):
    search = st.text_input("Search by ID or name", placeholder="type to filter…")
    rows = load_fields()

    if search:
        s = search.lower()
        rows = [
            r for r in rows
            if s in (r.get("id") or "").lower()
            or s in (r.get("name_en") or "").lower()
            or s in (r.get("name_fr") or "").lower()
            or s in (r.get("name_ar") or "").lower()
        ]

    if not rows:
        st.info("No fields yet.")
    else:
        for r in rows:
            with st.container(border=True):
                c = st.columns([1.2, 1.2, 1.2, 1.8, 0.7, 0.9, 0.7])
                with c[0]:
                    name_en = st.text_input(f"EN_{r['id']}", value=r.get("name_en") or "")
                with c[1]:
                    name_fr = st.text_input(f"FR_{r['id']}", value=r.get("name_fr") or "")
                with c[2]:
                    name_ar = st.text_input(f"AR_{r['id']}", value=r.get("name_ar") or "")
                with c[3]:
                    image_url = st.text_input(
                        f"IMG_{r['id']}",
                        value=r.get("image_url") or "",
                        placeholder="https://..."
                    )
                with c[4]:
                    sort_order = st.number_input(
                        f"Order_{r['id']}",
                        value=int(r.get("sort_order") or 0),
                        step=1
                    )
                with c[5]:
                    # Publish toggle
                    vis_now = bool(r.get("is_visible"))
                    new_vis = st.toggle("Published", value=vis_now, key=f"vis_{r['id']}")
                    if new_vis != vis_now:
                        set_field_visible(r["id"], new_vis)
                        st.success("Visibility updated")
                        st.rerun()
                    st.caption("Controls whether this field appears in apps.")

                with c[6]:
                    st.write("")
                    if st.button("Save", key=f"save_{r['id']}"):
                        upsert_field({
                            "id": r["id"],
                            "name_en": name_en,
                            "name_fr": name_fr,
                            "name_ar": name_ar,
                            "image_url": image_url or None,
                            "sort_order": int(sort_order),
                        })
                        st.success("Saved")
                        st.rerun()
                    confirm = st.checkbox("Confirm", key=f"cf_{r['id']}")
                    if st.button("Delete", key=f"del_{r['id']}"):
                        if confirm:
                            delete_field_cascade(r["id"])
                            st.warning("Deleted (cascade)")
                            st.rerun()
                        else:
                            st.error("Tick 'Confirm' before deleting.")

# ---------- create ----------
st.subheader("Add a new field")
with st.form("add_field"):
    c1, c2, c3 = st.columns([1.3, 1.3, 1.3])
    with c1:
        new_id = st.text_input("ID (e.g., sport / education / culture)")
    with c2:
        new_order = st.number_input("Sort order", value=0, step=1)
    with c3:
        new_img = st.text_input("Image URL (optional)")
    c4, c5, c6, c7 = st.columns([1.3, 1.3, 1.3, 1.0])
    with c4:
        new_en = st.text_input("Name (EN)")
    with c5:
        new_fr = st.text_input("Name (FR)")
    with c6:
        new_ar = st.text_input("Name (AR)")
    with c7:
        new_visible = st.checkbox("Publish now?", value=False)
    submit = st.form_submit_button("Create")
    if submit:
        if not (new_id and new_en and new_fr and new_ar):
            st.error("ID and all language names are required.")
        else:
            upsert_field({
                "id": new_id.strip(),
                "name_en": new_en,
                "name_fr": new_fr,
                "name_ar": new_ar,
                "image_url": (new_img.strip() or None),
                "sort_order": int(new_order),
                "is_visible": bool(new_visible),
            })
            st.success("Field created")
            st.rerun()
