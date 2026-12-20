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


def _bonus_email(days: int, url: str, site_host: str) -> str:
    phrase = _days_phrase(days)
    return (
        "Здравствуйте!\n\n"
        "Мы ценим, что вы выбираете Enigma-pn, и подготовили для вас подарок: "
        f"+{phrase} VPN-подписки.\n\n"
        "Чтобы получить его, перейдите по ссылке и нажмите «Получить» в личном кабинете:\n\n"
        f"{url}\n\n"
        "Спасибо, что остаётесь с Enigma-pn.\n\n"
        "С заботой о вас,\n"
        "Команда Enigma-pn\n"
        f"{site_host}\n"
    )


async def send_bonus_email(email: str, days: int, url: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not smtp_configured(settings):
        log.warning("smtp_not_configured_bonus_email", email=email)
        return False
    body = _bonus_email(days, url, settings.web_domain)
    subject = f"Enigma-pn: вам начислены {_days_phrase(days)} подписки"
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, body, None, SUPPORT_EMAIL)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, body, None, SUPPORT_EMAIL)
    except Exception as exc:
        log.error("bonus_email_failed", email=email, error=str(exc))
        return False
    log.info("bonus_email_sent", email=email)
    return True

def _rank_email(rank_name: str, days: int, url: str, site_host: str) -> str:
    phrase = _days_phrase(days)
    return (
        "Здравствуйте!\n\n"
        f"Вы достигли нового VIP-уровня — {rank_name}.\n\n"
        f"За это вам полагается подарок: +{phrase} VPN-подписки.\n\n"
        "Чтобы получить его, перейдите по ссылке и нажмите «Получить» в личном кабинете:\n\n"
        f"{url}\n\n"
        "Спасибо, что остаётесь с Enigma-pn.\n\n"
        "С заботой о вас,\n"
        "Команда Enigma-pn\n"
        f"{site_host}\n"
    )


async def send_rank_email(email: str, rank_name: str, days: int, url: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not smtp_configured(settings):
        log.warning("smtp_not_configured_rank_email", email=email)
        return False
    body = _rank_email(rank_name, days, url, settings.web_domain)
    subject = f"Enigma-pn: новый VIP-уровень {rank_name}"
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, body, None, SUPPORT_EMAIL)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, body, None, SUPPORT_EMAIL)
    except Exception as exc:
        log.error("rank_email_failed", email=email, error=str(exc))
        return False
    log.info("rank_email_sent", email=email, rank=rank_name)
    return True

def _block_email_text(user_email: str, reason_text: str, clause: str) -> str:
    parts = [
        "Уважаемый пользователь!",
        "",
        "Службой безопасности Enigma-pn была выявлена подозрительная активность, связанная с использованием вашего аккаунта.",
        "",
        f"По результатам предварительной проверки принято решение ограничить доступ к аккаунту {user_email}.",
        "",
        "Обращаем ваше внимание на следующие обстоятельства:",
        "",
        f"Блокировка аккаунта. Доступ к указанному аккаунту заблокирован: {reason_text} ({clause} Пользовательского соглашения).",
        "",
        "Связанные аккаунты. В соответствии с пунктом 4 Пользовательского соглашения, другие аккаунты, которые могут быть связаны с выявленными нарушениями, также могут быть подвергнуты дополнительной проверке и последующей блокировке.",
        "",
        "Обязательная верификация. Согласно пункту 5.1 Пользовательского соглашения, для рассмотрения вопроса о восстановлении доступа необходимо пройти процедуру верификации и подтвердить принадлежность аккаунта.",
        "",
        "Повторные нарушения. Обращаем особое внимание, что дальнейшие попытки злоупотребления условиями предоставления пробной VPN-подписки, в том числе создание дополнительных аккаунтов с целью повторного получения бесплатного пробного периода, будут рассматриваться как нарушение правил платформы. Все выявленные аккаунты, участвующие в подобных действиях, могут быть заблокированы.",
        "",
        "Порядок дальнейших действий",
        "",
        "Для рассмотрения возможности восстановления доступа к аккаунту необходимо пройти предусмотренную процедуру верификации. Для этого обратитесь на эту же почту (support.enigmapn@gmail.com) для получения инструкции прохождения верификации.",
        "",
        "До завершения проверки и подтверждения соответствия аккаунта правилам платформы действующие ограничения сохраняются.",
        "",
        "Мы рекомендуем внимательно ознакомиться с Пользовательским соглашением, в частности с пунктами 4 и 5.1.",
        "",
        "Благодарим за понимание и сотрудничество.",
        "",
        "С уважением,",
        "Служба безопасности Enigma-pn",
        "support.enigmapn@gmail.com",
    ]
    return chr(10).join(parts)

async def send_block_email(email: str, reason_text: str, clause: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not smtp_configured(settings):
        log.warning("block_email_no_smtp", email=email)
        return False
    subject = "Enigma-pn: доступ к аккаунту ограничен"
    body = _block_email_text(email, reason_text, clause)
    try:
        if _is_resend(settings):
            await _send_resend(settings, email, subject, body, None, SUPPORT_EMAIL)
        else:
            await asyncio.to_thread(_send_smtp, settings, email, subject, body, None, SUPPORT_EMAIL)
    except Exception as exc:
        log.error("block_email_failed", email=email, error=str(exc))
        return False
    return True

