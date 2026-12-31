import streamlit as st

from streamlit_sortables import sort_items
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password



st.set_page_config(page_title="Menyedri Admin", layout="wide")

require_admin_password()
st.title("Thaqafa+ Admin Dashboard")
st.write("Welcome! This Streamlit app will manage fields, quizzes, and questions.")

PALETTE = [
    "#2563EB",  # bleu
    "#059669",  # émeraude
    "#D97706",  # ambre
    "#7C3AED",  # violet
    "#DC2626",  # rouge
    "#0891B2",  # cyan
    "#DB2777",  # rose
    "#4F46E5",  # indigo
    "#65A30D",  # lime
    "#EA580C",  # orange
]


@st.cache_data(ttl=60)
def load_fields():
    sb = get_supabase()
    res = (
        sb.table("fields")
        .select("id, name_fr, name_en, name_ar, sort_order, open_for_all")
        .order("sort_order", desc=False)
        .execute()
    )
    return res.data or []


def save_order(ordered_fields):
    """Ré-indexe proprement sort_order = 1, 2, 3, ..., N dans Supabase."""
    sb = get_supabase()
    for idx, f in enumerate(ordered_fields, start=1):
        if f.get("sort_order") != idx:
            sb.table("fields").update({"sort_order": idx}).eq("id", f["id"]).execute()
    st.cache_data.clear()


def move_field(fields_list, old_idx, new_idx):
    new_idx = max(0, min(len(fields_list) - 1, new_idx))
    if old_idx == new_idx:
        return
    item = fields_list.pop(old_idx)
    fields_list.insert(new_idx, item)
    save_order(fields_list)
    st.rerun()


def field_label(f):
    return f.get("name_fr") or f.get("name_en") or f.get("name_ar") or f["id"]


# --- Chargement ---
st.divider()
fields = load_fields()

col_title, col_refresh = st.columns([6, 1])
with col_title:
    st.subheader(f"📚 Domaines ({len(fields)})")
with col_refresh:
    if st.button("🔄 Actualiser", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if not fields:
    st.info("Aucun domaine trouvé.")
    st.stop()

# --- Option 1 : Déplacement rapide par numéro ---
with st.container(border=True):
    st.markdown("**Déplacer un domaine par sa position (décale tous les autres automatiquement)**")
    c1, c2, c3 = st.columns([4, 2, 1.5])
    options = [f"#{i + 1} — {field_label(f)}" for i, f in enumerate(fields)]
    with c1:
        selected_idx = st.selectbox(
            "Domaine",
            options=range(len(fields)),
            format_func=lambda i: options[i],
            label_visibility="collapsed",
        )
    with c2:
        new_pos = st.number_input(
            "Nouvelle position",
            min_value=1,
            max_value=len(fields),
            value=selected_idx + 1,
            step=1,
            label_visibility="collapsed",
        )
    with c3:
        if st.button("Déplacer", type="primary", use_container_width=True):
            move_field(list(fields), selected_idx, int(new_pos) - 1)

st.write("")

# --- Option 2 : Tes cartes horizontales colorées directement en Drag & Drop ---
st.caption("Maintiens le clic sur une carte et déplace-la où tu veux, puis clique sur **Sauvegarder l'ordre**.")

labels_to_field = {}
initial_labels = []
color_rules = []
seen_labels = {}

for idx, f in enumerate(fields):
    is_open = bool(f.get("open_for_all"))
    status_icon = "🟢" if is_open else "🔒"
    base_name = (f.get("name_en") or f.get("name_fr") or f.get("name_ar") or f["id"]).strip()
    label = f"{status_icon} {base_name}"

    # Évite les collisions si deux domaines ont exactement le même nom anglais
    count = seen_labels.get(label, 0)
    seen_labels[label] = count + 1
    if count > 0:
        label = label + ("\u200b" * count)

    labels_to_field[label] = f
    initial_labels.append(label)

    # Couleur latérale variée + fond vert (Ouvert) ou rouge très léger (Pro)
    accent = PALETTE[idx % len(PALETTE)]
    bg = "#F0FDF4" if is_open else "#FEF2F2"
    color_rules.append(
        f".sortable-item:nth-child({idx + 1}) {{ border-left: 6px solid {accent} !important; background-color: {bg} !important; }}"
    )

custom_style = f"""
.sortable-component {{
    width: 100% !important;
    max-width: 100% !important;
    padding: 4px 0 !important;
}}
.sortable-container {{
    width: 100% !important;
    max-width: 100% !important;
    min-width: 100% !important;
    background: transparent !important;
    padding: 4px !important;
    margin: 0 !important;
    flex: 1 1 100% !important;
}}
.sortable-container-body {{
    display: grid !important;
    grid-template-columns: repeat(5, minmax(0, 1fr)) !important;
    gap: 10px !important;
    width: 100% !important;
    align-items: start !important;
}}
.sortable-item {{
    box-sizing: border-box !important;
    width: 100% !important;
    min-width: 0 !important;
    height: 68px !important;
    min-height: 68px !important;
    max-height: 68px !important;
    margin: 0 !important;
    padding: 10px 12px !important;
    border-radius: 10px !important;
    border-top: 1px solid #E5E7EB !important;
    border-right: 1px solid #E5E7EB !important;
    border-bottom: 1px solid #E5E7EB !important;
    color: #111827 !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    line-height: 1.3 !important;
    cursor: grab !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    text-align: center !important;
    overflow: hidden !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
}}
.sortable-item:active {{
    cursor: grabbing !important;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.12) !important;
}}
{"".join(color_rules)}
"""

sorted_labels = sort_items(
    initial_labels,
    direction="horizontal",
    custom_style=custom_style,
    key="fields_drag_drop_grid",
)

# Vérification sûre pour éviter tout KeyError après un rerun
valid_sorted = [lbl for lbl in sorted_labels if lbl in labels_to_field]
if len(valid_sorted) == len(initial_labels) and valid_sorted != initial_labels:
    c_info, c_save = st.columns([4, 1.5])
    with c_info:
        st.warning("Ordre modifié — clique sur **Sauvegarder l'ordre** pour enregistrer dans Supabase.")
    with c_save:
        if st.button("💾 Sauvegarder l'ordre", type="primary", use_container_width=True):
            reordered = [labels_to_field[lbl] for lbl in valid_sorted]
            save_order(reordered)
            st.success("Nouvel ordre enregistré !")
            st.rerun()