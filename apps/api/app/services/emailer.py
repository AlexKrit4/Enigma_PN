"""Отправка писем с кодом подтверждения: Resend HTTPS API или SMTP (smtplib в threadpool)."""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

import httpx
import structlog

from app.config import Settings, get_settings

log = structlog.get_logger(__name__)


def smtp_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(settings.smtp_host and settings.smtp_user and settings.smtp_password)


def _is_resend(settings: Settings) -> bool:
    return settings.smtp_host.rstrip(".").lower() == "smtp.resend.com"


async def _send_resend(
    settings: Settings, to_addr: str, subject: str, body: str, html: str | None = None, reply_to: str | None = None
) -> None:
    """Resend HTTPS API — используется, когда провайдер блокирует исходящие SMTP-порты."""
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.smtp_password}"},
            json={
                "from": settings.smtp_from or settings.smtp_user,
                "to": [to_addr],
                "subject": subject,
                "text": body,
                **({"html": html} if html else {}),
                **({"reply_to": reply_to} if reply_to else {}),
            },
        )
        resp.raise_for_status()


def _send_smtp(
    settings: Settings, to_addr: str, subject: str, body: str, html: str | None = None, reply_to: str | None = None
) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to_addr
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    if settings.smtp_starttls or settings.smtp_port == 587:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=20, context=ssl.create_default_context()
        ) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)


async def send_verification_code(email: str, code: str, settings: Settings | None = None) -> bool:
    """Отправить код на почту. Без SMTP-настроек — пишет код в лог и возвращает False."""
    settings = settings or get_settings()
    brand = settings.brand_name
    subject = f"{brand}: код подтверждения"
    body = (
        f"Ваш код подтверждения: {code}\n\n"
        f"Введите его на сайте, чтобы активировать пробный период. "
        f"Код действует 10 минут.\n\n"
        f"Если вы не регистрировались на {settings.web_domain}, просто удалите это письмо.\n\n"
        f"— {brand}"
    )
    if not smtp_configured(settings):
        log.warning("smtp_not_configured_code_logged", email=email, code=code)
        return False
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, body)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, body)
        log.info("verification_email_sent", email=email)
        return True
    except Exception as exc:
        log.error("verification_email_failed", email=email, error=str(exc))
        raise


SUPPORT_EMAIL = "support.enigmapn@gmail.com"


def _days_phrase(days: int) -> str:
    n = abs(days) % 100
    if 11 <= n <= 14 or n % 10 in (0, 5, 6, 7, 8, 9):
        return f"{days} дополнительных дней"
    if n % 10 == 1:
        return f"{days} дополнительный день"
    return f"{days} дополнительных дня"


def _bonus_email(days: int, url: str, site_url: str, site_host: str) -> tuple[str, str]:
    phrase = _days_phrase(days)
    text = (
        "Здравствуйте!\n\n"
        "У нас для вас приятная новость!\n\n"
        "Мы ценим, что вы выбираете Enigma-pn, и хотим сделать ваше использование сервиса ещё приятнее.\n\n"
        "В знак благодарности мы подготовили для вас небольшой подарок:\n\n"
        f"+{phrase} VPN-подписки!\n\n"
        "Хотите получить подарок? Всё просто! Нажмите на ссылку ниже, чтобы перейти на страницу активации "
        f"и получить {phrase.split(' ', 1)[0]} {phrase.split(' ', 1)[1]} подписки Enigma-pn.\n\n"
        "Не упустите возможность продлить использование VPN и получить ещё больше свободы в интернете!\n\n"
        f"{url}\n\n"
        "Спасибо, что остаётесь с Enigma-pn!\n\n"
        "С заботой о вас,\n"
        "Команда Enigma-pn\n\n"
        f"{site_host}\n"
    )
    p = 'style="margin:0 0 16px;font-size:16px;line-height:1.55;color:#252622"'
    html = f"""<!doctype html>
<html lang="ru"><body style="margin:0;padding:0;background:#f4f2ec">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f2ec;padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border:1px solid #e3e0d6;font-family:Arial,Helvetica,sans-serif">
<tr><td style="padding:32px 32px 8px">
<p {p}>Здравствуйте!</p>
<p {p}>У нас для вас приятная новость!</p>
<p {p}>Мы ценим, что вы выбираете Enigma-pn, и хотим сделать ваше использование сервиса ещё приятнее.</p>
<p {p}>В знак благодарности мы подготовили для вас небольшой подарок:</p>
<p style="margin:0 0 20px;font-size:22px;font-weight:bold;color:#252622">+{phrase} VPN-подписки!</p>
<p {p}>Хотите получить подарок? Всё просто! Нажмите на кнопку ниже, чтобы перейти на страницу активации и получить {phrase} подписки Enigma-pn.</p>
<p {p}>Не упустите возможность продлить использование VPN и получить ещё больше свободы в интернете!</p>
<p style="margin:8px 0 24px"><a href="{url}" style="display:inline-block;background:#252622;color:#ffffff;text-decoration:none;padding:14px 28px;font-size:16px;font-weight:bold">Получить подарок</a></p>
<p style="margin:0 0 24px;font-size:13px;color:#6b6a63;word-break:break-all">Или откройте ссылку: <a href="{url}" style="color:#252622">{url}</a></p>
<p {p}>Спасибо, что остаётесь с Enigma-pn!</p>
<p {p}>С заботой о вас,<br>Команда Enigma-pn</p>
</td></tr>
<tr><td style="padding:16px 32px 28px;border-top:1px solid #e3e0d6;font-size:13px;color:#6b6a63">
<a href="{site_url}" style="color:#252622">{site_host}</a>
</td></tr>
</table></td></tr></table></body></html>"""
    return text, html


