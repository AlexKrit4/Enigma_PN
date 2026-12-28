"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Gift, X, XCircle } from "@phosphor-icons/react";
import { formatDate, siteApi, type PeriodBonusKind } from "@/lib/siteApi";

type Reward =
  | { unit: "days"; amount: number }
  | { unit: "hours"; amount: number; periodKind: PeriodBonusKind };

type State =
  | { kind: "loading" }
  | { kind: "available"; reward: Reward }
  | { kind: "redeeming"; reward: Reward }
  | { kind: "done"; reward: Reward; endsAt?: string | null }
  | { kind: "already_redeemed" }
  | { kind: "not_eligible"; periodKind: PeriodBonusKind }
  | { kind: "invalid"; reason?: string };

function daysWord(n: number): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return "день";
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "дня";
  return "дней";
}

function periodBonusTitle(kind: PeriodBonusKind): string {
  return kind === "weekly" ? "Еженедельный бонус" : "Ежемесячный бонус";
}

export default function BonusModal({
  code,
  onRedeemed,
  onClose,
}: {
  code: string;
  onRedeemed: () => void | Promise<void>;
  onClose: () => void;
}) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    siteApi
      .bonusInfo(code)
      .then((b) => {
        if (!alive) return;
        if (b.status === "available" && b.hours && b.kind) {
          setState({
            kind: "available",
            reward: { unit: "hours", amount: b.hours, periodKind: b.kind },
          });
        } else if (b.status === "available" && b.days) {
          setState({ kind: "available", reward: { unit: "days", amount: b.days } });
        } else if (b.status === "not_eligible" && b.kind) {
          setState({ kind: "not_eligible", periodKind: b.kind });
        } else if (b.status === "redeemed" && b.hours && b.kind) {
          setState({ kind: "already_redeemed" });
        } else {
          setState({
            kind: "invalid",
            reason: b.status === "redeemed" ? "Этот бонус уже получен." : undefined,
          });
        }
      })
      .catch((e) => alive && setState({ kind: "invalid", reason: e instanceof Error ? e.message : undefined }));
    return () => {
      alive = false;
    };
  }, [code]);

  async function redeem() {
    if (state.kind !== "available") return;
    const reward = state.reward;
    setError(null);
    setState({ kind: "redeeming", reward });
    try {
      const [res] = await Promise.all([siteApi.bonusRedeem(code), new Promise((r) => setTimeout(r, 900))]);
      const amount = reward.unit === "hours" ? (res.hours ?? reward.amount) : (res.days ?? reward.amount);
      setState({
        kind: "done",
        reward: { ...reward, amount },
        endsAt: res.ends_at,
      });
      await onRedeemed();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Не удалось получить бонус.";
      if (msg.includes("недействителен")) setState({ kind: "invalid" });
      else {
        setError(msg);
        setState({ kind: "available", reward });
      }
    }
  }

  const busy = state.kind === "loading" || state.kind === "redeeming";

  return (
    <div className="bonus-overlay" role="dialog" aria-modal="true" aria-labelledby="bonus-title">
      <div className="bonus-modal">
        {!busy && (
          <button className="bonus-close" onClick={onClose} aria-label="Закрыть">
            <X size={20} />
          </button>
        )}
        {state.kind === "loading" && (
          <>
            <div className="bonus-spinner" aria-hidden />
            <p className="bonus-text">Проверяем бонус…</p>
          </>
        )}
        {state.kind === "available" && (
          <>
            <Gift size={56} weight="duotone" className="bonus-icon" aria-hidden />
            <h2 id="bonus-title">
              {state.reward.unit === "hours" ? periodBonusTitle(state.reward.periodKind) : "Вы получили бонус!"}
            </h2>
            {state.reward.unit === "hours" ? (
              <>
                <p className="bonus-text">Бонус за активность: +{state.reward.amount} ч. к подписке</p>
                <div className="bonus-days">+{state.reward.amount} ч.</div>
                <p className="bonus-text">Размер бонуса зависит от вашей активности в использовании VPN</p>
              </>
            ) : (
              <>
                <p className="bonus-text">Получено количество дней:</p>
                <div className="bonus-days">+{state.reward.amount} {daysWord(state.reward.amount)}</div>
              </>
            )}
            {error && <div className="site-alert" role="alert">{error}</div>}
            <button className="site-btn site-btn--orange bonus-btn" onClick={redeem}>Получить</button>
          </>
        )}
        {state.kind === "redeeming" && (
          <>
            <div className="bonus-spinner" aria-hidden />
            <p className="bonus-text">
              {state.reward.unit === "hours" ? "Начисляем часы к подписке…" : "Начисляем бонус…"}
            </p>
          </>
        )}
        {state.kind === "done" && (
          <>
            <CheckCircle size={56} weight="duotone" className="bonus-icon bonus-icon--ok" aria-hidden />
            <h2 id="bonus-title">
              {state.reward.unit === "hours" ? periodBonusTitle(state.reward.periodKind) : "Бонус получен!"}
            </h2>
            <div className="bonus-days">
              {state.reward.unit === "hours"
                ? `+${state.reward.amount} ч.`
                : `+${state.reward.amount} ${daysWord(state.reward.amount)}`}
            </div>
            <p className="bonus-text">
              {state.endsAt
                ? `Подписка продлена до ${formatDate(state.endsAt)}`
                : state.reward.unit === "hours"
                  ? "Часы добавлены к вашей подписке."
                  : "Дни добавлены к вашей подписке."}
            </p>
            <button className="site-btn site-btn--orange bonus-btn" onClick={onClose}>Отлично</button>
          </>
        )}
        {state.kind === "already_redeemed" && (
          <>
            <XCircle size={56} weight="duotone" className="bonus-icon bonus-icon--bad" aria-hidden />
            <h2 id="bonus-title">Бонус уже получен</h2>
            <button className="site-btn site-btn--outline bonus-btn" onClick={onClose}>В личный кабинет</button>
          </>
        )}
        {state.kind === "not_eligible" && (
          <>
            <XCircle size={56} weight="duotone" className="bonus-icon bonus-icon--bad" aria-hidden />
            <h2 id="bonus-title">{periodBonusTitle(state.periodKind)}</h2>
            <p className="bonus-text">
              Для получения еженедельных и ежемесячных бонусов нужен уровень VIP Бронза и хотя бы 1 ГБ использованного трафика за период.
            </p>
            <button className="site-btn site-btn--outline bonus-btn" onClick={onClose}>В личный кабинет</button>
          </>
        )}
        {state.kind === "invalid" && (
          <>
            <XCircle size={56} weight="duotone" className="bonus-icon bonus-icon--bad" aria-hidden />
            <h2 id="bonus-title">Бонус недействителен</h2>
            <p className="bonus-text">{state.reason ?? "Ссылка уже использована или не относится к этому аккаунту."}</p>
            <button className="site-btn site-btn--outline bonus-btn" onClick={onClose}>В личный кабинет</button>
          </>
        )}
      </div>
    </div>
  );
}
