import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Questions", layout="wide")
st.header("Questions per Quiz (1..10)")

sb = get_supabase()

def list_fields():
    return sb.table("fields").select("id,name_en").order("sort_order").execute().data or []

def list_quizzes(field_id: str):
    return sb.table("quizzes").select("id,locked,created_at").eq("field_id", field_id).order("created_at").execute().data or []

def get_question(quiz_id: str, ord_n: int):
    r = sb.table("questions").select("*").eq("quiz_id", quiz_id).eq("ord", ord_n).execute()
    rows = r.data or []
    return rows[0] if rows else None

def create_empty_question(quiz_id: str, ord_n: int, lang: str):
    # default scaffold (you can edit later)
    payload = {
        "quiz_id": quiz_id,
        "lang": lang,  # <- use UI selection
        "text": f"Question {ord_n}",
        "choice_a": "A",
        "choice_b": "B",
        "choice_c": "C",
        "choice_d": "D",
        "choice_e": "E",
        "correct_index": 0,         # A
        "time_limit_seconds": 15,
        "ord": ord_n
    }
    return sb.table("questions").insert(payload).execute()

fields = list_fields()
if not fields:
    st.info("No fields found.")
    st.stop()

f_idx = st.selectbox("Field", list(range(len(fields))), format_func=lambda i: f"{fields[i]['id']} — {fields[i]['name_en']}")
field = fields[f_idx]

quizzes = list_quizzes(field["id"])
if not quizzes:
    st.warning("No quizzes for this field. Go to Quizzes page to create 1..10.")
    st.stop()

q_idx = st.selectbox(
    "Quiz (by position 1..N — created order)",
    list(range(len(quizzes))),
    format_func=lambda i: f"Quiz {i+1} (id={quizzes[i]['id'][:8]}...)"
)
quiz = quizzes[q_idx]

# NEW: language to use when creating empty slots
new_q_lang = st.selectbox("Language for new questions", ["en", "fr", "ar"], index=1)  # default 'fr'

st.subheader(f"Questions of Quiz {q_idx+1}")
grid = st.columns(5)
for i in range(1, 11):
    with grid[(i-1)%5]:
        q = get_question(quiz["id"], i)
        if q:
            # show lang badge + preview
            st.markdown(f"**Q{i}** ✅  ·  `lang={q.get('lang','en')}`")
            st.caption(q["text"][:40] + ("..." if len(q["text"])>40 else ""))
            if st.button(f"Edit Q{i}", key=f"edit_{i}"):
                st.session_state["edit_quiz_id"] = quiz["id"]
                st.session_state["edit_ord"] = i
                st.switch_page("pages/4_EditQuestion.py")
        else:
            st.markdown(f"**Q{i}** ⚪")
            if st.button(f"Create Q{i}", key=f"mkq_{i}"):
                create_empty_question(quiz["id"], i, new_q_lang)
                st.success(f"Question {i} created (lang={new_q_lang})")
                st.rerun()
