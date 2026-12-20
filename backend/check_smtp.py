"""Read local SMTP config and test authenticated TLS without sending mail."""
import smtplib
import ssl
from config import Config

try:
    with smtplib.SMTP_SSL(Config.SMTP_HOST, Config.SMTP_PORT, timeout=15,
                          context=ssl.create_default_context()) as server:
        server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
    print("SMTP login OK. No email sent.")
except Exception as exc:
    print("SMTP login failed:", type(exc).__name__, getattr(exc, "smtp_code", ""))
    raise SystemExit(1)
