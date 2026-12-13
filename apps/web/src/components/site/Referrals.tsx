"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Check, Copy, Users } from "@phosphor-icons/react";
import { formatRub, getToken, pluralRu, siteApi, type Referrals as ReferralsData } from "@/lib/siteApi";

export default function Referrals() {
  const router = useRouter();
  const [data, setData] = useState<ReferralsData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await siteApi.referrals());
      setError(null);
    } catch (e) {
      if (!getToken()) {
        router.replace("/login");
        return;
      }
      setError(e instanceof Error ? e.message : "Не удалось загрузить данные.");
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    load();
  }, [load, router]);

  function copy(text: string, which: "code" | "link") {
    navigator.clipboard?.writeText(text).then(() => {
      if (which === "code") {
        setCopiedCode(true);
        setTimeout(() => setCopiedCode(false), 2000);
      } else {
        setCopiedLink(true);
        setTimeout(() => setCopiedLink(false), 2000);
      }
    });
  }

  if (!data) {
    return <div className="loading-state" role="status">{error ?? "Загружаем реферальную систему…"}</div>;
  }

  return (
    <div className="site-container">
      <div className="page-heading">
        <div>
          <div className="site-eyebrow">РЕФЕРАЛЬНАЯ СИСТЕМА</div>
          <h1>Приглашайте — получайте баланс.</h1>
          <p className="site-panel-description">
            Другу — скидка 25% на первый заказ, вам — 10% со всех его оплат на внутренний баланс.
          </p>
        </div>
      </div>
      {error && <div className="site-alert" role="alert">{error}</div>}

      <div className="referrals-grid">
        <section className="site-panel ref-code-panel">
          <h2>Ваш код</h2>
          <div className="ref-code" aria-label="Ваш реферальный код">{data.code}</div>
          <div className="button-row">
            <button type="button" onClick={() => copy(data.code, "code")} className="site-btn site-btn--dark site-btn--small" aria-live="polite">
              {copiedCode ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}
              {copiedCode ? "Скопировано" : "Скопировать код"}
            </button>
            <button type="button" onClick={() => copy(data.link, "link")} className="site-btn site-btn--outline site-btn--small" aria-live="polite">
              {copiedLink ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}
              {copiedLink ? "Ссылка скопирована" : "Скопировать ссылку"}
            </button>
          </div>
          <p className="site-muted">Код вводится при регистрации — либо переходят по ссылке.</p>
        </section>

        <section className="site-panel ref-balance-panel">
          <h2>Внутренний баланс</h2>
          <div className="ref-balance-value">{formatRub(data.balance)}</div>
          <p className="site-muted">
            Пополнить нельзя — только заработать рефералами. Списывается в корзине, покрывает до 100% чека.
          </p>
        </section>

        <section className="site-panel ref-stats-panel">
          <div className="admin-stats">
            <div className="admin-stat">
              <span>Приглашено</span>
              <strong>{data.invited}</strong>
            </div>
            <div className="admin-stat">
              <span>Оплатили</span>
              <strong>{data.paid_count}</strong>
            </div>
            <div className="admin-stat">
              <span>Заработано</span>
              <strong>{formatRub(data.earned_total)}</strong>
            </div>
          </div>
        </section>
      </div>

      <section className="site-panel ref-rules">
        <h2>Как это работает</h2>
        <ul className="ref-rules-list">
          <li>Поделитесь кодом — друг вводит его при регистрации.</li>
          <li>Его первый заказ автоматически идёт со скидкой 25%.</li>
          <li>Вам капает 10% с каждой его оплаты — навсегда, без лимита.</li>
          <li>Баланс тратится в корзине на подписку. С промокодом не совмещается.</li>
        </ul>
      </section>

      <section className="site-panel ref-list-panel">
        <h2>
          <Users size={20} aria-hidden /> Ваши рефералы
        </h2>
        {data.referrals.length === 0 ? (
          <p className="site-muted">Пока никого нет — отправьте код первому другу.</p>
        ) : (
          <ul className="order-list">
            {data.referrals.map((r, i) => (
              <li key={i}>
                <div className="order-info">
                  <strong>{r.label}</strong>
                  <small>
                    {r.orders_paid} {pluralRu(r.orders_paid, "оплата", "оплаты", "оплат")} · {formatRub(r.paid_total)}
                  </small>
                </div>
                <div className="order-amount">+{formatRub(r.bonus_total)}</div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
