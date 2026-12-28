"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Check, Gift, Star } from "@phosphor-icons/react";
import { formatTraffic, getToken, pluralRu, siteApi, type VipStatus } from "@/lib/siteApi";

function giftLabel(days: number): string {
  return `+${days} ${pluralRu(days, "день", "дня", "дней")}`;
}

export default function Vip() {
  const router = useRouter();
  const [data, setData] = useState<VipStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await siteApi.vip());
      setError(null);
    } catch (e) {
      if (!getToken()) {
        router.replace("/login?next=/vip");
        return;
      }
      setError(e instanceof Error ? e.message : "Не удалось загрузить данные.");
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login?next=/vip");
      return;
    }
    load();
  }, [load, router]);

  if (!data) {
    return <div className="loading-state" role="status">{error ?? "Загружаем VIP-уровни…"}</div>;
  }

  const from = data.rank?.threshold_bytes ?? 0;
  const to = data.next_rank?.threshold_bytes ?? from;
  const pct = data.next_rank ? Math.min(100, Math.max(0, ((data.traffic_bytes - from) / (to - from)) * 100)) : 100;

  return (
    <div className="site-container">
      <div className="page-heading">
        <div>
          <div className="site-eyebrow">VIP-УРОВНИ</div>
          <h1>Пользуйтесь — получайте подарки.</h1>
          <p className="site-panel-description">
            Чем больше трафика через Enigma-pn, тем выше уровень. За каждый новый уровень — бесплатные дни подписки на почту.
          </p>
        </div>
      </div>
      {error && <div className="site-alert" role="alert">{error}</div>}

      <section className="site-panel vip-current">
        <div className="vip-current-head">
          <div>
            <span className="site-muted">Ваш уровень</span>
            <h2><Star size={22} weight="fill" aria-hidden /> {data.rank?.name ?? "Без уровня"}</h2>
          </div>
          <div className="vip-traffic">
            <span className="site-muted">Трафик</span>
            <strong>{formatTraffic(data.traffic_bytes)}</strong>
          </div>
        </div>
        <div className="vip-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
          <div className="vip-bar-fill" style={{ width: `${pct}%` }} />
        </div>
        <div className="vip-bar-legend">
          <span>{data.rank?.name ?? "Старт"} · {formatTraffic(from)}</span>
          {data.next_rank ? (
            <span>{data.next_rank.name} · {formatTraffic(to)}</span>
          ) : (
            <span>Максимальный уровень</span>
          )}
        </div>
        {data.next_rank && (
          <p className="site-muted">
            До уровня «{data.next_rank.name}» осталось {formatTraffic(Math.max(0, to - data.traffic_bytes))}. Подарок: {giftLabel(data.next_rank.gift_days)} подписки.
          </p>
        )}
      </section>

      <section className="site-panel">
        <h2>Все уровни</h2>
        <ul className="vip-list">
          {data.ranks.map((r) => (
            <li key={r.index} className={r.reached ? "is-reached" : undefined}>
              <span className="vip-list-mark" aria-hidden>{r.reached ? <Check size={16} weight="bold" /> : r.index}</span>
              <div className="vip-list-info">
                <strong>{r.name}</strong>
                <small>от {formatTraffic(r.threshold_bytes)} трафика</small>
              </div>
              <div className="vip-list-gift"><Gift size={16} aria-hidden /> {giftLabel(r.gift_days)}</div>
            </li>
          ))}
        </ul>
      </section>

      <section className="site-panel ref-rules">
        <h2>Как это работает</h2>
        <ul className="ref-rules-list">
          <li>Учитывается весь трафик через VPN по вашей подписке.</li>
          <li>Дойдя до нового уровня, вы получите письмо со ссылкой на подарок.</li>
          <li>Подарок активируется в личном кабинете и добавляет дни к подписке.</li>
          <li>Уровень не сгорает — он только растёт.</li>
        </ul>
      </section>
    </div>
  );
}
