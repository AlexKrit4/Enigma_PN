"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Check, Gift } from "@phosphor-icons/react";
import { formatDate, getToken, pluralRu, siteApi, type MyBonus } from "@/lib/siteApi";

export default function Bonuses() {
  const router = useRouter();
  const [items, setItems] = useState<MyBonus[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [redeeming, setRedeeming] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const result = await siteApi.bonuses();
      setItems(result.items);
      setError(null);
    } catch (e) {
      if (!getToken()) {
        router.replace("/login?next=/bonuses");
        return;
      }
      setError(e instanceof Error ? e.message : "Не удалось загрузить бонусы.");
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login?next=/bonuses");
      return;
    }
    load();
  }, [load, router]);

  async function redeem(bonus: MyBonus) {
    setRedeeming(bonus.code);
    setError(null);
    setSuccess(null);
    try {
      const result = await siteApi.bonusRedeem(bonus.code);
      setItems((current) => current?.map((item) => (
        item.code === bonus.code ? { ...item, redeemed_at: new Date().toISOString() } : item
      )) ?? null);
      const days = result.days ?? bonus.days;
      setSuccess(`Начислено +${days} ${pluralRu(days, "день", "дня", "дней")}. Подписка до ${formatDate(result.ends_at)}`);
      window.dispatchEvent(new Event("enigma-bonuses"));
    } catch (e) {
      const message = e instanceof Error ? e.message : "Не удалось забрать бонус.";
      setError(message);
      if (message.toLowerCase().includes("недействителен")) {
        setItems((current) => current?.map((item) => (
          item.code === bonus.code ? { ...item, redeemed_at: new Date().toISOString() } : item
        )) ?? null);
        const refreshed = await siteApi.bonuses().catch(() => null);
        if (refreshed) setItems(refreshed.items);
        setError(message);
      }
    } finally {
      setRedeeming(null);
    }
  }

  if (!items) {
    return <div className="loading-state" role="status">{error ?? "Загружаем бонусы…"}</div>;
  }

  return (
    <div className="site-container">
      <div className="page-heading">
        <div>
          <div className="site-eyebrow">ЛИЧНЫЙ КАБИНЕТ</div>
          <h1>Бонусы</h1>
          <Link className="bonus-back" href="/cabinet">← Кабинет</Link>
        </div>
      </div>
      {success && <div className="site-alert site-alert--success" role="status">{success}</div>}
      {error && <div className="site-alert" role="alert">{error}</div>}
      {items.length === 0 ? (
        <p className="site-muted bonus-empty">Бонусов пока нет</p>
      ) : (
        <ul className="bonus-list">
          {items.map((bonus) => (
            <li className="bonus-row" key={bonus.code}>
              <div className="bonus-row-info">
                <strong className="bonus-days">+{bonus.days} {pluralRu(bonus.days, "день", "дня", "дней")}</strong>
                <small className="bonus-meta">
                  {bonus.source === "vip" ? "VIP-уровень" : "Подарок"} · {formatDate(bonus.created_at)}
                </small>
              </div>
              <div className="bonus-row-action">
                {bonus.redeemed_at ? (
                  <span className="bonus-redeemed"><Check size={16} aria-hidden /> Получено</span>
                ) : redeeming === bonus.code ? (
                  <button className="site-btn site-btn--orange site-btn--small" type="button" disabled>…</button>
                ) : (
                  <button
                    className="site-btn site-btn--orange site-btn--small"
                    type="button"
                    disabled={redeeming !== null}
                    onClick={() => redeem(bonus)}
                  >
                    <Gift size={16} aria-hidden /> Забрать
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
