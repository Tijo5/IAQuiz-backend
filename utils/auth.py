# utils/auth.py
import hmac
import os
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)


def _get_admin_password() -> str:
    # 1. Essaye st.secrets (Streamlit Cloud)
    try:
        val = st.secrets.get("ADMIN_PASSWORD", "")
        if val:
            return str(val).strip()
    except Exception:
        pass

    # 2. Sinon, lit depuis le fichier .env (local)
    return os.getenv("ADMIN_PASSWORD", "").strip()


def require_admin_password():
    if st.session_state.get("admin_authenticated"):
        return

    st.title("Admin Access")
    pwd = st.text_input("Password", type="password", key="admin_pwd_input")
    if st.button("Login"):
        expected = _get_admin_password()
        if not expected:
            st.error("ADMIN_PASSWORD introuvable dans .env ou secrets.toml")
        elif hmac.compare_digest(pwd, expected):
            st.session_state["admin_authenticated"] = True
            st.rerun()
        else:
            st.error("Invalid password")
    st.stop()