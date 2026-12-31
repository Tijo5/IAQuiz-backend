# pages/5_BulkImport.py (ou le nom actuel de ton fichier Bulk Import)
import json
import re
import textwrap
import streamlit as st
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password

st.set_page_config(page_title="Bulk Import Questions", layout="wide")

require_admin_password()

st.header("Bulk Import — Questions → Quizzes")

sb = get_supabase()

# --- Cache & Helpers ---------------------------------------------------------
@st.cache_data(ttl=60)
def list_fields():
    r = sb.table("fields").select("id,name_en,name_fr,name_ar").order("sort_order").execute()
    return r.data or []

@st.cache_data(ttl=60)
def list_quizzes(field_id: str):
    rows = (
        sb.table("quizzes")
        .select("id,field_id,title,locked,created_at")
        .eq("field_id", field_id)
        .order("created_at")
        .execute()
        .data
        or []
    )
    def sort_key(q: dict):
        m = re.search(r"(\d+)\s*$", (q.get("title") or "").strip())
        return (int(m.group(1)) if m else 999, q.get("created_at") or "")
    return sorted(rows, key=sort_key)

def clear_caches():
    list_quizzes.clear()

def extract_quiz_number(title: str | None) -> int | None:
    if not title:
        return None
    m = re.search(r"(\d+)\s*$", title.strip())
    return int(m.group(1)) if m else None

def ensure_up_to_n_quizzes(field_id: str, target_n: int) -> int:
    """Crée les quizzes manquants en une seule requête batch (1..target_n)."""
    target_n = max(1, min(10, int(target_n)))
    existing = list_quizzes(field_id)
    existing_nums = {
        extract_quiz_number(q.get("title")) for q in existing
    }
    missing = [
        {
            "field_id": field_id,
            "title": f"Quiz {i}",
            "locked": i != 1,
        }
        for i in range(1, target_n + 1)
        if i not in existing_nums
    ]
    if missing:
        sb.table("quizzes").insert(missing).execute()
    return len(missing)

def delete_questions_for_quizzes(quiz_ids: list[str]):
    """Supprime les questions de tous les quiz ciblés en UNE seule requête."""
    if not quiz_ids:
        return
    sb.table("questions").delete().in_("quiz_id", quiz_ids).execute()

def bulk_insert_questions(payloads: list[dict], chunk_size: int = 500):
    if not payloads:
        return
    for i in range(0, len(payloads), chunk_size):
        sb.table("questions").insert(payloads[i : i + chunk_size]).execute()

def normalize_question_item(item: dict, idx: int) -> dict:
    if not isinstance(item, dict):
        raise ValueError(f"Item #{idx + 1} : doit être un objet JSON.")
    text = str(item.get("text") or "").strip()
    if not text:
        raise ValueError(f"Item #{idx + 1} : 'text' est requis et non vide.")
    choices = item.get("choices")
    if not isinstance(choices, list) or len(choices) != 5:
        raise ValueError(f"Item #{idx + 1} : 'choices' doit être une liste de 5 éléments.")
    clean_choices = [str(c).strip() for c in choices]
    if any(not c for c in clean_choices):
        raise ValueError(f"Item #{idx + 1} : aucun choix ne peut être vide.")
    ci = item.get("correct_index")
    if not isinstance(ci, int) or isinstance(ci, bool) or not (0 <= ci <= 4):
        raise ValueError(f"Item #{idx + 1} : 'correct_index' doit être un entier entre 0 et 4.")
    return {
        "text": text,
        "choices": clean_choices,
        "correct_index": ci,
        "lang": item.get("lang"),
        "time_limit_seconds": item.get("time_limit_seconds"),
    }

# --- UI ----------------------------------------------------------------------
fields = list_fields()
if not fields:
    st.info("Aucun field. Crée d’abord des fields dans la page dédiée.")
    st.stop()

c_f, c_ref = st.columns([4, 1])
with c_f:
    f_idx = st.selectbox(
        "Choisir un field",
        list(range(len(fields))),
        format_func=lambda i: f"{fields[i]['id']} — {fields[i]['name_en'] or fields[i]['name_fr']}",
    )
    field = fields[f_idx]
with c_ref:
    st.write("")
    st.write("")
    if st.button("Refresh", use_container_width=True):
        list_fields.clear()
        clear_caches()
        st.rerun()

# Contrôles haut
c1, c2, c3, c4, c5 = st.columns([1, 1, 1, 1, 1.3])
with c1:
    lang_default = st.selectbox("Lang", ["fr", "en", "ar"], index=0)
with c2:
    tls = st.number_input("time_limit_seconds", min_value=5, max_value=180, value=20, step=5)
with c3:
    questions_per_quiz = st.number_input(
        "Questions / quiz",
        min_value=1,
        max_value=10,
        value=10,
        step=1,
    )
with c4:
    override_lang = st.checkbox("Forcer lang", value=True)
with c5:
    override_tls = st.checkbox("Forcer time_limit_seconds", value=True)

