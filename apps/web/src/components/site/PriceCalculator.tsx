"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import NumberFlow from "@number-flow/react";
import { ArrowRight, Minus, Plus, GlobeHemisphereWest } from "@phosphor-icons/react";
import { devicesLabel, formatRub, getToken, monthsLabel, pluralRu, siteApi, type Pricing, type PromoInfo } from "@/lib/siteApi";

const FALLBACK: Pricing = {
  plan_name: "Обход белых списков",
  base_devices: 5,
  max_devices: 50,
  extra_device_price_per_month: 20,
  trial_days: 3,
  periods: [
    { months: 1, price: 250, per_month: 250 },
    { months: 3, price: 690, per_month: 230 },
    { months: 6, price: 1300, per_month: 217 },
    { months: 12, price: 2500, per_month: 208 },
  ],
};

type Props = {
  mode?: "landing" | "cabinet";
  initialMonths?: number;
  initialDevices?: number;
  onSubmit?: (months: number, extraDevices: number, promo?: string, useBalance?: boolean) => Promise<void> | void;
  submitLabel?: string;
  userBalance?: number;
  refDiscount?: boolean;
};

export default function PriceCalculator({ mode = "landing", initialMonths = 1, initialDevices, onSubmit, submitLabel, userBalance = 0, refDiscount = false }: Props) {
  const router = useRouter();
  const [pricing, setPricing] = useState<Pricing>(FALLBACK);
  const [months, setMonths] = useState(initialMonths);
  const [devices, setDevices] = useState(initialDevices ?? FALLBACK.base_devices);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [promoInput, setPromoInput] = useState("");
  const [promo, setPromo] = useState<PromoInfo | null>(null);
  const [promoMsg, setPromoMsg] = useState<string | null>(null);
  const [promoBusy, setPromoBusy] = useState(false);
  const [useBalance, setUseBalance] = useState(false);

  useEffect(() => {
    siteApi.pricing().then(setPricing).catch(() => undefined);
  }, []);

  const period = pricing.periods.find((p) => p.months === months) ?? pricing.periods[0];
  const extra = Math.max(0, devices - pricing.base_devices);
  const extraPrice = extra * months * pricing.extra_device_price_per_month;
  const baseTotal = period.price + extraPrice;
  const promoMismatch = promo?.only_months != null && promo.only_months !== months;
  const effectivePromo = promoMismatch ? null : promo;
  const promoDiscount =
    effectivePromo?.kind === "percent"
      ? baseTotal - Math.max(1, Math.round((baseTotal * (100 - effectivePromo.value)) / 100))
      : 0;
  // Automatic referral -25% shows only when no promo code is applied.
  const refDiscountRub = !promo && refDiscount
    ? baseTotal - Math.max(1, Math.round((baseTotal * 75) / 100))
    : 0;
  const afterDiscount = baseTotal - promoDiscount - refDiscountRub;
  const balanceApplied = useBalance ? Math.min(userBalance, afterDiscount) : 0;
  const total = Math.max(0, afterDiscount - balanceApplied);
  const perMonth = Math.round(total / months);
  const discount = useMemo(() => {
    const full = pricing.periods[0].price * months;
    return full > period.price ? Math.round((1 - period.price / full) * 100) : 0;
  }, [pricing, months, period]);

  async function applyPromo() {
    const code = promoInput.trim();
    if (!code) return;
    setPromoBusy(true);
    setPromoMsg(null);
    try {
      const info = await siteApi.promoCheck(code, months);
      setPromo(info);
      setPromoMsg(info.label);
      setUseBalance(false);
    } catch (e) {
      setPromo(null);
      setPromoMsg(e instanceof Error ? e.message : "Промокод не сработал.");
    } finally {
      setPromoBusy(false);
    }
  }

  function clearPromo() {
    setPromo(null);
    setPromoMsg(null);
    setPromoInput("");
  }

  async function submit() {
    setError(null);
    if (onSubmit) {
      setBusy(true);
      try {
        await onSubmit(months, extra, promo?.code, useBalance);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Что-то пошло не так. Попробуйте ещё раз.");
      } finally {
        setBusy(false);
      }
      return;
    }
    const q = `?months=${months}&devices=${devices}`;
    router.push(getToken() ? `/cabinet${q}&buy=1` : `/register${q}`);
  }

  return (
    <div className="price-calculator">
      <div className="calculator-heading">
        <div>
          <div className="site-eyebrow">ВАША ПОДПИСКА</div>
          <h3>{pricing.plan_name}</h3>
        </div>
        <GlobeHemisphereWest aria-hidden />
      </div>
      <div className="calculator-field">
        <div className="field-heading">
          <span id="period-label">01 / Срок подписки</span>
          {discount > 0 && <span className="discount-badge">выгода {discount}%</span>}
        </div>
        <div className="period-selector" role="group" aria-labelledby="period-label">
          {pricing.periods.map((p) => (
            <button key={p.months} type="button" onClick={() => setMonths(p.months)} className="period-option" aria-pressed={p.months === months}>
              <strong>{monthsLabel(p.months)}</strong>
              <span>{formatRub(p.price)}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="calculator-field">
        <div className="field-heading">
          <span id="devices-label">02 / Количество устройств</span>
          <span className="site-muted">до {pricing.max_devices}</span>
        </div>
        <div className="device-selector" role="group" aria-labelledby="devices-label">
          <button type="button" className="site-stepper" aria-label="Меньше устройств" disabled={devices <= pricing.base_devices} onClick={() => setDevices((d) => Math.max(pricing.base_devices, d - 1))}><Minus size={18} aria-hidden /></button>
          <div className="device-value" aria-live="polite">
            {devicesLabel(devices)}
            <small>{extra > 0 ? `+${extra} сверх тарифа` : "включены в подписку"}</small>
          </div>
          <button type="button" className="site-stepper" aria-label="Больше устройств" disabled={devices >= pricing.max_devices} onClick={() => setDevices((d) => Math.min(pricing.max_devices, d + 1))}><Plus size={18} aria-hidden /></button>
        </div>
        <p className="calculator-help">{pricing.base_devices} включено. Каждое дополнительное — {formatRub(pricing.extra_device_price_per_month)} / месяц.</p>
      </div>
      <div className="price-breakdown">
        <div><span>Тариф на {monthsLabel(months)}</span><span>{formatRub(period.price)}</span></div>
        {extra > 0 && <div><span>+{devicesLabel(extra)} × {months} мес.</span><span>{formatRub(extraPrice)}</span></div>}
        {promoDiscount > 0 && promo && (
          <div><span>Промокод {promo.code}</span><span>−{formatRub(promoDiscount)}</span></div>
        )}
        {effectivePromo?.kind === "days" && (
          <div><span>Бонус промокода</span><span>+{effectivePromo.value} дн. к подписке</span></div>
        )}
        {refDiscountRub > 0 && (
          <div><span>Реферальная скидка −25%</span><span>−{formatRub(refDiscountRub)}</span></div>
        )}
        {balanceApplied > 0 && (
          <div><span>Внутренний баланс</span><span>−{formatRub(balanceApplied)}</span></div>
        )}
      </div>
      {mode === "cabinet" && userBalance > 0 && !promo && !refDiscount && (
        <label className="balance-toggle">
          <input
            type="checkbox"
            checked={useBalance}
            onChange={(e) => setUseBalance(e.target.checked)}
          />
          <span>Списать внутренний баланс — доступно {formatRub(userBalance)}</span>
        </label>
      )}
      {mode === "cabinet" && !useBalance && (
        <div className="promo-row">
          <input
            className="promo-input"
            placeholder="Промокод"
            value={promoInput}
            onChange={(e) => setPromoInput(e.target.value.toUpperCase().slice(0, 32))}
            aria-label="Промокод"
          />
          {promo ? (
            <button type="button" className="admin-chip" onClick={clearPromo}>Убрать</button>
          ) : (
            <button
              type="button"
              className="admin-chip"
              disabled={promoBusy || !promoInput.trim()}
              onClick={applyPromo}
            >
              {promoBusy ? "…" : "Применить"}
            </button>
          )}
        </div>
      )}
      {mode === "cabinet" && (promoMismatch || promoMsg) && !useBalance && (
        <p className={`promo-note${promo && !promoMismatch ? " is-ok" : ""}`} role="status">
          {promoMismatch
            ? `Промокод действует только при покупке на ${monthsLabel(promo.only_months!)}`
            : promoMsg}
        </p>
      )}
      {mode === "cabinet" && useBalance && (
        <p className="promo-note is-ok" role="status">
          {total <= 0 ? "Заказ полностью покрывается балансом — оплата не потребуется." : "Остаток суммы оплатите через ЮMoney. Промокод с балансом не совмещается."}
        </p>
      )}
      <div className="price-total" aria-live="polite" aria-atomic="true">
        <span>Итого за {monthsLabel(months)}</span>
        <div><strong><NumberFlow value={total} locales="ru-RU" format={{ useGrouping: true }} suffix=" ₽" /></strong><small>{formatRub(perMonth)} / месяц</small></div>
      </div>
      {error && <p className="site-alert" role="alert">{error}</p>}
      <button type="button" onClick={submit} disabled={busy || promoMismatch} className="site-btn site-btn--orange site-btn--full">
        {busy ? "Секунду…" : submitLabel ?? (mode === "landing" ? "Оформить подписку" : "Перейти к оплате")}
        <ArrowRight size={18} aria-hidden />
      </button>
      {mode === "landing" && (
        <p className="calculator-note">
          {`Сначала ${pricing.trial_days} ${pluralRu(pricing.trial_days, "день", "дня", "дней")} бесплатно. Оплата подписки через ЮMoney.`}
        </p>
      )}
    </div>
  );
}
