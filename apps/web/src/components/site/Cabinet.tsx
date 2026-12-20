"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Copy, Check, DeviceMobile, SignOut, ArrowRight, Plus, Minus, Headset, Gift } from "@phosphor-icons/react";
import PriceCalculator from "@/components/site/PriceCalculator";
import BonusModal from "@/components/site/BonusModal";
import { devicesLabel, formatDate, formatGbBytes, formatRub, getToken, monthsLabel, setToken, siteApi, type DevicesQuote, type Me, type Order, type Pricing } from "@/lib/siteApi";

export default function Cabinet() {
  const router = useRouter();
  const params = useSearchParams();
  const pathname = usePathname();
  const bonusCode = pathname?.startsWith("/bonus/") ? decodeURIComponent(pathname.slice(7).split("/")[0]) : null;
  const loginHref = bonusCode ? `/login?next=${encodeURIComponent(`/bonus/${bonusCode}`)}` : "/login";
  const [me, setMe] = useState<Me | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showBuy, setShowBuy] = useState(params.get("buy") === "1");
  const [copied, setCopied] = useState(false);
  const [extra, setExtra] = useState(1);
  const [devQuote, setDevQuote] = useState<DevicesQuote | null>(null);
  const [devBusy, setDevBusy] = useState(false);
  const [kicking, setKicking] = useState<string | null>(null);
  const [pricing, setPricing] = useState<Pricing | null>(null);
  const [proxyMonths, setProxyMonths] = useState(1);
  const [proxyBusy, setProxyBusy] = useState(false);
  const [proxyCopied, setProxyCopied] = useState(false);
  const [showProxyBuy, setShowProxyBuy] = useState(params.get("proxy") === "1");

  const load = useCallback(async () => {
    try {
      const [m, o] = await Promise.all([siteApi.me(), siteApi.orders()]);
      setMe(m);
      setOrders(o);
      setError(null);
    } catch (e) {
      if (!getToken()) {
        router.replace(loginHref);
        return;
      }
      setError(e instanceof Error ? e.message : "Не удалось загрузить данные.");
    }
  }, [router, loginHref]);

  useEffect(() => {
    if (!getToken()) {
      router.replace(loginHref);
      return;
    }
    load();
    if (params.get("paid") === "1") setNotice("Оплата получена. Если подписка ещё не обновилась — подождите минуту, страница обновится сама.");
    if (params.get("welcome") === "1") setNotice("Почта подтверждена. Пробный период уже активен — добавьте подписку в Happ и проверьте подключение.");
  }, [load, params, router, loginHref]);

  useEffect(() => {
    if (params.get("paid") !== "1") return;
    const id = setInterval(load, 10000);
    return () => clearInterval(id);
  }, [params, load]);

  useEffect(() => {
    window.addEventListener("enigma-bonuses", load);
    return () => window.removeEventListener("enigma-bonuses", load);
  }, [load]);

  useEffect(() => {
    if (!me?.subscription || me.subscription.status !== "active") return;
    siteApi.devicesQuote(extra).then(setDevQuote).catch(() => setDevQuote(null));
  }, [extra, me]);

  useEffect(() => {
    if (me?.proxy_available) siteApi.pricing().then(setPricing).catch(() => undefined);
  }, [me]);

  const sub = me?.subscription ?? null;
  const isTrial = sub?.status === "trial";

  async function buy(months: number, extraDevices: number, promo?: string, useBalance?: boolean) {
    const order = await siteApi.createOrder(months, extraDevices, promo, useBalance);
    if (order.payment_url) window.location.href = order.payment_url;
    else if (order.status === "paid") {
      await load();
      setNotice("Заказ оплачен внутренним балансом — подписка уже активна.");
    } else router.push(`/pay/${order.id}`);
  }

  async function buyDevices() {
    setDevBusy(true);
    try {
      const order = await siteApi.createDevicesOrder(extra);
      if (order.payment_url) window.location.href = order.payment_url;
      else router.push(`/pay/${order.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось создать заказ.");
    } finally {
      setDevBusy(false);
    }
  }

  async function buyProxy() {
    setProxyBusy(true);
    try {
      const order = await siteApi.createProxyOrder(proxyMonths);
      if (order.payment_url) window.location.href = order.payment_url;
      else router.push(`/pay/${order.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось создать заказ.");
    } finally {
      setProxyBusy(false);
    }
  }

  function copyProxyLink() {
    const url = me?.proxy?.https_url || me?.proxy?.tg_url;
    if (!url) return;
    navigator.clipboard?.writeText(url).then(() => {
      setProxyCopied(true);
      setTimeout(() => setProxyCopied(false), 2000);
    });
  }

  async function kick(id: string) {
    setKicking(id);
    try {
      await siteApi.kickDevice(id);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось отключить устройство.");
    } finally {
      setKicking(null);
    }
  }

  function copyLink() {
    if (!sub?.sub_url) return;
    navigator.clipboard?.writeText(sub.sub_url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }

  function logout() {
    setToken(null);
    router.replace("/");
  }

  if (!me) {
    return <div className="loading-state" role="status">{error ?? "Загружаем кабинет…"}</div>;
  }

  const initialMonths = Number(params.get("months")) || 1;
  const initialDevices = Number(params.get("devices")) || undefined;
  const bonusesAvailable = me.bonuses_available ?? 0;

  return (
    <div className="site-container">
      <div className="page-heading dashboard-top">
        <div>
          <div className="site-eyebrow">ЛИЧНЫЙ КАБИНЕТ</div>
          <h1>Ваше подключение.</h1>
          <div className="account-email">{me.email}</div>
        </div>
        <div className="dashboard-actions">
          {me.is_admin && <Link href="/panel" className="site-btn site-btn--outline site-btn--small">Панель</Link>}
          <button onClick={logout} className="site-btn site-btn--outline site-btn--small">Выйти <SignOut size={16} aria-hidden /></button>
        </div>
      </div>
      <Link href="/bonuses" className="site-btn site-btn--outline bonus-entry">
        <Gift size={18} aria-hidden /> Бонусы
        {bonusesAvailable > 0 && <span className="count-badge" aria-label={`${bonusesAvailable} новых`}>{bonusesAvailable}</span>}
      </Link>
      {bonusCode && <BonusModal code={bonusCode} onRedeemed={load} onClose={() => router.replace("/cabinet")} />}
      {notice && <div className="site-alert site-alert--success" role="status">{notice}</div>}
      {error && <div className="site-alert" role="alert">{error}</div>}
      <div className="dashboard-grid">
        <div className="dashboard-stack">
          <section className="site-panel subscription-panel">
            {sub ? (
              <>
                <div className="subscription-heading">
                  <div>
                    <span className="site-badge">{isTrial ? "Пробный период" : "Подписка активна"}</span>
                    <h2>{isTrial ? "Обход белых списков" : sub.title || "Обход белых списков"}</h2>
                  </div>
                  <div className="subscription-expiry"><span>Действует до</span>{formatDate(sub.ends_at)}</div>
                </div>
                <dl className="subscription-stats">
                  <div><dt>Осталось</dt><dd>{sub.days_left ?? 0} дн.</dd></div>
                  <div><dt>Устройства</dt><dd>{sub.devices_used} / {sub.device_limit}</dd></div>
                  {sub.extra_devices ? (
                    <div><dt>Доп. слоты</dt><dd>+{sub.extra_devices} до {formatDate(sub.extra_devices_until)}</dd></div>
                  ) : null}
                  <div><dt>Трафик</dt><dd>{sub.traffic_limit_gb == null ? "∞" : `${sub.traffic_limit_gb} ГБ`}</dd></div>
                </dl>
                <div className="connect-area">
                  <h3>Добавьте подписку в Happ</h3>
                  <p>Установите приложение и нажмите кнопку. Подписка появится автоматически.</p>
                  <div className="button-row">
                    {(sub.happ_open_url || sub.happ_deep_link) && (
                      <a href={sub.happ_open_url || sub.happ_deep_link || "#"} className="site-btn site-btn--dark">Добавить в Happ <ArrowUpRight size={18} aria-hidden /></a>
                    )}
                    <button type="button" onClick={copyLink} className="site-btn site-btn--outline" aria-live="polite">{copied ? <Check size={17} aria-hidden /> : <Copy size={17} aria-hidden />}{copied ? "Скопировано" : "Скопировать ссылку"}</button>
                  </div>
                </div>
                <div className="panel-bottom">
                  <button type="button" onClick={() => setShowBuy((v) => !v)} className={`site-btn ${isTrial ? "site-btn--orange" : "site-btn--outline"} site-btn--small`} aria-expanded={showBuy}>
                    {isTrial ? "Оформить подписку" : showBuy ? "Скрыть продление" : "Продлить подписку"}
                  </button>
                  <Link href="/setup" className="site-link">Инструкция по подключению</Link>
                </div>
              </>
            ) : (
              <>
                <h2>Подписки пока нет</h2>
                <p className="site-panel-description">Выберите срок и количество устройств — доступ появится сразу после оплаты.</p>
              </>
            )}
          </section>
          {(showBuy || !sub) && (
            <section id="buy">
              <PriceCalculator mode="cabinet" initialMonths={initialMonths} initialDevices={initialDevices} onSubmit={buy} submitLabel={sub && !isTrial ? "Продлить и оплатить" : "Перейти к оплате"} userBalance={Number(me?.balance ?? 0)} refDiscount={!!me?.ref_discount} />
              {sub && !isTrial && <p className="calculator-help">Новый срок прибавится к текущему — вы ничего не потеряете.</p>}
            </section>
          )}
          {sub && sub.status === "active" && (
            <section className="site-panel">
              <h2>Ещё устройства?</h2>
              <p className="site-panel-description">20 ₽ за устройство — слот действует 30 дней, потом отключается сам.</p>
              <div className="devices-buy">
                <div className="device-selector">
                  <button type="button" className="site-stepper" aria-label="Меньше дополнительных устройств" disabled={extra <= 1} onClick={() => setExtra((v) => Math.max(1, v - 1))}><Minus size={17} aria-hidden /></button>
                  <div className="device-value">+{devicesLabel(extra)}</div>
                  <button type="button" className="site-stepper" aria-label="Больше дополнительных устройств" onClick={() => setExtra((v) => v + 1)}><Plus size={17} aria-hidden /></button>
                </div>
                <div>
                  <div className="devices-price">{devQuote ? formatRub(devQuote.total) : "—"}</div>
                  <div className="calculator-help">{devQuote ? `действуют ${devQuote.days ?? 30} дней` : ""}</div>
                </div>
              </div>
              <button type="button" onClick={buyDevices} disabled={devBusy || !devQuote} className="site-btn site-btn--outline site-btn--full form-submit">{devBusy ? "Секунду…" : "Доплатить и добавить"}<ArrowRight size={17} aria-hidden /></button>
            </section>
          )}
        </div>
        <div className="dashboard-stack">
          <section className="site-panel">
            <h2>Ваши устройства</h2>
            {sub?.devices && sub.devices.length > 0 ? (
              <ul className="device-list">
                {sub.devices.map((d) => (
                  <li key={d.id}>
                    <div className="device-info">
                      <span className="device-icon"><DeviceMobile size={19} aria-hidden /></span>
                      <div><strong>{d.label || d.device_model || "Устройство"}</strong><small>{[d.device_os, d.last_seen_at ? `был в сети ${formatDate(d.last_seen_at)}` : null].filter(Boolean).join(" · ")}</small></div>
                    </div>
                    <button type="button" onClick={() => kick(d.id)} disabled={kicking === d.id} className="site-btn site-btn--outline site-btn--small">{kicking === d.id ? "…" : "Отключить"}</button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="site-panel-description">Пока ни одно устройство не подключалось. Добавьте подписку в Happ — оно появится здесь.</p>
            )}
          </section>
          {me.proxy_available && (
            <section className="site-panel">
              <div className="subscription-heading">
                <div>
                  {me.proxy?.active && <span className="site-badge">Прокси активен</span>}
                  <h2>Прокси для Telegram</h2>
                </div>
                {me.proxy?.active && me.proxy.ends_at && (
                  <div className="subscription-expiry"><span>Действует до</span>{formatDate(me.proxy.ends_at)}</div>
                )}
              </div>
              {me.proxy?.active ? (
                <>
                  <p className="site-panel-description">Включите прокси в настройках Telegram — без отдельных приложений.</p>
                  <div className="button-row">
                    {me.proxy.https_url && (
                      <a href={me.proxy.https_url} target="_blank" rel="noreferrer" className="site-btn site-btn--dark">Добавить в Telegram <ArrowUpRight size={18} aria-hidden /></a>
                    )}
                    <button type="button" onClick={copyProxyLink} className="site-btn site-btn--outline" aria-live="polite">{proxyCopied ? <Check size={17} aria-hidden /> : <Copy size={17} aria-hidden />}{proxyCopied ? "Скопировано" : "Скопировать ссылку"}</button>
                  </div>
                  {me.proxy.host && (
                    <p className="calculator-help">Сервер: {me.proxy.host}{me.proxy.port && me.proxy.port !== "443" ? `:${me.proxy.port}` : ""}</p>
                  )}
                  {me.proxy.stats && !me.proxy.stats.error && (
                    <p className="calculator-help">
                      Онлайн устройств: {me.proxy.stats.unique_ips} · соединений: {me.proxy.stats.connections} · трафик: {formatGbBytes(me.proxy.stats.traffic_bytes)}
                    </p>
                  )}
                  <div className="panel-bottom">
                    <button type="button" onClick={() => setShowProxyBuy((v) => !v)} className="site-btn site-btn--outline site-btn--small" aria-expanded={showProxyBuy}>
                      {showProxyBuy ? "Скрыть продление" : "Продлить прокси"}
                    </button>
                  </div>
                </>
              ) : (
                <p className="site-panel-description">
                  Прокси прямо в Telegram — включается в настройках приложения, без VPN-клиента. {me.proxy ? "Срок доступа истёк." : ""}
                </p>
              )}
              {(showProxyBuy || !me.proxy?.active) && (
                <div className="proxy-buy">
                  <div className="period-selector period-selector--compact" role="group" aria-label="Срок прокси">
                    {(pricing?.proxy?.periods ?? [
                      { months: 1, price: 70 },
                      { months: 3, price: 200 },
                      { months: 6, price: 380 },
                      { months: 12, price: 700 },
                    ]).map((p) => (
                      <button key={p.months} type="button" onClick={() => setProxyMonths(p.months)} className="period-option" aria-pressed={p.months === proxyMonths}>
                        <strong>{monthsLabel(p.months)}</strong>
                        <span>{formatRub(p.price)}</span>
                      </button>
                    ))}
                  </div>
                  <button type="button" onClick={buyProxy} disabled={proxyBusy} className="site-btn site-btn--orange site-btn--full form-submit">
                    {proxyBusy ? "Секунду…" : me.proxy?.active ? `Продлить на ${monthsLabel(proxyMonths)}` : "Купить прокси"}
                    <ArrowRight size={17} aria-hidden />
                  </button>
                </div>
              )}
            </section>
          )}
          <section className="site-panel">
            <h2>История платежей</h2>
            {orders.length === 0 ? (
              <p className="site-panel-description">Здесь появятся ваши оплаты и продления. Платежей пока не было.</p>
            ) : (
              <ul className="order-list">
                {orders.map((o) => (
                  <li key={o.id}>
                    <div className="order-info"><strong>{o.title || "Подписка"}</strong><small>{formatDate(o.created_at)}</small></div>
                    <div className="order-amount">
                      <div>{formatRub(o.amount)}</div>
                      {o.status === "paid" ? (
                        <span className="order-paid">Оплачен</span>
                      ) : o.status === "pending" ? (
                        <Link href={`/pay/${o.id}`} className="site-link calculator-help">Оплатить</Link>
                      ) : (
                        <small>Отменён</small>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="site-panel support-panel">
            <Headset size={28} aria-hidden />
            <h2 className="form-submit">Поможем подключиться.</h2>
            <p className="site-panel-description">Если что-то не получается — начните с инструкции или напишите нам.</p>
            <div className="button-row">
              <Link href="/setup" className="site-btn site-btn--small form-submit">Открыть инструкцию <ArrowUpRight size={16} aria-hidden /></Link>
              <button type="button" className="site-btn site-btn--outline site-btn--small" onClick={() => window.dispatchEvent(new Event("enigma-open-chat"))}>Написать нам</button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