with st.expander("Voir le format JSON attendu", expanded=False):
    example = {
        "text": "Quelle commande affiche le répertoire courant ?",
        "choices": ["pwd", "dir", "ls -d", "whereami", "cd -"],
        "correct_index": 0,
        "lang": "fr",
        "time_limit_seconds": 20,
    }
    st.code(json.dumps([example], ensure_ascii=False, indent=2), language="json")

default_hint = textwrap.dedent("""
[
  {
    "text": "Q ...",
    "choices": ["A", "B", "C", "D", "E"],
    "correct_index": 2
  }
]
""").strip()
json_text = st.text_area("Questions (JSON)", height=280, value=default_hint)

# Gestion des quizzes existants et création optionnelle
quizzes = list_quizzes(field["id"])
nb_qz = len(quizzes)
st.write(f"**Quizzes existants** : {nb_qz} (capacité max : {nb_qz * int(questions_per_quiz)} questions avec {int(questions_per_quiz)}/quiz)")

cc1, cc2, cc3 = st.columns([1, 2, 2])
with cc1:
    target_n = st.number_input(
        "Créer jusqu'à N quizzes",
        min_value=1,
        max_value=10,
        value=nb_qz or 1,
        step=1,
    )
with cc2:
    st.write("")
    st.write("")
    if st.button("Créer les quizzes manquants (batch)"):
        try:
            created = ensure_up_to_n_quizzes(field["id"], int(target_n))
            clear_caches()
            st.success(f"{created} quiz(zes) créé(s).")
            st.rerun()
        except Exception as e:
            st.error(f"Erreur création quizzes : {e}")
with cc3:
    st.write("")
    st.write("")
    wipe_existing = st.checkbox("Supprimer questions existantes des quizzes ciblés", value=True)

# --- Sélection d'intervalle M..N ---------------------------------------------
st.subheader("Sélection des quizzes cibles (ordre réel 1..10)")
if nb_qz == 0:
    st.warning("Aucun quiz pour ce field. Crée au moins 1 quiz.")
    st.stop()

col_rng1, col_rng2 = st.columns(2)
with col_rng1:
    m = st.number_input("Début (M)", min_value=1, max_value=min(10, nb_qz), value=1, step=1)
with col_rng2:
    n = st.number_input("Fin (N)", min_value=1, max_value=min(10, nb_qz), value=min(10, nb_qz), step=1)

if m > n:
    st.error("M doit être ≤ N.")
    st.stop()

target_quizzes = quizzes[int(m) - 1 : int(n)]
q_per_qz = int(questions_per_quiz)
capacity = len(target_quizzes) * q_per_qz
st.caption(f"Cible : {len(target_quizzes)} quiz(zes) × {q_per_qz} questions → capacité de {capacity} questions.")

if st.button("Importer maintenant", type="primary"):
    # 1. Parse JSON
    try:
        items = json.loads(json_text)
        if not isinstance(items, list) or len(items) == 0:
            st.error("Le JSON doit être une liste non vide.")
            st.stop()
    except Exception as e:
        st.error(f"JSON invalide : {e}")
        st.stop()

    # 2. Normalisation + validation complète AVANT toute suppression
    try:
        normalized = []
        for i, raw in enumerate(items):
            it = normalize_question_item(raw, i)
            it["lang"] = lang_default if override_lang else (it.get("lang") or lang_default)
            it["time_limit_seconds"] = int(
                tls if override_tls else (it.get("time_limit_seconds") or tls)
            )
            normalized.append(it)
    except ValueError as ve:
        st.error(f"Erreur de validation : {ve}")
        st.stop()

    total = len(normalized)
    if total > capacity:
        st.error(
            f"Trop de questions ({total}). Capacité de l'intervalle [{m}..{n}] à {q_per_qz}/quiz = {capacity}. "
            "Réduis le lot, augmente Questions / quiz ou élargis l'intervalle."
        )
        st.stop()

    # 3. Construire payloads
    payloads = []
    idx = 0
    for qz in target_quizzes:
        for ord_n in range(1, q_per_qz + 1):
            if idx >= total:
                break
            it = normalized[idx]
            idx += 1
            payloads.append({
                "quiz_id": qz["id"],
                "lang": it["lang"],
                "text": it["text"],
                "choice_a": it["choices"][0],
                "choice_b": it["choices"][1],
                "choice_c": it["choices"][2],
                "choice_d": it["choices"][3],
                "choice_e": it["choices"][4],
                "correct_index": int(it["correct_index"]),
                "time_limit_seconds": int(it["time_limit_seconds"]),
                "ord": ord_n,
            })

    # 4. Purge batch + Insert batch
    try:
        if wipe_existing:
            delete_questions_for_quizzes([qz["id"] for qz in target_quizzes])
        bulk_insert_questions(payloads)
        clear_caches()
        st.success(
            f"Import OK : {len(payloads)} questions insérées sur {len(target_quizzes)} quiz(zes) "
            f"({q_per_qz} questions/quiz, intervalle [{m}..{n}], capacité {capacity})."
        )
    except Exception as e:
        st.error(f"Échec de l'import : {e}")