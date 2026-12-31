# pages/3_Questions.py (ou le nom actuel de ton fichier Questions)
import re
import streamlit as st
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password
require_admin_password()

st.set_page_config(page_title="Questions", layout="wide")

require_admin_password()
st.header("Questions per Quiz (1..10)")

sb = get_supabase()

LETTERS = ["A", "B", "C", "D", "E"]

# ---------- cache & helpers ----------
@st.cache_data(ttl=60)
def list_fields():
    return (
        sb.table("fields")
        .select("id,name_en,sort_order")
        .order("sort_order")
        .execute()
        .data
        or []
    )

@st.cache_data(ttl=60)
def list_quizzes(field_id: str):
    rows = (
        sb.table("quizzes")
        .select("id,title,locked,created_at")
        .eq("field_id", field_id)
        .order("created_at")
        .execute()
        .data
        or []
    )
    # Tri aligné sur le numéro réel à la fin du titre (comme dans field/[id].tsx et start_quiz_session)
    def sort_key(q: dict):
        m = re.search(r"(\d+)\s*$", (q.get("title") or "").strip())
        return (int(m.group(1)) if m else 999, q.get("created_at") or "")
    return sorted(rows, key=sort_key)

@st.cache_data(ttl=60)
def load_questions_for_quiz(quiz_id: str) -> dict[int, dict]:
    """Charge toutes les questions du quiz en UNE seule requête, indexées par ord."""
    rows = (
        sb.table("questions")
        .select("id,ord,lang,text,correct_index,time_limit_seconds")
        .eq("quiz_id", quiz_id)
        .order("ord")
        .execute()
        .data
        or []
    )
    by_ord: dict[int, dict] = {}
    for row in rows:
        ord_val = row.get("ord")
        if isinstance(ord_val, int) and ord_val not in by_ord:
            by_ord[ord_val] = row
    return by_ord

def clear_question_cache():
    load_questions_for_quiz.clear()

def make_empty_payload(quiz_id: str, ord_n: int, lang: str) -> dict:
    return {
        "quiz_id": quiz_id,
        "lang": lang,
        "text": f"Question {ord_n}",
        "choice_a": "A",
        "choice_b": "B",
        "choice_c": "C",
        "choice_d": "D",
        "choice_e": "E",
        "correct_index": 0,  # A
        "time_limit_seconds": 15,
        "ord": ord_n,
    }

def create_empty_question(quiz_id: str, ord_n: int, lang: str):
    return sb.table("questions").insert(make_empty_payload(quiz_id, ord_n, lang)).execute()

def create_missing_questions_batch(quiz_id: str, existing_by_ord: dict[int, dict], lang: str) -> int:
    missing = [
        make_empty_payload(quiz_id, i, lang)
        for i in range(1, 11)
        if i not in existing_by_ord
    ]
    if missing:
        sb.table("questions").insert(missing).execute()
    return len(missing)

# ---------- UI ----------
fields = list_fields()
if not fields:
    st.info("No fields found.")
    st.stop()

c_f, c_q, c_l, c_r = st.columns([1.8, 1.8, 1.0, 0.8])
with c_f:
    f_idx = st.selectbox(
        "Field",
        list(range(len(fields))),
        format_func=lambda i: f"{fields[i]['id']} — {fields[i]['name_en']}",
    )
    field = fields[f_idx]

quizzes = list_quizzes(field["id"])
if not quizzes:
    st.warning("No quizzes for this field. Go to Quizzes page to create 1..10.")
    st.stop()

with c_q:
    q_idx = st.selectbox(
        "Quiz",
        list(range(len(quizzes))),
        format_func=lambda i: f"{quizzes[i].get('title') or f'Quiz {i+1}'} ({quizzes[i]['id'][:8]}...)",
    )
    quiz = quizzes[q_idx]

with c_l:
    new_q_lang = st.selectbox("Lang for new Q", ["en", "fr", "ar"], index=1)

with c_r:
    st.write("")
    st.write("")
    if st.button("Refresh", use_container_width=True):
        list_fields.clear()
        list_quizzes.clear()
        clear_question_cache()
        st.rerun()

by_ord = load_questions_for_quiz(quiz["id"])
missing_count = sum(1 for i in range(1, 11) if i not in by_ord)

st.subheader(f"Questions of {quiz.get('title') or f'Quiz {q_idx+1}'}")

if missing_count > 0:
    if st.button(f"Ensure 10 questions ({missing_count} missing, lang={new_q_lang})", type="primary"):
        try:
            created = create_missing_questions_batch(quiz["id"], by_ord, new_q_lang)
            clear_question_cache()
            st.success(f"{created} question(s) created.")
            st.rerun()
        except Exception as e:
            st.error(f"Batch create failed: {e}")

grid = st.columns(5)
for i in range(1, 11):
    with grid[(i - 1) % 5]:
        with st.container(border=True):
            q = by_ord.get(i)
            if q:
                c_idx = q.get("correct_index")
                ans_letter = LETTERS[c_idx] if isinstance(c_idx, int) and 0 <= c_idx < 5 else "?"
                tl = q.get("time_limit_seconds") or 15
                text_preview = (q.get("text") or "").strip()
                st.markdown(f"**Q{i}** · `{q.get('lang', 'en')}` · `{ans_letter}` · `{tl}s`")
                st.caption(text_preview[:50] + ("..." if len(text_preview) > 50 else ""))
                if st.button(f"Edit Q{i}", key=f"edit_{quiz['id']}_{i}", use_container_width=True):
                    st.session_state["edit_quiz_id"] = quiz["id"]
                    st.session_state["edit_ord"] = i
                    st.switch_page("pages/4_EditQuestion.py")
            else:
                st.markdown(f"**Q{i}** · `empty`")
                st.caption("Not created yet")
                if st.button(f"Create Q{i}", key=f"mkq_{quiz['id']}_{i}", use_container_width=True):
                    try:
                        create_empty_question(quiz["id"], i, new_q_lang)
                        clear_question_cache()
                        st.toast(f"Q{i} created ({new_q_lang})")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))