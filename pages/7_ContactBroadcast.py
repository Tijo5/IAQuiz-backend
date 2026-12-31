# pages/7_ContactBroadcast.py
import os
import re
import smtplib
import streamlit as st
from email.mime.text import MIMEText
from email.utils import formataddr
from utils.supabase_client import get_supabase

from utils.auth import require_admin_password


st.set_page_config(page_title="Contact & Broadcast", layout="wide")

require_admin_password()
st.header("Contact & Broadcast")

sb = get_supabase()

COUNTRY_OPTIONS = {
    "Mauritanie (+222)": "+222",
    "France (+33)": "+33",
}

def split_e164(phone: str | None) -> tuple[str, str]:
    """Détecte l'indicatif (+222 ou +33) et extrait le numéro local."""
    p = (phone or "").strip()
    if p.startswith("+33"):
        return "France (+33)", p[3:]
    if p.startswith("+222"):
        return "Mauritanie (+222)", p[4:]
    return "Mauritanie (+222)", p.lstrip("+")

def normalize_whatsapp(country_code: str, raw_local: str) -> str | None:
    """Nettoie le numéro (enlève espaces, tirets et le 0 initial en France)."""
    digits = re.sub(r"\D", "", raw_local or "")
    if not digits:
        return None
    if country_code == "+33" and digits.startswith("0"):
        digits = digits[1:]
    return f"{country_code}{digits}"

def get_config():
    r = sb.table("app_config").select("*").eq("id", "main").maybe_single().execute()
    return r.data or {"id": "main"}

def save_config(whatsapp_e164: str | None, sender_email: str | None, broadcast_enabled: bool):
    payload = {
        "id": "main",
        "whatsapp_e164": (whatsapp_e164 or None),
        "sender_email": (sender_email or None),
        "broadcast_enabled": bool(broadcast_enabled),
    }
    return sb.table("app_config").upsert(payload).execute()

def list_recipient_emails():
    r = sb.table("profiles").select("email").not_.is_("email", None).execute()
    emails = [row["email"] for row in (r.data or []) if row.get("email")]
    seen = set()
    dedup = []
    for e in emails:
        ee = (e or "").strip().lower()
        if ee and ee not in seen:
            seen.add(ee)
            dedup.append(ee)
    return dedup

def send_email_smtp(sender_email: str, sender_name: str, to_list: list[str], subject: str, body: str):
    """Simple SMTP bulk sender. Respects env vars:
       SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_USE_TLS (true/false)"""
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT") or "587")
    user = os.getenv("SMTP_USER")
    pwd  = os.getenv("SMTP_PASS")
    use_tls = (os.getenv("SMTP_USE_TLS", "true").lower() != "false")

    if not (host and user and pwd and sender_email):
        raise RuntimeError("SMTP is not configured. Please set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_USE_TLS in environment.")

    sent = 0
    for to in to_list:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = formataddr((sender_name, sender_email))
        msg["To"] = to

        with smtplib.SMTP(host, port, timeout=30) as s:
            if use_tls:
                s.starttls()
            s.login(user, pwd)
            s.sendmail(sender_email, [to], msg.as_string())
            sent += 1
    return sent

cfg = get_config()
default_country_label, default_local_num = split_e164(cfg.get("whatsapp_e164"))
country_labels = list(COUNTRY_OPTIONS.keys())

with st.container(border=True):
    st.subheader("Public contact settings (used by apps)")
    c0, c1, c2, c3 = st.columns([0.9, 1.1, 1.2, 0.8])

    with c0:
        selected_country = st.selectbox(
            "Country",
            options=country_labels,
            index=country_labels.index(default_country_label),
        )
        country_code = COUNTRY_OPTIONS[selected_country]

    with c1:
        placeholder = "06 12 34 56 78" if country_code == "+33" else "44 11 22 33"
        local_number = st.text_input(
            f"WhatsApp number ({country_code})",
            value=default_local_num,
            placeholder=placeholder,
        )

    with c2:
        sender = st.text_input("Sender email (for notifications)", value=cfg.get("sender_email") or "")

    with c3:
        enabled = st.toggle("Broadcast enabled", value=bool(cfg.get("broadcast_enabled")))
        st.caption("Enable/disable the broadcast UI below.")

    if st.button("Save settings"):
        w = normalize_whatsapp(country_code, local_number)
        if w:
            local_digits = w[len(country_code):]
            if country_code == "+33" and len(local_digits) != 9:
                st.error("Un numéro français doit contenir 9 chiffres (sans le 0 initial), ex. +33612345678")
                st.stop()
            if country_code == "+222" and len(local_digits) != 8:
                st.error("Un numéro mauritanien doit contenir 8 chiffres, ex. +22244112233")
                st.stop()

        save_config(w, sender.strip() or None, enabled)
        st.success(f"Saved ({w or 'no number'})")
        st.rerun()

st.divider()

st.subheader("Broadcast email")
st.caption("Send an announcement to all users with an email in profiles. Configure SMTP via env vars.")

subject = st.text_input("Subject", value="")
body = st.text_area("Message (plain text)", height=160, value="")
colA, colB, colC = st.columns([1, 1, 1])

with colA:
    if st.button("Preview recipients"):
        emails = list_recipient_emails()
        st.info(f"{len(emails)} recipients")
        st.code("\n".join(emails[:100]) + ("\n..." if len(emails) > 100 else ""), language="text")

with colB:
    if st.button("Send TEST to sender email"):
        if not sender:
            st.error("Set Sender email first.")
        else:
            try:
                n = send_email_smtp(sender, "Admin", [sender], subject or "(no subject)", body or "")
                st.success(f"Sent {n} test email(s).")
            except Exception as e:
                st.error(str(e))

with colC:
    if st.button("Send BROADCAST to all"):
        if not cfg.get("broadcast_enabled"):
            st.error("Broadcast disabled. Enable it above.")
        elif not sender:
            st.error("Set Sender email first.")
        else:
            emails = list_recipient_emails()
            if not emails:
                st.warning("No recipient emails found.")
            else:
                try:
                    n = send_email_smtp(sender, "Admin", emails, subject or "(no subject)", body or "")
                    st.success(f"Broadcast sent to {n} recipients.")
                except Exception as e:
                    st.error(str(e))
                    st.caption("Tip: If SMTP isn't set, export recipients and use your ESP.")
                    if st.button("Export recipients CSV"):
                        import pandas as pd
                        df = pd.DataFrame({"email": emails})
                        st.download_button("Download CSV", data=df.to_csv(index=False), file_name="recipients.csv", mime="text/csv")