# pages/4_EditQuestion.py
import html
import streamlit as st
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password


st.set_page_config(page_title="Edit Question", layout="centered")
require_admin_password()
sb = get_supabase()

LANG_OPTIONS = ["en", "fr", "ar"]
LETTERS_EN = ["A", "B", "C", "D", "E"]
LETTERS_AR = ["أ", "ب", "ج", "د", "هـ"]

quiz_id = st.session_state.get("edit_quiz_id")
ord_n = st.session_state.get("edit_ord")

if not quiz_id or not ord_n:
    st.error("No question selected. Go back to Questions page.")
    if st.button("⬅ Back to Questions"):
        st.switch_page("pages/3_Questions.py")
    st.stop()

ord_n = int(ord_n)

def load_question(qid: str, order_num: int):
    r = (
        sb.table("questions")
        .select("*")
        .eq("quiz_id", qid)
        .eq("ord", order_num)
        .limit(1)
        .execute()
    )
    rows = r.data or []
    return rows[0] if rows else None

def save_question(existing_id: str | None, payload: dict):
    if existing_id:
        return sb.table("questions").update(payload).eq("id", existing_id).execute()
    return sb.table("questions").insert(payload).execute()

q = load_question(quiz_id, ord_n)
existing_id = q.get("id") if q else None

if not q:
    q = {
        "text": f"Question {ord_n}",
        "choice_a": "A",
        "choice_b": "B",
        "choice_c": "C",
        "choice_d": "D",
        "choice_e": "E",
        "correct_index": 0,
        "time_limit_seconds": 15,
        "lang": "fr",
    }

st.header(f"Edit Question {ord_n}")
st.caption(f"Quiz ID: `{quiz_id}`" + (f" · Question ID: `{existing_id}`" if existing_id else " · New question"))

# --- Language selector ---
raw_lang = (q.get("lang") or "fr").strip().lower()
lang_index = LANG_OPTIONS.index(raw_lang) if raw_lang in LANG_OPTIONS else 1
lang = st.selectbox("Language", LANG_OPTIONS, index=lang_index, key=f"lang_{quiz_id}_{ord_n}")

# --- Optional RTL styling for Arabic typing ---
if lang == "ar":
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] textarea,
        [data-testid="stAppViewContainer"] input[type="text"] {
            direction: rtl;
            text-align: right;
            font-family: "Noto Naskh Arabic", "Noto Sans Arabic", "Amiri", system-ui, -apple-system, Segoe UI, Arial, sans-serif;
            font-size: 1.02rem;
            line-height: 1.6;
        }
        [data-testid="stAppViewContainer"] label p {
            direction: rtl;
            text-align: right;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

# ---- FORM ----
with st.form(f"qform_{quiz_id}_{ord_n}", clear_on_submit=False):
    text = st.text_area("Question text", value=q.get("text") or "", height=140)

    c1, c2 = st.columns(2)
    with c1:
        a = st.text_input("Choice A", value=q.get("choice_a") or "")
        b = st.text_input("Choice B", value=q.get("choice_b") or "")
        c = st.text_input("Choice C", value=q.get("choice_c") or "")
    with c2:
        d = st.text_input("Choice D", value=q.get("choice_d") or "")
        e = st.text_input("Choice E", value=q.get("choice_e") or "")

    raw_correct = int(q.get("correct_index") or 0)
    raw_correct = raw_correct if 0 <= raw_correct <= 4 else 0

    correct = st.radio(
        "Correct option",
        options=[0, 1, 2, 3, 4],
        format_func=lambda i: LETTERS_AR[i] if lang == "ar" else LETTERS_EN[i],
        index=raw_correct,
        horizontal=True,
    )

    timer = st.number_input(
        "Time limit (seconds)",
        value=max(1, int(q.get("time_limit_seconds") or 15)),
        min_value=1,
        step=1,
    )

    saved = st.form_submit_button("Save", type="primary")
    if saved:
        if not all([text.strip(), a.strip(), b.strip(), c.strip(), d.strip(), e.strip()]):
            st.error("All fields are required.")
        else:
            payload = {
                "quiz_id": quiz_id,
                "lang": lang,
                "text": text.strip(),
                "choice_a": a.strip(),
                "choice_b": b.strip(),
                "choice_c": c.strip(),
                "choice_d": d.strip(),
                "choice_e": e.strip(),
                "correct_index": int(correct),
                "time_limit_seconds": int(timer),
                "ord": ord_n,
            }
            try:
                res = save_question(existing_id, payload)
                if not existing_id and res.data:
                    st.cache_data.clear()
                st.success("Saved!")
            except Exception as exc:
                st.error(f"Save failed: {exc}")

# ---- Live preview (respects RTL & escapes HTML) ----
st.divider()
st.subheader("Preview")
if lang == "ar":
    st.markdown(
        f"""
        <div dir="rtl" style="text-align:right; font-size:1.05rem; line-height:1.8;">
            <b>سؤال:</b> {html.escape(text)}<br/>
            <b>أ)</b> {html.escape(a)}<br/>
            <b>ب)</b> {html.escape(b)}<br/>
            <b>ج)</b> {html.escape(c)}<br/>
            <b>د)</b> {html.escape(d)}<br/>
            <b>هـ)</b> {html.escape(e)}<br/>
            <small>الجواب الصحيح: {LETTERS_AR[correct]} · {int(timer)}s</small>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.write(f"**Q:** {text}")
    st.write(f"- A) {a}")
    st.write(f"- B) {b}")
    st.write(f"- C) {c}")
    st.write(f"- D) {d}")
    st.write(f"- E) {e}")
    st.caption(f"Correct: {LETTERS_EN[correct]} · lang={lang} · {int(timer)}s")

# ---- NAV (outside the form) ----
st.divider()
n1, n2, n3, n4 = st.columns([1.2, 1, 1, 1])
with n1:
    if st.button("⬅ Back to Questions", use_container_width=True):
        st.switch_page("pages/3_Questions.py")
with n2:
    if st.button("◀ Prev Q", disabled=(ord_n <= 1), use_container_width=True):
        st.session_state["edit_ord"] = ord_n - 1
        st.rerun()
with n3:
    if st.button("Next Q ▶", disabled=(ord_n >= 10), use_container_width=True):
        st.session_state["edit_ord"] = ord_n + 1
        st.rerun()
with n4:
    if st.button("🔄 Refresh", use_container_width=True):
        st.rerun()