import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger("auth.email")


class EmailService:
    @staticmethod
    def send_password_reset_email(
        to_email: str, reset_token: str, user_name: str | None = None
    ) -> bool:
        """
        Send password reset email containing the secure token link.
        If SMTP is not configured, logs the reset URL to console.
        """
        app_url = settings.APP_URL.rstrip("/")
        reset_link = f"{app_url}/auth/reset-password?token={reset_token}"
        display_name = user_name or to_email.split("@")[0]

        subject = f"[{settings.APP_NAME}] Yêu cầu đặt lại mật khẩu"

        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f8fafc; margin: 0; padding: 20px; }}
                .card {{ max-width: 520px; margin: 0 auto; background: #ffffff; border-radius: 12px; border: 1px solid #e2e8f0; padding: 32px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); }}
                .header {{ text-align: center; margin-bottom: 24px; }}
                .badge {{ display: inline-block; padding: 6px 12px; background: #ecfdf5; color: #059669; font-weight: bold; border-radius: 6px; font-size: 14px; }}
                .title {{ font-size: 20px; font-weight: bold; color: #0f172a; margin-top: 12px; }}
                .content {{ font-size: 14px; line-height: 1.6; color: #334155; margin: 16px 0; }}
                .btn-container {{ text-align: center; margin: 28px 0; }}
                .btn {{ background-color: #059669; color: #ffffff !important; padding: 12px 28px; font-size: 14px; font-weight: bold; text-decoration: none; border-radius: 8px; display: inline-block; }}
                .footer {{ font-size: 12px; color: #94a3b8; text-align: center; border-top: 1px solid #f1f5f9; padding-top: 16px; margin-top: 24px; }}
            </style>
        </head>
        <body>
            <div class="card">
                <div class="header">
                    <div class="badge">Daily Todo Security</div>
                    <div class="title">Khôi phục mật khẩu tài khoản</div>
                </div>
                <div class="content">
                    <p>Xin chào <strong>{display_name}</strong>,</p>
                    <p>Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản <strong>{to_email}</strong> trên hệ thống Daily Todo.</p>
                    <p>Vui lòng bấm vào nút bên dưới để tiến hành đặt lại mật khẩu mới (Liên kết này có hiệu lực trong <strong>15 phút</strong>):</p>
                </div>
                <div class="btn-container">
                    <a href="{reset_link}" class="btn">Đặt lại Mật khẩu</a>
                </div>
                <div class="content">
                    <p style="font-size: 12px; color: #64748b;">Nếu nút trên không bấm được, bạn có thể sao chép liên kết này vào trình duyệt:<br>
                    <a href="{reset_link}" style="color: #059669; word-break: break-all;">{reset_link}</a></p>
                    <p style="font-size: 12px; color: #ef4444;">Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email này hoặc liên hệ hỗ trợ.</p>
                </div>
                <div class="footer">
                    &copy; 2026 {settings.APP_NAME}. All rights reserved.
                </div>
            </div>
        </body>
        </html>
        """

        plain_text = f"""
        Xin chào {display_name},

        Bạn vừa yêu cầu đặt lại mật khẩu cho tài khoản {to_email}.
        Vui lòng truy cập liên kết sau để đặt lại mật khẩu (hiệu lực 15 phút):
        {reset_link}

        Nếu bạn không yêu cầu, vui lòng bỏ qua email này.
        """

        if not settings.SMTP_HOST or not settings.SMTP_USER:
            print("\n" + "=" * 70)
            print(" [DEV MODE EMAIL SERVICE - PASSWORD RESET LINK]")
            print(f" To: {to_email}")
            print(f" Reset URL: {reset_link}")
            print("=" * 70 + "\n")
            return True

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>"
            msg["To"] = to_email

            msg.attach(MIMEText(plain_text, "plain", "utf-8"))
            msg.attach(MIMEText(html_content, "html", "utf-8"))

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                if settings.SMTP_TLS:
                    server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.EMAILS_FROM_EMAIL, [to_email], msg.as_string())

            logger.info("Password reset email sent to %s", to_email)
            return True
        except Exception as e:
            logger.error("Failed to send password reset email to %s: %s", to_email, str(e))
            return False