async def send_bonus_email(email: str, days: int, url: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not smtp_configured(settings):
        log.warning("smtp_not_configured_bonus_email", email=email)
        return False
    site_host = settings.web_domain
    text, html = _bonus_email(days, url, f"https://{site_host}/", site_host)
    subject = f"Подарок от Enigma-pn: +{_days_phrase(days)} VPN"
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, text, html, SUPPORT_EMAIL)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, text, html, SUPPORT_EMAIL)
    except Exception as exc:
        log.error("bonus_email_failed", email=email, error=str(exc))
        return False
    log.info("bonus_email_sent", email=email)
    return True


def _rank_email(rank_name: str, days: int, url: str, site_url: str, site_host: str) -> tuple[str, str]:
    phrase = _days_phrase(days)
    text = (
        "Здравствуйте!\n\n"
        f"Поздравляем, вы поднялись на новый VIP-уровень — {rank_name}!\n\n"
        "Вы так много пользуетесь Enigma-pn, что мы не могли это не отметить.\n\n"
        "В знак благодарности мы подготовили для вас подарок:\n\n"
        f"+{phrase} VPN-подписки!\n\n"
        "Хотите получить подарок? Всё просто! Нажмите на ссылку ниже, чтобы перейти на страницу активации "
        f"и получить {phrase} подписки Enigma-pn.\n\n"
        f"{url}\n\n"
        "Спасибо, что остаётесь с Enigma-pn!\n\n"
        "С заботой о вас,\n"
        "Команда Enigma-pn\n\n"
        f"{site_host}\n"
    )
    p = 'style="margin:0 0 16px;font-size:16px;line-height:1.55;color:#252622"'
    html = f"""<!doctype html>
<html lang="ru"><body style="margin:0;padding:0;background:#f4f2ec">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f2ec;padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border:1px solid #e3e0d6;font-family:Arial,Helvetica,sans-serif">
<tr><td style="padding:32px 32px 8px">
<p style="margin:0 0 16px;font-size:40px;line-height:1">&#11088;</p>
<p {p}>Здравствуйте!</p>
<p style="margin:0 0 16px;font-size:20px;font-weight:bold;color:#252622">Поздравляем, вы поднялись на новый VIP-уровень — {rank_name}!</p>
<p {p}>Вы так много пользуетесь Enigma-pn, что мы не могли это не отметить.</p>
<p {p}>В знак благодарности мы подготовили для вас подарок:</p>
<p style="margin:0 0 20px;font-size:22px;font-weight:bold;color:#252622">+{phrase} VPN-подписки!</p>
<p {p}>Хотите получить подарок? Всё просто! Нажмите на кнопку ниже, чтобы перейти на страницу активации и получить {phrase} подписки Enigma-pn.</p>
<p style="margin:8px 0 24px"><a href="{url}" style="display:inline-block;background:#252622;color:#ffffff;text-decoration:none;padding:14px 28px;font-size:16px;font-weight:bold">Получить подарок</a></p>
<p style="margin:0 0 24px;font-size:13px;color:#6b6a63;word-break:break-all">Или откройте ссылку: <a href="{url}" style="color:#252622">{url}</a></p>
<p {p}>Спасибо, что остаётесь с Enigma-pn!</p>
<p {p}>С заботой о вас,<br>Команда Enigma-pn</p>
</td></tr>
<tr><td style="padding:16px 32px 28px;border-top:1px solid #e3e0d6;font-size:13px;color:#6b6a63">
<a href="{site_url}" style="color:#252622">{site_host}</a>
</td></tr>
</table></td></tr></table></body></html>"""
    return text, html


async def send_rank_email(email: str, rank_name: str, days: int, url: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not smtp_configured(settings):
        log.warning("smtp_not_configured_rank_email", email=email)
        return False
    site_host = settings.web_domain
    text, html = _rank_email(rank_name, days, url, f"https://{site_host}/", site_host)
    subject = f"Новый VIP-уровень {rank_name}: подарок +{_days_phrase(days)} VPN"
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, text, html, SUPPORT_EMAIL)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, text, html, SUPPORT_EMAIL)
    except Exception as exc:
        log.error("rank_email_failed", email=email, error=str(exc))
        return False
    log.info("rank_email_sent", email=email, rank=rank_name)
    return True
