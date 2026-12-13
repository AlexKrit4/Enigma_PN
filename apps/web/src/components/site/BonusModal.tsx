"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Gift, X, XCircle } from "@phosphor-icons/react";
import { formatDate, siteApi } from "@/lib/siteApi";

type State =
  | { kind: "loading" }
  | { kind: "available"; days: number }
  | { kind: "redeeming"; days: number }
  | { kind: "done"; days: number; endsAt?: string | null }
  | { kind: "invalid"; reason?: string };

function daysWord(n: number): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return "день";
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "дня";
  return "дней";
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
        if (b.status === "available" && b.days) setState({ kind: "available", days: b.days });
        else setState({ kind: "invalid", reason: b.status === "redeemed" ? "Этот бонус уже получен." : undefined });
      })
      .catch((e) => alive && setState({ kind: "invalid", reason: e instanceof Error ? e.message : undefined }));
    return () => {
      alive = false;
    };
  }, [code]);

  async function redeem() {
    if (state.kind !== "available") return;
    const days = state.days;
    setError(null);
    setState({ kind: "redeeming", days });
    try {
      const [res] = await Promise.all([siteApi.bonusRedeem(code), new Promise((r) => setTimeout(r, 900))]);
      setState({ kind: "done", days: res.days ?? days, endsAt: res.ends_at });
      await onRedeemed();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Не удалось получить бонус.";
      if (msg.includes("недействителен")) setState({ kind: "invalid" });
      else {
        setError(msg);
        setState({ kind: "available", days });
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
            <h2 id="bonus-title">Вы получили бонус!</h2>
            <p className="bonus-text">Получено количество дней:</p>
            <div className="bonus-days">+{state.days} {daysWord(state.days)}</div>
            {error && <div className="site-alert" role="alert">{error}</div>}
            <button className="site-btn site-btn--orange bonus-btn" onClick={redeem}>Получить</button>
          </>
        )}
        {state.kind === "redeeming" && (
          <>
            <div className="bonus-spinner" aria-hidden />
            <p className="bonus-text">Начисляем бонус…</p>
          </>
        )}
        {state.kind === "done" && (
          <>
            <CheckCircle size={56} weight="duotone" className="bonus-icon bonus-icon--ok" aria-hidden />
            <h2 id="bonus-title">Бонус получен!</h2>
            <div className="bonus-days">+{state.days} {daysWord(state.days)}</div>
            <p className="bonus-text">
              {state.endsAt ? `Подписка продлена до ${formatDate(state.endsAt)}` : "Дни добавлены к вашей подписке."}
            </p>
            <button className="site-btn site-btn--orange bonus-btn" onClick={onClose}>Отлично</button>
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
