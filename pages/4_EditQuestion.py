import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Edit Question", layout="centered")

sb = get_supabase()

quiz_id = st.session_state.get("edit_quiz_id")
ord_n = st.session_state.get("edit_ord")

if not quiz_id or not ord_n:
    st.error("No question selected. Go back to Questions page.")
    st.stop()

def load_question(quiz_id: str, ord_n: int):
    r = sb.table("questions").select("*").eq("quiz_id", quiz_id).eq("ord", ord_n).execute()
    rows = r.data or []
    return rows[0] if rows else None

def upsert_question(payload: dict):
    existing = sb.table("questions").select("id").eq("quiz_id", payload["quiz_id"]).eq("ord", payload["ord"]).execute().data
    if existing:
        qid = existing[0]["id"]
        return sb.table("questions").update(payload).eq("id", qid).execute()
    else:
        return sb.table("questions").insert(payload).execute()

q = load_question(quiz_id, ord_n)
if not q:
    # scaffold if someone opened editor before creating the slot
    q = {
        "text": f"Question {ord_n}",
        "choice_a": "A", "choice_b": "B", "choice_c": "C", "choice_d": "D", "choice_e": "E",
        "correct_index": 0, "time_limit_seconds": 15, "lang": "en"
    }

st.header(f"Edit Question {ord_n}")

# --- Language selector (persist in payload) ---
lang_current = q.get("lang") or "en"
lang = st.selectbox("Language", ["en", "fr", "ar"], index=["en","fr","ar"].index(lang_current))

# --- Optional RTL styling for Arabic typing ---
if lang == "ar":
    st.markdown(
        """
        <style>
        /* Make labels + inputs right-to-left only on this page when lang == ar */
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
        unsafe_allow_html=True
    )

# ---- FORM ----
with st.form("qform", clear_on_submit=False):
    text = st.text_area("Question text", value=q["text"], height=140)

    c1, c2 = st.columns(2)
    with c1:
        a = st.text_input("Choice A", value=q["choice_a"])
        b = st.text_input("Choice B", value=q["choice_b"])
        c = st.text_input("Choice C", value=q["choice_c"])
    with c2:
        d = st.text_input("Choice D", value=q["choice_d"])
        e = st.text_input("Choice E", value=q["choice_e"])

    correct = st.radio(
        "Correct option",
        options=[0,1,2,3,4],
        format_func=lambda i: ["A","B","C","D","E"][i],
        index=int(q["correct_index"]),
        horizontal=False
    )

    timer = st.number_input("Time limit (seconds)", value=int(q["time_limit_seconds"]), min_value=1, step=1)

    saved = st.form_submit_button("Save")
    if saved:
        # Basic guard
        if not all([text.strip(), a.strip(), b.strip(), c.strip(), d.strip(), e.strip()]):
            st.error("All fields are required.")
        else:
            payload = {
                "quiz_id": quiz_id,
                "lang": lang,  # <- SAVE selected language
                "text": text.strip(),
                "choice_a": a.strip(),
                "choice_b": b.strip(),
                "choice_c": c.strip(),
                "choice_d": d.strip(),
                "choice_e": e.strip(),
                "correct_index": int(correct),
                "time_limit_seconds": int(timer),
                "ord": int(ord_n)
            }
            upsert_question(payload)
            st.success("Saved")

# ---- Live preview (respects RTL) ----
st.divider()
st.subheader("Preview")
if lang == "ar":
    # Force RTL in preview block only
    st.markdown(
        f"""
        <div dir="rtl" style="text-align:right; font-size:1.05rem">
            <b>سؤال:</b> {st.session_state.get('qform-Question text', text) if 'qform-Question text' in st.session_state else text}<br/>
            <b>أ)</b> {a}<br/>
            <b>ب)</b> {b}<br/>
            <b>ج)</b> {c}<br/>
            <b>د)</b> {d}<br/>
            <b>هـ)</b> {e}<br/>
            <small>الجواب الصحيح: {['أ','ب','ج','د','هـ'][correct]}</small>
        </div>
        """,
        unsafe_allow_html=True
    )
else:
    st.write(f"**Q:** {text}")
    st.write(f"- A) {a}")
    st.write(f"- B) {b}")
    st.write(f"- C) {c}")
    st.write(f"- D) {d}")
    st.write(f"- E) {e}")
    st.caption(f"Correct: {['A','B','C','D','E'][correct]}  ·  lang={lang}  ·  {int(timer)}s")

# ---- NAV (outside the form!) ----
st.divider()
col1, col2 = st.columns([1,1])
with col1:
    if st.button("⬅ Back to Questions"):
        st.switch_page("pages/3_Questions.py")
with col2:
    if st.button("🔄 Refresh"):
        st.rerun()
