# pages/7_ContactBroadcast.py
import os
import smtplib
import streamlit as st
from email.mime.text import MIMEText
from email.utils import formataddr
from utils.supabase_client import get_supabase

st.set_page_config(page_title="Contact & Broadcast", layout="wide")
st.header("Contact & Broadcast")

sb = get_supabase()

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
    # Assumes profiles.email is maintained (you already sync it)
    r = sb.table("profiles").select("email").not_.is_("email", None).execute()
    emails = [row["email"] for row in (r.data or []) if row.get("email")]
    # de-dup + normalize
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

    # Send individually to avoid huge BCC and provider throttles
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

with st.container(border=True):
    st.subheader("Public contact settings (used by apps)")
    c1, c2, c3 = st.columns([1.2, 1.2, 0.8])
    with c1:
        whatsapp = st.text_input("WhatsApp number (E.164, e.g. +22244112233)", value=cfg.get("whatsapp_e164") or "")
    with c2:
        sender = st.text_input("Sender email (for notifications)", value=cfg.get("sender_email") or "")
    with c3:
        enabled = st.toggle("Broadcast enabled", value=bool(cfg.get("broadcast_enabled")))
        st.caption("Enable/disable the broadcast UI below.")

    if st.button("Save settings"):
        # quick validate
        w = whatsapp.strip() or None
        if w and (not w.startswith("+") or not w[1:].isdigit() or len(w) < 8):
            st.error("WhatsApp must be E.164 like +22244112233")
        else:
            save_config(w, sender.strip() or None, enabled)
            st.success("Saved")
            st.rerun()

st.divider()

st.subheader("Broadcast email")
st.caption("Send an announcement to all users with an email in profiles. Configure SMTP via env vars.")

subject = st.text_input("Subject", value="")
body = st.text_area("Message (plain text)", height=160, value="")
colA, colB, colC = st.columns([1,1,1])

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
