"""Send certification results using authenticated TLS SMTP."""
import smtplib
import ssl
from email.message import EmailMessage
from flask import current_app
from html import escape


def notice_message(application, job_no=None):
    message = EmailMessage()
    message["From"] = f"Empathia <{current_app.config['SMTP_USER']}>"
    message["To"] = application.email
    if application.status == "approved":
        message["Subject"] = "[Empathia]心理辅导老师认证通过"
        message.set_content(f"您的心理辅导老师账号工号是  {job_no}\n初始密码为123456（请及时更改）")
        message.add_alternative(
            f"""<html><body style="font-family:sans-serif;color:#203c36;line-height:1.8">
            <h2>心理辅导老师认证通过</h2>
            <p>您的心理辅导老师账号工号是&nbsp; <strong>{escape(job_no)}</strong><br>
            初始密码为123456 <span style="color:#c52f31">（请及时更改）</span></p>
            <p><a href="https://empathia.top/login">进入 Empathia</a></p>
            </body></html>""", subtype="html")
    else:
        message["Subject"] = "[Empathia]心理辅导老师认证审核结果"
        message.set_content("您的心理辅导老师认证申请未通过。\n审核意见：" + (application.remark or "请补充资料后重新申请。"))
    return message


def send_notice(application, job_no=None):
    cfg = current_app.config
    if not cfg["SMTP_USER"] or not cfg["SMTP_PASSWORD"]:
        raise RuntimeError("SMTP未配置")
    with smtplib.SMTP_SSL(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=15,
                          context=ssl.create_default_context()) as server:
        server.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
        server.send_message(notice_message(application, job_no))
