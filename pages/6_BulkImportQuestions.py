import json
import textwrap
import streamlit as st
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Bulk Import Questions", layout="wide")
st.header("Bulk Import — Questions → Quizzes (10 par quiz)")

sb = get_supabase()

# --- Helpers -----------------------------------------------------------------
def list_fields():
    r = sb.table("fields").select("id,name_en,name_fr,name_ar").order("sort_order").execute()
    return r.data or []

def list_quizzes(field_id: str):
    r = (
        sb.table("quizzes")
        .select("id, field_id, title, locked, created_at")
        .eq("field_id", field_id)
        .order("created_at")
        .execute()
    )
    return r.data or []

def create_quiz(field_id: str, title: str):
    return sb.table("quizzes").insert({"field_id": field_id, "title": title}).execute()

def ensure_up_to_n_quizzes(field_id: str, target_n: int):
    """Crée des quizzes jusqu'à atteindre target_n, sans dépasser 10."""
    target_n = max(1, min(10, int(target_n)))
    existing = list_quizzes(field_id)
    n = len(existing)
    if n >= target_n:
        return
    for i in range(n + 1, target_n + 1):
        create_quiz(field_id, f"Quiz {i}")

def delete_questions_for_quiz(quiz_id: str):
    sb.table("questions").delete().eq("quiz_id", quiz_id).execute()

def bulk_insert_questions(payloads):
    if not payloads:
        return
    CHUNK = 500
    for i in range(0, len(payloads), CHUNK):
        sb.table("questions").insert(payloads[i : i + CHUNK]).execute()

def normalize_question_item(item):
    """
    attendu:
    {
      "text": "Votre question ...",
      "choices": ["A","B","C","D","E"],  # 5 éléments
      "correct_index": 0..4,
      "lang": "fr" (optionnel),
      "time_limit_seconds": 20 (optionnel)
    }
    """
    if "text" not in item:
        raise ValueError("Chaque item doit contenir 'text'.")
    if "choices" not in item or not isinstance(item["choices"], list) or len(item["choices"]) != 5:
        raise ValueError("Chaque item doit contenir 'choices' (liste de 5 éléments).")
    ci = item.get("correct_index", None)
    if not isinstance(ci, int) or not (0 <= ci <= 4):
        raise ValueError("'correct_index' doit être un entier 0..4.")
    return item

# --- UI ----------------------------------------------------------------------
fields = list_fields()
if not fields:
    st.info("Aucun field. Crée d’abord des fields dans la page dédiée.")
    st.stop()

f_idx = st.selectbox(
    "Choisir un field",
    list(range(len(fields))),
    format_func=lambda i: f"{fields[i]['id']} — {fields[i]['name_en'] or fields[i]['name_fr']}"
)
field = fields[f_idx]

# Contrôles haut
c1, c2, c3, c4 = st.columns([1,1,1,2])
with c1:
    lang_default = st.selectbox("Lang", ["fr", "en", "ar"], index=0)
with c2:
    tls = st.number_input("time_limit_seconds", min_value=5, max_value=180, value=20, step=5)
with c3:
    override_lang = st.checkbox("Forcer lang", value=True)
with c4:
    override_tls = st.checkbox("Forcer time_limit_seconds", value=True)

st.markdown("**Colle un JSON de questions** (liste). Format attendu :")
example = {
  "text": "Quelle commande affiche le répertoire courant ?",
  "choices": ["pwd","dir","ls -d","whereami","cd -"],
  "correct_index": 0,
  "lang": "fr",
  "time_limit_seconds": 20
}
st.code(json.dumps([example], ensure_ascii=False, indent=2), language="json")

default_hint = textwrap.dedent("""
[
  {
    "text": "Q ...",
    "choices": ["A","B","C","D","E"],
    "correct_index": 2
  }
]
""").strip()
json_text = st.text_area("Questions (JSON)", height=300, value=default_hint)

# Gestion des quizzes existants et création optionnelle
quizzes = list_quizzes(field["id"])
nb_qz = len(quizzes)
st.write(f"**Quizzes existants** : {nb_qz} (capacité théorique max : {nb_qz*10} questions)")

cc1, cc2, cc3 = st.columns([1,2,2])
with cc1:
    target_n = st.number_input("Créer jusqu'à N quizzes (optionnel)", min_value=1, max_value=10, value=nb_qz or 1, step=1)
with cc2:
    if st.button("Créer les quizzes manquants (jusqu'à N)"):
        ensure_up_to_n_quizzes(field["id"], int(target_n))
        st.success("Quizzes créés si nécessaire.")
        st.rerun()
with cc3:
    wipe_existing = st.checkbox("Supprimer questions existantes des quizzes ciblés", value=True)

# --- Sélection d'intervalle M..N ---------------------------------------------
st.subheader("Sélection des quizzes cibles (par ordre de création)")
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

# Distribution
st.markdown("**Distribution** : 10 questions par quiz dans l'ordre `created_at` parmi l'intervalle sélectionné [M..N].")
if st.button("Importer maintenant"):
    # Parse JSON
    try:
        items = json.loads(json_text)
        if not isinstance(items, list) or len(items) == 0:
            st.error("Le JSON doit être une liste non vide.")
            st.stop()
    except Exception as e:
        st.error(f"JSON invalide : {e}")
        st.stop()

    # Normalisation + overrides
    normalized = []
    for raw in items:
        it = normalize_question_item(raw)
        it["lang"] = (lang_default if override_lang else it.get("lang", lang_default))
        it["time_limit_seconds"] = int(tls if override_tls else it.get("time_limit_seconds", tls))
        normalized.append(it)

    # Rafraîchir la liste réelle des quizzes (au cas où)
    quizzes = list_quizzes(field["id"])
    nb_qz = len(quizzes)
    if nb_qz == 0:
        st.error("Aucun quiz pour ce field. Crée au moins 1 quiz.")
        st.stop()

    # borne M..N sur la base de l'ordre created_at (index 1-based côté UI)
    M = int(m)
    N = int(n)
    if N > nb_qz:
        st.error(f"N dépasse le nombre de quizzes existants ({nb_qz}).")
        st.stop()

    target_quizzes = quizzes[M-1:N]  # slice inclusive-exclusive (N inclus côté UI)
    capacity = len(target_quizzes) * 10
    total = len(normalized)

    if total > capacity:
        st.error(
            f"Trop de questions ({total}). Capacité de l'intervalle [M..N] = {capacity} "
            f"({len(target_quizzes)} quizzes × 10). Réduis le lot ou élargis l'intervalle."
        )
        st.stop()

    # Purge optionnelle des seuls quizzes ciblés
    if wipe_existing:
        for qz in target_quizzes:
            delete_questions_for_quiz(qz["id"])

    # Construire payloads (10 par quiz, ord 1..10) sur l'intervalle choisi
    payloads = []
    idx = 0
    for qz in target_quizzes:
        for ord_n in range(1, 11):
            if idx >= total:
                break
            it = normalized[idx]; idx += 1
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
                "ord": ord_n
            })

    try:
        bulk_insert_questions(payloads)
        st.success(
            f"Import OK : {len(payloads)} questions insérées sur {len(target_quizzes)} quiz(zes) "
            f"(Intervalle [{M}..{N}], capacité {capacity})."
        )
    except Exception as e:
        st.error(f"Échec de l'import : {e}")
