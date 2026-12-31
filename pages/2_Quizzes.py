# pages/2_Quizzes.py (ou le nom actuel de ton fichier Quizzes)
import re
import streamlit as st
from utils.supabase_client import get_supabase
from utils.auth import require_admin_password


st.set_page_config(page_title="Quizzes", layout="wide")
require_admin_password()
st.header("Quizzes per Field (1..10)")

sb = get_supabase()

# ---------- cache & helpers ----------
@st.cache_data(ttl=60)
def list_fields():
    r = (
        sb.table("fields")
        .select("id,name_en,name_fr,name_ar,open_for_all,is_visible")
        .order("sort_order")
        .execute()
    )
    return r.data or []

@st.cache_data(ttl=60)
def list_quizzes(field_id: str):
    r = (
        sb.table("quizzes")
        .select("id,field_id,title,locked,created_at")
        .eq("field_id", field_id)
        .order("created_at")
        .execute()
    )
    return r.data or []

@st.cache_data(ttl=60)
def count_questions_by_quiz(quiz_ids: tuple[str, ...]) -> dict[str, int]:
    """Compte le nombre de questions par quiz en une seule requête."""
    if not quiz_ids:
        return {}
    r = sb.table("questions").select("quiz_id").in_("quiz_id", list(quiz_ids)).execute()
    counts: dict[str, int] = {}
    for row in (r.data or []):
        qid = row.get("quiz_id")
        if qid:
            counts[qid] = counts.get(qid, 0) + 1
    return counts

def clear_quiz_caches():
    list_quizzes.clear()
    count_questions_by_quiz.clear()

def extract_quiz_number(title: str | None) -> int | None:
    if not title:
        return None
    m = re.search(r"(\d+)\s*$", title.strip())
    return int(m.group(1)) if m else None

def create_quiz(field_id: str, index: int):
    return sb.table("quizzes").insert({
        "field_id": field_id,
        "title": f"Quiz {index}",
        "locked": index != 1,  # cohérent même si start_quiz_session se base sur le titre + open_for_all
    }).execute()

def ensure_10_quizzes(field_id: str, existing_by_num: dict[int, dict]):
    missing = [
        {
            "field_id": field_id,
            "title": f"Quiz {i}",
            "locked": i != 1,
        }
        for i in range(1, 11)
        if i not in existing_by_num
    ]
    if missing:
        sb.table("quizzes").insert(missing).execute()
    return len(missing)

# ---------- UI ----------
fields = list_fields()
if not fields:
    st.info("No fields yet. Create some in the Fields page.")
    st.stop()

c_sel, c_ref = st.columns([4, 1])
with c_sel:
    labels = [
        f"{f['id']} — {f['name_en']}"
        + (" [Open for all]" if f.get("open_for_all") else "")
        + (" [Hidden]" if not f.get("is_visible") else "")
        for f in fields
    ]
    idx = st.selectbox("Select field", list(range(len(fields))), format_func=lambda i: labels[i])
    field = fields[idx]
with c_ref:
    st.write("")
    st.write("")
    if st.button("Refresh", use_container_width=True):
        list_fields.clear()
        clear_quiz_caches()
        st.rerun()

is_open_all = bool(field.get("open_for_all"))
st.write(
    f"**Selected field:** `{field['id']}` — "
    f"{'Tous les quiz sont gratuits (`open_for_all`)' if is_open_all else 'Quiz 1 gratuit, Quiz 2..10 réservés aux comptes Pro (`plan = closed`)'}"
)

quizzes = list_quizzes(field["id"])
quiz_ids = tuple(q["id"] for q in quizzes)
q_counts = count_questions_by_quiz(quiz_ids)

# Mapper les quiz existants par leur numéro réel (extrait de title)
existing_by_num: dict[int, dict] = {}
unmapped: list[dict] = []
for q in quizzes:
    num = extract_quiz_number(q.get("title"))
    if num is not None and 1 <= num <= 10 and num not in existing_by_num:
        existing_by_num[num] = q
    else:
        unmapped.append(q)

# Créer tous les quiz manquants en un seul clic (batch insert)
missing_count = 10 - len(existing_by_num)
if missing_count > 0:
    if st.button(f"Ensure 10 quizzes exist ({missing_count} missing)", type="primary"):
        try:
            created = ensure_10_quizzes(field["id"], existing_by_num)
            clear_quiz_caches()
            st.success(f"{created} quiz(zes) created.")
            st.rerun()
        except Exception as e:
            st.error(f"Error creating quizzes: {e}")
else:
    st.success("All 10 quiz slots (1..10) exist for this field.")

# Afficher les 10 slots
st.subheader("Quiz slots 1..10")
cols = st.columns(5)
for i in range(1, 11):
    existing = existing_by_num.get(i)
    with cols[(i - 1) % 5]:
        with st.container(border=True):
            badge = "Gratuit" if (is_open_all or i == 1) else "Pro"
            st.markdown(f"**Quiz {i}** · `{badge}`")
            if existing:
                n_q = q_counts.get(existing["id"], 0)
                st.caption(f"ID: `{existing['id'][:8]}...`")
                if n_q == 0:
                    st.warning("0 questions")
                else:
                    st.info(f"{n_q} question(s)")
            else:
                st.caption("Missing")
                if st.button(f"Create Quiz {i}", key=f"mk_{field['id']}_{i}", use_container_width=True):
                    try:
                        create_quiz(field["id"], i)
                        clear_quiz_caches()
                        st.toast(f"Quiz {i} created")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))

if unmapped:
    with st.expander(f"Other / unmapped quizzes ({len(unmapped)})", expanded=False):
        for q in unmapped:
            st.write(f"- **{q.get('title')}** (`{q['id']}`) — {q_counts.get(q['id'], 0)} question(s)")