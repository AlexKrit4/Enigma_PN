"""Anti-abuse registration checks and block-reason catalogue."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import RegistrationWhitelist, User

DATA_FILE = Path(__file__).resolve().parent.parent / "disposable_domains.txt"

# IPs of our own VPN exit nodes. Nobody can legitimately register through the VPN
# before having an account, so registrations sourced from these IPs are always abuse.
VPN_NODE_IPS = {"31.76.245.81", "2.26.225.86", "13.143.133.108"}

MAX_TRIALS_PER_IP_30D = 2  # 3rd registration from the same IP within 30 days is rejected

SUPPORT_EMAIL = "support.enigmapn@gmail.com"


@lru_cache(maxsize=1)
def disposable_domains() -> frozenset[str]:
    try:
        return frozenset(
            line.strip().lower()
            for line in DATA_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        )
    except Exception:
        return frozenset()


def _looks_generated(local: str) -> bool:
    """Heuristic: random-looking email local part (consonant soup / long digit mixes)."""
    if len(local) < 8:
        return False
    letters = re.sub(r"[^a-z]", "", local)
    if len(letters) >= 8:
        vowels = len(re.findall(r"[aeiouy]", letters))
        if vowels / len(letters) < 0.2:
            return True
    if re.fullmatch(r"[a-z]{1,3}\d{6,}", local):
        return True
    if re.fullmatch(r"(?:[bcdfghjklmnpqrstvwxz]{2,}){3,}\d*", local):
        return True
    return False


async def is_whitelisted(db: AsyncSession, email: str) -> bool:
    res = await db.execute(
        select(RegistrationWhitelist).where(RegistrationWhitelist.email == email.lower())
    )
    return res.scalar_one_or_none() is not None


async def registration_block_reason(
    db: AsyncSession, email: str, ip: str | None
) -> str | None:
    """Return a human-readable denial reason, or None when registration is allowed."""
    email = email.strip().lower()
    if await is_whitelisted(db, email):
        return None

    domain = email.rsplit("@", 1)[-1] if "@" in email else ""
    if domain in disposable_domains():
        return (
            "Регистрация с одноразовых (временных) почтовых сервисов запрещена. "
            "Пожалуйста, используйте постоянный адрес электронной почты."
        )

    local = email.split("@", 1)[0]
    common = {"gmail.com", "yandex.ru", "ya.ru", "mail.ru", "bk.ru", "inbox.ru", "list.ru",
              "internet.ru", "outlook.com", "hotmail.com", "icloud.com", "yahoo.com",
              "rambler.ru", "proton.me", "protonmail.com", "gmx.com", "gmx.net"}
    if domain not in common and _looks_generated(local):
        return (
            "Адрес электронной почты выглядит автоматически сгенерированным. "
            "Пожалуйста, используйте ваш настоящий постоянный email."
        )

    if ip and ip in VPN_NODE_IPS:
        return (
            "Регистрация через VPN-серверы сервиса запрещена. "
            "Отключите VPN и зарегистрируйтесь с вашего обычного IP-адреса."
        )

    if ip:
        cutoff = func.now() - func.make_interval(0, 0, 0, 30)
        cnt = (
            await db.execute(
                select(func.count(User.id)).where(
                    User.registration_ip == ip,
                    User.created_at > cutoff,
                )
            )
        ).scalar() or 0
        if cnt >= MAX_TRIALS_PER_IP_30D:
            return (
                "С вашего IP-адреса уже было создано несколько аккаунтов за последние 30 дней. "
                "Повторные бесплатные периоды на одном IP ограничены."
            )
    return None


# ── Block reasons catalogue (referenced in the User Agreement, sections 4 and 5) ──
# code: (title, agreement clause, email paragraph)
BLOCK_REASONS: dict[str, dict[str, str]] = {
    "trial_abuse": {
        "title": "Злоупотребление пробным периодом",
        "clause": "п. 4.2",
        "text": "выявлено злоупотребление условиями предоставления пробной VPN-подписки: создание нескольких аккаунтов с целью повторного получения бесплатного пробного периода",
    },
    "multi_account": {
        "title": "Мультиаккаунты",
        "clause": "п. 4.3",
        "text": "выявлено создание и использование нескольких связанных аккаунтов в обход ограничений платформы",
    },
    "disposable_email": {
        "title": "Одноразовая почта",
        "clause": "п. 4.4",
        "text": "аккаунт зарегистрирован с использованием одноразового (временного) почтового сервиса, что нарушает правила регистрации",
    },
    "vpn_registration": {
        "title": "Регистрация через VPN сервиса",
        "clause": "п. 4.5",
        "text": "регистрация аккаунта выполнена через VPN-серверы сервиса с целью сокрытия реального IP-адреса при злоупотреблении бесплатными периодами",
    },
    "shared_account": {
        "title": "Передача доступа третьим лицам",
        "clause": "п. 4.6",
        "text": "выявлена передача доступа к аккаунту третьим лицам либо использование аккаунта неограниченным кругом лиц",
    },
    "resale": {
        "title": "Перепродажа доступа",
        "clause": "п. 4.7",
        "text": "выявлена перепродажа или коммерческое распространение доступа к сервису без письменного согласования с администрацией",
    },
    "traffic_abuse": {
        "title": "Аномальное потребление трафика",
        "clause": "п. 4.8",
        "text": "зафиксировано аномально высокое потребление трафика, создающее чрезмерную нагрузку на инфраструктуру и ухудшающее качество сервиса для других пользователей",
    },
    "service_attack": {
        "title": "Атаки на инфраструктуру",
        "clause": "п. 4.9",
        "text": "выявлены попытки вмешательства в работу инфраструктуры сервиса, сканирование, подбор учётных данных или иные действия, направленные на нарушение работы платформы",
    },
    "illegal_activity": {
        "title": "Противоправная деятельность",
        "clause": "п. 4.10",
        "text": "аккаунт использовался для деятельности, нарушающей законодательство либо права третьих лиц",
    },
    "spam_botnet": {
        "title": "Спам и ботнет-активность",
        "clause": "п. 4.11",
        "text": "выявлена рассылка спама, участие в ботнет-активности или иная автоматизированная вредоносная активность с использованием аккаунта",
    },
    "payment_fraud": {
        "title": "Мошенничество при оплате",
        "clause": "п. 4.12",
        "text": "выявлено использование украденных или чужих платёжных средств либо необоснованные запросы на возврат платежей после использования сервиса",
    },
    "chargeback": {
        "title": "Необоснованный чарджбэк",
        "clause": "п. 4.13",
        "text": "инициирован необоснованный возврат платежа (чарджбэк) после фактического использования услуг сервиса",
    },
    "license_violation": {
        "title": "Нарушение лицензионных ограничений",
        "clause": "п. 4.14",
        "text": "выявлено систематическое превышение лимита устройств либо обход технических ограничений подписки",
    },
    "bot_signup": {
        "title": "Автоматизированная регистрация",
        "clause": "п. 4.15",
        "text": "регистрация аккаунта выполнена автоматизированными средствами (скриптами/ботами) в нарушение правил платформы",
    },
    "impersonation": {
        "title": "Выдача себя за другого",
        "clause": "п. 4.16",
        "text": "выявлены попытки выдать себя за другого пользователя, администрацию или персонал сервиса",
    },
    "suspicious_activity": {
        "title": "Подозрительная активность",
        "clause": "п. 4.1",
        "text": "выявлена подозрительная активность, связанная с использованием вашего аккаунта",
    },
    "other": {
        "title": "Другое нарушение соглашения",
        "clause": "п. 4.17",
        "text": "выявлено нарушение условий Пользовательского соглашения",
    },
}
