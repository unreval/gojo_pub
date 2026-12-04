"""验证码邮件。开发时 AUTH_DEV_LOG_CODE=1 只打日志，不连 SMTP。"""
import os
import smtplib
from email.message import EmailMessage


def send_login_code(email, code):
    if os.environ.get('AUTH_DEV_LOG_CODE') == '1':
        # 这行以 AUTH_DEV_CODE 开头，日志过滤器会放行，方便开发和 CI 读取。
        print(f'AUTH_DEV_CODE email={email} code={code}', flush=True)
        return
    host = os.environ.get('SMTP_HOST', '')
    if not host:
        raise RuntimeError('smtp not configured')
    port = int(os.environ.get('SMTP_PORT', '587'))
    user = os.environ.get('SMTP_USER', '')
    password = os.environ.get('SMTP_PASS', '')
    sender = os.environ.get('SMTP_FROM', '') or user
    message = EmailMessage()
    message['Subject'] = '登录验证码'
    message['From'] = sender
    message['To'] = email
    message.set_content(f'验证码是 {code}，10 分钟内有效。')
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        if user:
            smtp.login(user, password)
        smtp.send_message(message)
