import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Quizzes", layout="wide")
st.header("Quizzes per Field (1..10)")

sb = get_supabase()

def list_fields():
    r = sb.table("fields").select("id,name_en,name_fr,name_ar").order("sort_order").execute()
    return r.data or []

def list_quizzes(field_id: str):
    r = sb.table("quizzes").select("id, field_id, title, locked, created_at").eq("field_id", field_id).order("created_at").execute()
    return r.data or []

def create_quiz(field_id: str, index: int):
    return sb.table("quizzes").insert({
        "field_id": field_id,
        "title": f"Quiz {index}",
        # keep 'locked' default; frontend will ignore it
    }).execute()


def ensure_10_quizzes(field_id: str):
    existing = list_quizzes(field_id)
    n = len(existing)
    if n < 10:
        # create missing ones until we have 10
        for i in range(n + 1, 11):
            create_quiz(field_id, i)

fields = list_fields()
if not fields:
    st.info("No fields yet. Create some in the Fields page.")
    st.stop()

# Pick a field
labels = [f"{f['id']} — {f['name_en']}" for f in fields]
idx = st.selectbox("Select field", list(range(len(fields))), format_func=lambda i: labels[i])
field = fields[idx]

st.write(f"**Selected field:** {field['id']}")

# Ensure 10 quizzes exist for this field
if st.button("Ensure 10 quizzes exist"):
    ensure_10_quizzes(field["id"])
    st.success("Quizzes ensured (1..10).")
    st.rerun()

# Show the 10 quiz slots
quizzes = list_quizzes(field["id"])
# display as slots
st.subheader("Quiz slots 1..10")
cols = st.columns(5)
for i in range(1, 11):
    # map to existing by index (created_at order); if fewer, it's missing
    existing = quizzes[i-1] if i-1 < len(quizzes) else None
    with cols[(i-1)%5]:
        st.markdown(f"**Quiz {i}**")
        if existing:
            st.write(f"ID: `{existing['id']}`")
            st.caption("Access is controlled per user in app logic.")
            st.write("Go to **Questions** page to edit questions.")
        else:
            if st.button(f"Create Quiz {i}", key=f"mk_{i}"):
                create_quiz(field["id"], i)
                st.success(f"Quiz {i} created")
                st.rerun()

