"use client";

import Link from "next/link";
import type { AdminBonus } from "@/lib/siteApi";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  Copy,
  MagnifyingGlass,
  PaperPlaneRight,
  TelegramLogo,
  X,
} from "@phosphor-icons/react";
import {
  formatDate,
  formatGbBytes,
  formatRub,
  getToken,
  siteApi,
  type AdminOverview,
  type AdminPayment,
  type AdminPeriodBonus,
  type AdminPeriodBonusDetail,
  type AdminPromo,
  type AdminThread,
  type AdminThreadView,
  type AdminUser,
  type AdminUserDetail,
  type PeriodBonusKind,
} from "@/lib/siteApi";

type UserFilter = "all" | "active" | "expiring" | "none";

function subStatusLabel(status: string): string {
  if (status === "trial") return "триал";
  if (status === "active") return "активна";
  if (status === "disabled") return "отключена";
  if (status === "expired") return "истекла";
  return status;
}

function userLabel(u: { email?: string | null; username?: string | null; telegram_id?: number | null }): string {
  if (u.email) return u.email;
  if (u.username) return `@${u.username}`;
  if (u.telegram_id) return `tg:${u.telegram_id}`;
  return "без имени";
}

function fmtGb(v: string | number | null | undefined): string {
  const n = Number(v ?? 0);
  return `${Number.isInteger(n) ? n : n.toFixed(1)} ГБ`;
}

function fmtTime(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date();
  return d.toDateString() === today.toDateString()
    ? d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("ru-RU", { day: "numeric", month: "short" }) +
        " " +
        d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}

export default function AdminPanel() {
  const [whitelist, setWhitelist] = useState<{ id: string; email: string; note: string | null }[]>([]);
  const [whitelistEmail, setWhitelistEmail] = useState("");

  useEffect(() => {
    const t = getToken();
    if (!t) return;
    siteApi.adminWhitelist().then((r) => setWhitelist(r.items || [])).catch(() => {});
  }, []);

  const router = useRouter();
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [payments, setPayments] = useState<AdminPayment[]>([]);
  const [pending, setPending] = useState<AdminPayment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [denied, setDenied] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<UserFilter>("all");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [details, setDetails] = useState<Record<string, AdminUserDetail>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [showPromos, setShowPromos] = useState(false);
  const [promos, setPromos] = useState<AdminPromo[] | null>(null);
  const [promoBusy, setPromoBusy] = useState(false);
  const [showBonuses, setShowBonuses] = useState(false);
  const [bonuses, setBonuses] = useState<AdminBonus[] | null>(null);
  const [bonusForm, setBonusForm] = useState({ email: "", days: "7" });
  const [bonusBusy, setBonusBusy] = useState(false);
  const [bonusCreated, setBonusCreated] = useState<string | null>(null);
  const [bonusMail, setBonusMail] = useState<string | null>(null);
  const [bonusCopied, setBonusCopied] = useState<string | null>(null);
  const [periodBonuses, setPeriodBonuses] = useState<AdminPeriodBonus[] | null>(null);
  const [periodBonusDetails, setPeriodBonusDetails] = useState<Record<string, AdminPeriodBonusDetail>>({});
  const [periodBonusExpanded, setPeriodBonusExpanded] = useState<string | null>(null);
  const [periodBonusCreating, setPeriodBonusCreating] = useState<PeriodBonusKind | null>(null);
  const [periodBonusLoading, setPeriodBonusLoading] = useState<string | null>(null);
  const [periodBonusDeleting, setPeriodBonusDeleting] = useState<string | null>(null);

  const bonusUrl = (code: string) =>
    `${typeof window !== "undefined" ? window.location.origin : "https://bigwinzone.ru"}/bonus/${code}`;

  const loadBonuses = useCallback(async () => {
    try {
      setBonuses(await siteApi.adminBonuses());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить бонусы.");
    }
  }, []);

  const loadPeriodBonuses = useCallback(async () => {
    try {
      setPeriodBonuses(await siteApi.adminPeriodBonuses());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить бонусы за активность.");
    }
  }, []);

  const toggleBonuses = useCallback(async () => {
    const next = !showBonuses;
    setShowBonuses(next);
    if (next) {
      await Promise.all([
        bonuses === null ? loadBonuses() : Promise.resolve(),
        periodBonuses === null ? loadPeriodBonuses() : Promise.resolve(),
      ]);
    }
  }, [showBonuses, bonuses, loadBonuses, periodBonuses, loadPeriodBonuses]);

  const createBonus = useCallback(async () => {
    setBonusBusy(true);
    setNotice(null);
    setError(null);
    try {
      const b = await siteApi.adminBonusCreate({ email: bonusForm.email.trim(), days: Number(bonusForm.days) });
      setBonusCreated(bonusUrl(b.code));
      setBonusMail(
        b.email_sent
          ? `Письмо с подарком отправлено на ${b.email}`
          : "Письмо не отправилось — скопируйте ссылку и отправьте вручную"
      );
      setBonusForm((f) => ({ ...f, email: "" }));
      await loadBonuses();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось создать бонус.");
    } finally {
      setBonusBusy(false);
    }
  }, [bonusForm, loadBonuses]);

  const removeBonus = useCallback(async (id: string) => {
    setBonusBusy(true);
    try {
      await siteApi.adminBonusDelete(id);
      await loadBonuses();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось удалить бонус.");
    } finally {
      setBonusBusy(false);
    }
  }, [loadBonuses]);

  const copyBonus = useCallback((url: string) => {
    navigator.clipboard?.writeText(url).then(() => {
      setBonusCopied(url);
      setTimeout(() => setBonusCopied(null), 2000);
    });
  }, []);

  const createPeriodBonus = useCallback(async (kind: PeriodBonusKind) => {
    const label = kind === "weekly" ? "еженедельную" : "ежемесячную";
    if (!window.confirm(`Создать ${label} ссылку? Получатели и часы бонуса будут зафиксированы сейчас.`)) return;
    setPeriodBonusCreating(kind);
    setNotice(null);
    setError(null);
    try {
      await siteApi.adminPeriodBonusCreate(kind);
      setNotice(`Создана ${label} ссылка на бонус за активность.`);
      await loadPeriodBonuses();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось создать бонус за активность.");
    } finally {
      setPeriodBonusCreating(null);
    }
  }, [loadPeriodBonuses]);

  const togglePeriodBonus = useCallback(async (id: string) => {
    if (periodBonusExpanded === id) {
      setPeriodBonusExpanded(null);
      return;
    }
    setPeriodBonusExpanded(id);
    if (periodBonusDetails[id]) return;
    setPeriodBonusLoading(id);
    try {
      const detail = await siteApi.adminPeriodBonus(id);
      setPeriodBonusDetails((prev) => ({ ...prev, [id]: detail }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить получателей.");
    } finally {
      setPeriodBonusLoading(null);
    }
  }, [periodBonusExpanded, periodBonusDetails]);

  const removePeriodBonus = useCallback(async (bonus: AdminPeriodBonus) => {
    if (!window.confirm("Удалить ссылку и сохранённый список получателей?")) return;
    setPeriodBonusDeleting(bonus.id);
    setError(null);
    try {
      await siteApi.adminPeriodBonusDelete(bonus.id);
      setPeriodBonuses((prev) => prev?.filter((item) => item.id !== bonus.id) ?? null);
      setPeriodBonusDetails((prev) => {
        const next = { ...prev };
        delete next[bonus.id];
        return next;
      });
      setPeriodBonusExpanded((prev) => (prev === bonus.id ? null : prev));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось удалить бонус.");
    } finally {
      setPeriodBonusDeleting(null);
    }
  }, []);
  const [promoForm, setPromoForm] = useState({ code: "", kind: "percent", value: "10", max_uses: "", valid_days: "", only_months: "" });
  const [threads, setThreads] = useState<AdminThread[]>([]);
  const [threadView, setThreadView] = useState<AdminThreadView | null>(null);
  const [reply, setReply] = useState("");
  const [replyBusy, setReplyBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  const refreshPayments = useCallback(async () => {
    const [p, pend] = await Promise.all([
      siteApi.adminPayments("paid"),
      siteApi.adminPayments("pending"),
    ]);
    setPayments(p);
    setPending(pend);
  }, []);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    (async () => {
      try {
        const [o, u, p, pend, t] = await Promise.all([
          siteApi.adminOverview(),
          siteApi.adminUsers(),
          siteApi.adminPayments("paid"),
          siteApi.adminPayments("pending"),
          siteApi.adminThreads(),
        ]);
        setOverview(o);
        setUsers(u);
        setPayments(p);
        setPending(pend);
        setThreads(t);
      } catch (e) {
        const status = e instanceof Error && "status" in e ? (e as { status: number }).status : 0;
        if (status === 401) {
          router.replace("/login");
          return;
        }
        if (status === 403) {
          setDenied(true);
          return;
        }
        setError(e instanceof Error ? e.message : "Не удалось загрузить данные.");
      }
    })();
  }, [router]);

  const refreshThreads = useCallback(async () => {
    try {
      setThreads(await siteApi.adminThreads());
    } catch {
      /* тихо */
    }
  }, []);

  useEffect(() => {
    const id = setInterval(refreshThreads, 15000);
    return () => clearInterval(id);
  }, [refreshThreads]);

  const openThread = useCallback(async (id: string) => {
    try {
      const view = await siteApi.adminThread(id);
      setThreadView((prev) => {
        if (prev?.thread_id !== view.thread_id) setReply("");
        return view;
      });
      setThreads((ts) => ts.map((t) => (t.id === id ? { ...t, unread: 0 } : t)));
      requestAnimationFrame(() => {
        listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
      });
    } catch {
      /* тихо */
    }
  }, []);

  async function sendReply() {
    const value = reply.trim();
    if (!value || replyBusy || !threadView) return;
    setReplyBusy(true);
    try {
      const r = await siteApi.adminReply(threadView.thread_id, value);
      setThreadView((tv) => (tv ? { ...tv, messages: [...tv.messages, r.message] } : tv));
      setReply("");
      requestAnimationFrame(() => {
        listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось отправить ответ.");
    } finally {
      setReplyBusy(false);
    }
  }

  const chart = useMemo(() => {
    if (!overview) return [];
    const byDay = new Map(overview.revenue_daily.map((d) => [d.day, Number(d.amount)]));
    const days: { day: string; amount: number }[] = [];
    const today = new Date();
    for (let i = 29; i >= 0; i--) {
      const d = new Date(today.getTime() - i * 86400000);
      const key = d.toISOString().slice(0, 10);
      days.push({ day: key, amount: byDay.get(key) ?? 0 });
    }
    const max = Math.max(...days.map((d) => d.amount), 1);
    return days.map((d) => ({ ...d, pct: Math.max(2, Math.round((d.amount / max) * 100)) }));
  }, [overview]);

  const filteredUsers = useMemo(() => {
    const q = query.trim().toLowerCase();
    return users.filter((u) => {
      if (filter === "active" && !u.subscription) return false;
      if (filter === "expiring" && (!u.subscription || u.subscription.days_left > 3)) return false;
      if (filter === "none" && u.subscription) return false;
      if (!q) return true;
      return [u.email, u.username, u.telegram_id ? String(u.telegram_id) : null]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q));
    });
  }, [users, query, filter]);

  /** Re-sync a row in the users list from a fresh detail payload. */
  const applyDetail = useCallback((d: AdminUserDetail) => {
    setDetails((prev) => ({ ...prev, [d.user.id]: d }));
    setUsers((prev) =>
      prev.map((u) => {
        if (u.id !== d.user.id) return u;
        const s = d.subscription;
        const activeNow =
          s && ["trial", "active"].includes(s.status) && (s.days_left ?? 0) > 0
            ? s
            : null;
        return {
          ...u,
          email_verified: d.user.email_verified,
          is_admin: d.user.is_admin,
          telegram_id: d.user.telegram_id,
          username: d.user.username,
          telegram_linked: !!d.user.telegram_id,
          last_sub_ends_at: s?.ends_at ?? u.last_sub_ends_at,
          subscription: activeNow
            ? {
                status: activeNow.status,
                ends_at: activeNow.ends_at,
                days_left: activeNow.days_left ?? 0,
                device_limit: activeNow.device_limit,
                devices_connected: activeNow.devices_used ?? activeNow.devices?.length ?? 0,
                traffic_used_gb: activeNow.traffic_used_gb,
              }
            : null,
        };
      })
    );
  }, []);

  const runUserAction = useCallback(
    async (userId: string, action: string, fn: () => Promise<AdminUserDetail>, okMsg: string) => {
      const key = `${userId}:${action}`;
      setBusy(key);
      setNotice(null);
      try {
        applyDetail(await fn());
        setNotice(okMsg);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Действие не удалось.");
      } finally {
        setBusy(null);
      }
    },
    [applyDetail]
  );

  const loadPromos = useCallback(async () => {
    try {
      setPromos(await siteApi.adminPromos());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить промокоды.");
    }
  }, []);

  const togglePromos = useCallback(async () => {
    const next = !showPromos;
    setShowPromos(next);
    if (next && promos === null) await loadPromos();
  }, [showPromos, promos, loadPromos]);

  const createPromo = useCallback(async () => {
    setPromoBusy(true);
    setNotice(null);
    try {
      const created = await siteApi.adminPromoCreate({
        code: promoForm.code.trim() || undefined,
        kind: promoForm.kind as "percent" | "days",
        value: Number(promoForm.value),
        max_uses: promoForm.max_uses ? Number(promoForm.max_uses) : undefined,
        valid_days: promoForm.valid_days ? Number(promoForm.valid_days) : undefined,
        only_months: promoForm.only_months ? Number(promoForm.only_months) : null,
      });
      setPromos((prev) => [created, ...(prev ?? [])]);
      setPromoForm({ code: "", kind: promoForm.kind, value: "10", max_uses: "", valid_days: "", only_months: "" });
      setNotice(`Промокод ${created.code} создан — ${created.label}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось создать промокод.");
    } finally {
      setPromoBusy(false);
    }
  }, [promoForm]);

  const togglePromo = useCallback(async (id: string) => {
    const updated = await siteApi.adminPromoToggle(id).catch(() => null);
    if (updated) setPromos((prev) => prev?.map((p) => (p.id === id ? updated : p)) ?? prev);
  }, []);

  const removePromo = useCallback(async (id: string) => {
    setPromoBusy(true);
    try {
      await siteApi.adminPromoDelete(id);
      setPromos((prev) => prev?.filter((p) => p.id !== id) ?? prev);
      setNotice("Промокод удалён.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось удалить промокод.");
    } finally {
      setPromoBusy(false);
    }
  }, []);

  const deleteUser = useCallback(async (userId: string) => {
    setBusy(`${userId}:delete`);
    setNotice(null);
    try {
      await siteApi.adminDeleteUser(userId);
      setUsers((prev) => prev.filter((x) => x.id !== userId));
      setDetails((prev) => {
        const next = { ...prev };
        delete next[userId];
        return next;
      });
      setExpanded((prev) => (prev === userId ? null : prev));
      setNotice("Пользователь удалён вместе с доступами.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось удалить пользователя.");
    } finally {
      setBusy(null);
    }
  }, []);

  const toggleExpand = useCallback(
    async (u: AdminUser) => {
      const next = expanded === u.id ? null : u.id;
      setExpanded(next);
      if (next && !details[u.id]) {
        setBusy(`${u.id}:load`);
        try {
          applyDetail(await siteApi.adminUser(u.id));
        } catch (e) {
          setError(e instanceof Error ? e.message : "Не удалось загрузить пользователя.");
        } finally {
          setBusy(null);
        }
      }
    },
    [expanded, details, applyDetail]
  );

  const confirmOrder = useCallback(
    async (orderId: string) => {
      setBusy(`order:${orderId}`);
      setNotice(null);
      try {
        await siteApi.adminConfirmOrder(orderId);
        setNotice("Заказ подтверждён — подписка выдана.");
        await refreshPayments();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Не удалось подтвердить заказ.");
      } finally {
        setBusy(null);
      }
    },
    [refreshPayments]
  );

  if (denied) {
    return (
      <div className="site-container">
        <div className="page-heading">
          <h1>Страница не найдена.</h1>
          <Link href="/" className="site-link">На главную</Link>
        </div>
      </div>
    );
  }

  if (!overview) {
    return <div className="loading-state" role="status">{error ?? "Загружаем панель…"}</div>;
  }

  const stats = [
    { label: "пользователей сайта", value: overview.users_site },
    { label: "подтвердили почту", value: overview.users_verified },
    { label: "пользователей бота", value: overview.users_bot },
    { label: "новых за 7 дней", value: overview.users_new_7d },
    { label: "активных подписок", value: overview.subscriptions_active },
    { label: "пробных", value: overview.subscriptions_trial },
    { label: "истекает ≤3 дн.", value: overview.subscriptions_expiring_3d },
    { label: "успешных платежей", value: overview.orders_paid },
    { label: "ожидают оплаты", value: overview.orders_pending },
    { label: "выручка всего", value: formatRub(overview.revenue_rub), raw: true },
    { label: "за 30 дней", value: formatRub(overview.revenue_30d), raw: true },
    { label: "средний чек", value: formatRub(overview.avg_check), raw: true },
  ];

  const funnel = [
    { label: "зарегистрировались", value: overview.users_site },
    { label: "подтвердили почту", value: overview.users_verified },
    { label: "с активной подпиской", value: overview.site_users_with_sub },
    { label: "оплатили хотя бы раз", value: overview.paying_site_users },
  ];
  const funnelBase = funnel[0].value || 1;

  return (
    <div className="site-container">
      <div className="page-heading dashboard-top">
        <div>
          <div className="site-eyebrow">АДМИН-ПАНЕЛЬ</div>
          <h1>Управление сервисом.</h1>
        </div>
        <div className="admin-page-actions">
          <Link href="/panel/denials" className="site-btn site-btn--outline site-btn--small">Отказы в регистрации</Link>
          <Link href="/cabinet" className="site-btn site-btn--outline site-btn--small">
            <ArrowLeft size={16} aria-hidden /> В кабинет
          </Link>
        </div>
      </div>

      {error && (
        <div className="site-alert" role="alert">
          {error}
          <button className="admin-dismiss" onClick={() => setError(null)} aria-label="Скрыть">×</button>
        </div>
      )}
      {notice && <div className="site-alert site-alert--success" role="status">{notice}</div>}

      <div className="admin-stats">
        {stats.map((s) => (
          <div className="admin-stat" key={s.label}>
            <strong>{s.value}</strong>
            <span>{s.label}</span>
          </div>
        ))}
      </div>

      <section className="site-panel">
        <h2>Конверсия сайта</h2>
        <div className="funnel">
          {funnel.map((f) => (
            <div className="funnel-row" key={f.label}>
              <span className="funnel-label">{f.label}</span>
              <div className="funnel-bar">
                <div
                  className="funnel-fill"
                  style={{ width: `${Math.max(2, Math.round((f.value / funnelBase) * 100))}%` }}
                />
              </div>
              <span className="funnel-value">
                {f.value} · {Math.round((f.value / funnelBase) * 100)}%
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="site-panel">
        <h2>Выручка по дням — 30 дней</h2>
        {chart.every((d) => d.amount === 0) ? (
          <p className="site-panel-description">За последние 30 дней оплат не было.</p>
        ) : (
          <div className="admin-chart" role="img" aria-label="Выручка по дням за 30 дней">
            {chart.map((d) => (
              <div
                key={d.day}
                className={`admin-chart-bar${d.amount > 0 ? " is-filled" : ""}`}
                style={{ height: `${d.pct}%` }}
                title={`${d.day}: ${formatRub(d.amount)}`}
              />
            ))}
          </div>
        )}
      </section>

      {pending.length > 0 && (
        <section className="site-panel">
          <h2>Ожидают оплаты ({pending.length})</h2>
          <ul className="order-list">
            {pending.map((p) => (
              <li key={p.id}>
                <div className="order-info">
                  <strong>{p.title || "Подписка"}</strong>
                  <small>{p.user} · создан {formatDate(p.created_at)}</small>
                </div>
                <div className="order-amount admin-order-actions">
                  <div>{formatRub(p.amount)}</div>
                  <button
                    className="site-btn site-btn--orange site-btn--small"
                    disabled={busy === `order:${p.id}`}
                    onClick={() => confirmOrder(p.id)}
                  >
                    {busy === `order:${p.id}` ? "…" : "Подтвердить"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="site-panel">
        <div className="admin-section-head">
          <h2>Вайтлист регистрации{whitelist.length ? ` (${whitelist.length})` : ""}</h2>
          <Link href="/panel/denials" className="admin-chip">Отказы</Link>
        </div>
        <p style={{ fontSize: 12, color: "var(--site-muted)", marginTop: 6 }}>
          Почты из этого списка не попадают под анти-фарм ограничения при регистрации.
        </p>
        <div className="admin-form-row admin-promo-form" style={{ marginTop: 12 }}>
          <input
            className="admin-input promo-wide"
            style={{ minWidth: 220, flex: "1 1 220px" }}
            type="email"
            placeholder="email@example.com"
            value={whitelistEmail}
            onChange={(e) => setWhitelistEmail(e.target.value)}
          />
          <button
            className="admin-chip"
            disabled={!whitelistEmail.includes("@") || busy === "wl:add"}
            onClick={async () => {
              try {
                await siteApi.adminWhitelistAdd(whitelistEmail.trim());
                const r = await siteApi.adminWhitelist();
                setWhitelist(r.items || []);
                setWhitelistEmail("");
              } catch { /* ignore */ }
            }}
          >
            Добавить
          </button>
        </div>
        {whitelist.length > 0 && (
          <ul className="admin-promo-list">
            {whitelist.map((w) => (
              <li key={w.id}>
                <span>{w.email}</span>
                <button
                  className="admin-chip admin-chip--danger"
                  onClick={async () => {
                    try {
                      await siteApi.adminWhitelistDelete(w.id);
                      setWhitelist((prev) => prev.filter((x) => x.id !== w.id));
                    } catch { /* ignore */ }
                  }}
                >
                  Удалить
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="site-panel">
        <div className="admin-section-head">
          <h2>Бонусные ссылки{bonuses ? ` (${bonuses.length})` : ""}</h2>
          <button className="admin-chip" onClick={toggleBonuses}>
            {showBonuses ? "Скрыть" : "Открыть"}
          </button>
        </div>
        {showBonuses && (
          <>
            <div className="admin-form-row admin-promo-form">
              <input
                className="admin-input promo-wide"
                style={{ minWidth: 220, flex: "1 1 220px" }}
                type="email"
                list="admin-bonus-emails"
                placeholder="почта аккаунта"
                value={bonusForm.email}
                onChange={(e) => setBonusForm((f) => ({ ...f, email: e.target.value }))}
                aria-label="Почта аккаунта для бонуса"
              />
              <datalist id="admin-bonus-emails">
                {users.filter((u) => u.email).slice(0, 500).map((u) => (
                  <option key={u.id} value={u.email ?? ""} />
                ))}
              </datalist>
              <input
                className="admin-input" inputMode="numeric"
                value={bonusForm.days}
                onChange={(e) => setBonusForm((f) => ({ ...f, days: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) }))}
                aria-label="Дней бонуса"
              />
              <span>дн.</span>
              <button
                className="site-btn site-btn--orange site-btn--small"
                disabled={bonusBusy || !Number(bonusForm.days) || !bonusForm.email.includes("@")}
                onClick={createBonus}
              >
                Создать ссылку
              </button>
            </div>
            {bonusCreated && (
              <div className="site-alert site-alert--success" role="status" style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <span>Ссылка готова: <strong style={{ wordBreak: "break-all" }}>{bonusCreated}</strong></span>
                <button className="admin-chip" onClick={() => copyBonus(bonusCreated)}>
                  {bonusCopied === bonusCreated ? "Скопировано" : "Копировать"}
                </button>
                {bonusMail && <span style={{ flexBasis: "100%" }}>{bonusMail}</span>}
              </div>
            )}
            {bonuses === null ? (
              <p className="site-panel-description">Загружаю…</p>
            ) : bonuses.length === 0 ? (
              <p className="site-panel-description">Бонусных ссылок пока нет.</p>
            ) : (
              <ul className="order-list">
                {bonuses.map((b) => (
                  <li key={b.id}>
                    <div className="order-info">
                      <strong>
                        +{b.days} дн. · {b.email}
                        {b.redeemed_at ? <span className="admin-badge">получен</span> : null}
                      </strong>
                      <small>
                        /bonus/{b.code} · создан {formatDate(b.created_at)}
                        {b.redeemed_at ? ` · получен ${formatDate(b.redeemed_at)}` : " · ждёт получения"}
                      </small>
                    </div>
                    <div className="admin-row-actions">
                      {!b.redeemed_at && (
                        <button className="admin-chip" onClick={() => copyBonus(bonusUrl(b.code))}>
                          {bonusCopied === bonusUrl(b.code) ? "Скопировано" : "Копировать"}
                        </button>
                      )}
                      <button
                        className="admin-chip admin-chip--danger"
                        disabled={bonusBusy}
                        onClick={() => removeBonus(b.id)}
                      >
                        Удалить
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <div className="admin-manage-block" style={{ marginTop: 24 }}>
              <div className="admin-block-title">Бонусы за активность</div>
              <div className="admin-quick">
                <button
                  className="admin-chip"
                  disabled={periodBonusCreating !== null}
                  onClick={() => createPeriodBonus("weekly")}
                >
                  {periodBonusCreating === "weekly" ? "Создаю…" : "Создать еженедельный"}
                </button>
                <button
                  className="admin-chip"
                  disabled={periodBonusCreating !== null}
                  onClick={() => createPeriodBonus("monthly")}
                >
                  {periodBonusCreating === "monthly" ? "Создаю…" : "Создать ежемесячный"}
                </button>
              </div>
              {periodBonuses === null ? (
                <p className="site-panel-description">Загружаю…</p>
              ) : periodBonuses.length === 0 ? (
                <p className="site-panel-description">Бонусов за активность пока нет.</p>
              ) : (
                <ul className="order-list">
                  {periodBonuses.map((b) => {
                    const detail = periodBonusDetails[b.id];
                    const expandedPeriodBonus = periodBonusExpanded === b.id;
                    return (
                      <li key={b.id} style={{ flexWrap: "wrap" }}>
                        <div className="order-info" style={{ minWidth: 0 }}>
                          <strong>
                            {b.kind === "weekly" ? "Еженедельный" : "Ежемесячный"} бонус
                          </strong>
                          <small>
                            {formatDate(b.period_start)} — {formatDate(b.period_end)}
                          </small>
                          <small>
                            {b.eligible_count} получателей · {b.total_hours} ч. · забрали {b.redeemed_count}
                          </small>
                        </div>
                        <div className="admin-row-actions" style={{ flexWrap: "wrap", justifyContent: "flex-end" }}>
                          <button
                            className="admin-chip"
                            onClick={() => copyBonus(b.url)}
                          >
                            {bonusCopied === b.url ? "Скопировано" : "Копировать ссылку"}
                          </button>
                          <button className="admin-chip" onClick={() => togglePeriodBonus(b.id)}>
                            {periodBonusLoading === b.id ? "Загружаю…" : expandedPeriodBonus ? "Скрыть" : "Получатели"}
                          </button>
                          <button
                            className="admin-chip admin-chip--danger"
                            disabled={periodBonusDeleting === b.id}
                            onClick={() => removePeriodBonus(b)}
                          >
                            {periodBonusDeleting === b.id ? "Удаляю…" : "Удалить"}
                          </button>
                        </div>
                        {expandedPeriodBonus && (
                          <div style={{ flexBasis: "100%", minWidth: 0 }}>
                            {periodBonusLoading === b.id ? (
                              <p className="site-panel-description">Загружаю получателей…</p>
                            ) : detail?.grants.length ? (
                              <div style={{ overflowX: "auto" }}>
                                <table style={{ width: "100%", tableLayout: "fixed", borderCollapse: "collapse", fontSize: 11 }}>
                                  <thead>
                                    <tr>
                                      <th style={{ width: "38%", textAlign: "left" }}>Email</th>
                                      <th style={{ width: "16%", textAlign: "left" }}>ГБ</th>
                                      <th style={{ width: "20%", textAlign: "left" }}>VIP</th>
                                      <th style={{ width: "12%", textAlign: "left" }}>Часы</th>
                                      <th style={{ width: "14%", textAlign: "left" }}>Получен</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {detail.grants.map((grant) => (
                                      <tr key={grant.email} style={{ borderTop: "1px solid var(--site-line)" }}>
                                        <td style={{ padding: "7px 4px 7px 0", overflowWrap: "anywhere" }}>{grant.email}</td>
                                        <td style={{ padding: "7px 4px" }}>{(grant.traffic_bytes / (1024 ** 3)).toFixed(1)}</td>
                                        <td style={{ padding: "7px 4px", overflowWrap: "anywhere" }}>{grant.rank_name}</td>
                                        <td style={{ padding: "7px 4px" }}>{grant.hours}</td>
                                        <td style={{ padding: "7px 0 7px 4px" }}>{grant.redeemed_at ? "забрал" : "нет"}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            ) : detail ? (
                              <p className="site-panel-description">Нет получателей.</p>
                            ) : null}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </>
        )}
      </section>

      <section className="site-panel">
        <div className="admin-section-head">
          <h2>Промокоды{promos ? ` (${promos.length})` : ""}</h2>
          <button className="admin-chip" onClick={togglePromos}>
            {showPromos ? "Скрыть" : "Открыть"}
          </button>
        </div>
        {showPromos && (
          <>
            <div className="admin-form-row admin-promo-form">
              <input
                className="admin-input promo-code"
                placeholder="код (пусто — авто)"
                value={promoForm.code}
                onChange={(e) => setPromoForm((f) => ({ ...f, code: e.target.value.toUpperCase() }))}
                aria-label="Код промокода"
              />
              <select
                className="admin-input promo-kind"
                value={promoForm.kind}
                onChange={(e) => setPromoForm((f) => ({ ...f, kind: e.target.value }))}
                aria-label="Тип промокода"
              >
                <option value="percent">скидка %</option>
                <option value="days">+ дни</option>
              </select>
              <input
                className="admin-input" inputMode="numeric"
                value={promoForm.value}
                onChange={(e) => setPromoForm((f) => ({ ...f, value: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) }))}
                aria-label={promoForm.kind === "percent" ? "Процент скидки" : "Дней бонуса"}
              />
              <span>{promoForm.kind === "percent" ? "%" : "дн."}</span>
              <input
                className="admin-input promo-wide" inputMode="numeric"
                placeholder="макс. раз"
                value={promoForm.max_uses}
                onChange={(e) => setPromoForm((f) => ({ ...f, max_uses: e.target.value.replace(/[^0-9]/g, "").slice(0, 5) }))}
                aria-label="Максимум активаций"
              />
              <input
                className="admin-input promo-wide" inputMode="numeric"
                placeholder="срок, дней"
                value={promoForm.valid_days}
                onChange={(e) => setPromoForm((f) => ({ ...f, valid_days: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) }))}
                aria-label="Срок действия в днях"
              />
              <select
                className="admin-input promo-wide"
                value={promoForm.only_months}
                onChange={(e) => setPromoForm((f) => ({ ...f, only_months: e.target.value }))}
                aria-label="Срок: любой / 1 мес / 3 мес / 6 мес / 12 мес"
              >
                <option value="">Срок: любой</option>
                <option value="1">1 мес</option>
                <option value="3">3 мес</option>
                <option value="6">6 мес</option>
                <option value="12">12 мес</option>
              </select>
              <button
                className="site-btn site-btn--orange site-btn--small"
                disabled={promoBusy || !Number(promoForm.value)}
                onClick={createPromo}
              >
                Создать
              </button>
            </div>
            {promos === null ? (
              <p className="site-panel-description">Загружаю…</p>
            ) : promos.length === 0 ? (
              <p className="site-panel-description">Промокодов пока нет.</p>
            ) : (
              <ul className="order-list">
                {promos.map((p) => (
                  <li key={p.id}>
                    <div className="order-info">
                      <strong>
                        {p.code}
                        {!p.is_active && <span className="admin-badge">выкл</span>}
                      </strong>
                      <small>
                        {p.kind === "grant" ? `${p.days} дн. (бот)` : p.label}
                        {" · "}использован {p.used_count}{p.max_uses ? `/${p.max_uses}` : ""}
                        {p.expires_at ? ` · до ${formatDate(p.expires_at)}` : ""}
                      </small>
                    </div>
                    <div className="admin-row-actions">
                      <button
                        className="admin-chip"
                        disabled={promoBusy}
                        onClick={() => togglePromo(p.id)}
                      >
                        {p.is_active ? "Выключить" : "Включить"}
                      </button>
                      <button
                        className="admin-chip admin-chip--danger"
                        disabled={promoBusy}
                        onClick={() => removePromo(p.id)}
                      >
                        Удалить
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </section>

      <section className="site-panel">
        <div className="admin-section-head">
          <h2>Чаты поддержки{threads.some((t) => t.unread > 0) && ` · непрочитанных: ${threads.reduce((s, t) => s + t.unread, 0)}`}</h2>
        </div>
        {threads.length === 0 ? (
          <p className="site-panel-description">Обращений пока не было.</p>
        ) : (
          <div className="admin-chats">
            <div className="admin-thread-list">
              {threads.map((t) => (
                <button
                  type="button"
                  key={t.id}
                  className={`admin-thread-item${threadView?.thread_id === t.id ? " is-active" : ""}`}
                  onClick={() => openThread(t.id)}
                >
                  <span className="t-email">
                    {t.email || "пользователь"}
                    {t.unread > 0 && <span className="t-unread">{t.unread}</span>}
                  </span>
                  {t.last_message && (
                    <span className="t-preview">
                      {t.last_message.sender === "admin" ? "вы: " : ""}
                      {t.last_message.text}
                    </span>
                  )}
                  <span className="t-time">{formatDate(t.updated_at)}</span>
                </button>
              ))}
            </div>
            <div className="admin-thread-view">
              {threadView ? (
                <>
                  <div className="admin-thread-head">
                    Диалог с <strong>{threadView.email || "пользователем"}</strong>
                  </div>
                  <div className="chat-messages" ref={listRef}>
                    {threadView.messages.length === 0 ? (
                      <p className="chat-empty">Сообщений нет.</p>
                    ) : (
                      threadView.messages.map((m) => (
                        <div key={m.id} className={`chat-msg chat-msg--${m.sender === "admin" ? "user" : "admin"}`}>
                          <div className="chat-bubble">{m.text}</div>
                          <small>{fmtTime(m.created_at)}</small>
                        </div>
                      ))
                    )}
                  </div>
                  <footer className="chat-input-row">
                    <input
                      type="text"
                      value={reply}
                      maxLength={2000}
                      placeholder="Ответ пользователю…"
                      onChange={(e) => setReply(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          sendReply();
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="chat-send"
                      onClick={sendReply}
                      disabled={replyBusy || !reply.trim()}
                      aria-label="Отправить"
                    >
                      <PaperPlaneRight size={18} aria-hidden />
                    </button>
                  </footer>
                </>
              ) : (
                <p className="chat-empty">Выберите диалог слева.</p>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="site-panel">
        <div className="admin-section-head">
          <h2>Пользователи ({filteredUsers.length})</h2>
          <div className="admin-filters" role="tablist">
            {(
              [
                ["all", "все"],
                ["active", "с подпиской"],
                ["expiring", "истекают"],
                ["none", "без подписки"],
              ] as [UserFilter, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                className={`admin-chip${filter === key ? " is-on" : ""}`}
                onClick={() => setFilter(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="admin-search">
          <MagnifyingGlass size={15} aria-hidden />
          <input
            className="admin-search-input"
            placeholder="email, @username или telegram id…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        {filteredUsers.length === 0 ? (
          <p className="site-panel-description">Никого не нашли.</p>
        ) : (
          <ul className="order-list admin-user-list">
            {filteredUsers.map((u) => {
              const s = u.subscription;
              const open = expanded === u.id;
              const detail = details[u.id];
              return (
                <li key={u.id} className={open ? "is-open" : ""}>
                  <div className="order-info">
                    <strong>
                      {userLabel(u)}
                      {u.telegram_linked && <TelegramLogo size={14} aria-hidden className="admin-tg" />}
                      {u.is_admin && <span className="admin-badge">админ</span>}
                    </strong>
                    <small>
                      {s
                        ? `${subStatusLabel(s.status)} · ${s.days_left} дн. · устр. ${s.devices_connected}/${s.device_limit}`
                        : u.last_sub_ends_at
                          ? `подписка была до ${formatDate(u.last_sub_ends_at)}`
                          : "без подписки"}
                      {u.orders_paid > 0 ? ` · ${formatRub(u.total_paid)}` : ""}
                    </small>
                  </div>
                  <div className="admin-row-actions">
                    {!u.email_verified && u.email && (
                      <span className="admin-flag" title="Почта не подтверждена">
                        <X size={13} aria-hidden /> почта
                      </span>
                    )}
                    <button
                      className="site-btn site-btn--outline site-btn--small"
                      disabled={busy?.startsWith(u.id)}
                      onClick={() =>
                        runUserAction(u.id, "grant30", () => siteApi.adminGrant(u.id, { days: 30 }), "+30 дней выдано")
                      }
                    >
                      +30 дн
                    </button>
                    <button
                      className="site-btn site-btn--dark site-btn--small"
                      onClick={() => toggleExpand(u)}
                    >
                      {open ? "Скрыть" : "Управление"}
                    </button>
                  </div>
                  {open && (
                    <UserManage
                      detail={detail}
                      loading={busy === `${u.id}:load`}
                      busy={busy}
                      confirming={confirming}
                      setConfirming={setConfirming}
                      onAction={runUserAction}
                      onRefresh={async () => applyDetail(await siteApi.adminUser(u.id))}
                      onDeleted={deleteUser}
                    />
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="site-panel">
        <h2>Успешные платежи ({payments.length})</h2>
        {payments.length === 0 ? (
          <p className="site-panel-description">Оплаченных заказов пока нет.</p>
        ) : (
          <ul className="order-list">
            {payments.map((p) => (
              <li key={p.id}>
                <div className="order-info">
                  <strong>{p.title || "Подписка"}</strong>
                  <small>
                    {p.user} · оплачен {formatDate(p.paid_at)} · {p.provider}
                    {p.kind ? ` · ${p.kind}` : ""}
                  </small>
                </div>
                <div className="order-amount">
                  <div>{formatRub(p.amount)}</div>
                  <span className="order-paid">Оплачен</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

/* ── Expandable per-user management card ─────────────────────────────── */

function UserManage({
  detail,
  loading,
  busy,
  confirming,
  setConfirming,
  onAction,
  onRefresh,
  onDeleted,
}: {
  detail: AdminUserDetail | undefined;
  loading: boolean;
  busy: string | null;
  confirming: string | null;
  setConfirming: (v: string | null) => void;
  onAction: (userId: string, action: string, fn: () => Promise<AdminUserDetail>, okMsg: string) => void;
  onRefresh: () => Promise<void>;
  onDeleted: (userId: string) => void;
}) {
  const [blockReasons, setBlockReasons] = useState<{ code: string; title: string; clause: string }[]>([{ code: "suspicious_activity", title: "Подозрительная активность", clause: "п. 4.1" }]);
  const [blockReason, setBlockReason] = useState("suspicious_activity");
  useEffect(() => {
    siteApi.adminBlockReasons().then((r) => {
      if (r.reasons?.length) {
        setBlockReasons(r.reasons);
        setBlockReason(r.reasons[0].code);
      }
    }).catch(() => {});
  }, []);

  const [days, setDays] = useState("30");
  const [devices, setDevices] = useState("");
  const [copied, setCopied] = useState(false);

  const userId = detail?.user.id;
  const serverLimit = detail?.subscription?.device_limit;

  // Sync the device input only when the card switches user or the stored
  // limit itself changes — otherwise the admin cannot clear/edit the field.
  useEffect(() => {
    setDevices(serverLimit ? String(serverLimit) : "");
  }, [userId, serverLimit]);

  if (loading || !detail) {
    return <div className="admin-manage"><p className="site-panel-description">Загружаю карточку…</p></div>;
  }

  const u = detail.user;
  const s = detail.subscription;
  const subActive = s && ["trial", "active"].includes(s.status) && (s.days_left ?? 0) > 0;
  const isBusy = (a: string) => busy === `${u.id}:${a}`;

  const grant = (d: number) =>
    onAction(u.id, "grant", () => siteApi.adminGrant(u.id, {
      days: d,
      device_limit: devices ? Number(devices) : undefined,
      clear_traffic_limit: true,
    }), `Выдано ${d} дн.`);

  return (
    <div className="admin-manage">
      <div className="admin-manage-grid">
        <div className="admin-manage-block">
          <div className="admin-block-title">Подписка</div>
          {s ? (
            <>
              <div className="admin-kv">
                <span>статус</span><b>{subStatusLabel(s.status)}{subActive ? ` · ещё ${s.days_left} дн.` : ""}</b>
                <span>до</span><b>{formatDate(s.ends_at)}</b>
                <span>трафик</span>
                <b>
                  {fmtGb(s.vpn?.used_traffic_gb ?? s.traffic_used_gb)}
                  {" / "}
                  {s.traffic_limit_gb ? `${s.traffic_limit_gb} ГБ` : "∞"}
                </b>
                <span>устройства</span><b>{s.devices?.length ?? s.devices_used} / {s.device_limit}</b>
                {detail.proxy && <><span>прокси</span><b>{detail.proxy.title} · {detail.proxy.status}</b></>}
              </div>
              {s.vpn && (
                <div className="admin-vpn">
                  VPN-панель: {s.vpn.error ? `ошибка — ${s.vpn.error}` :
                    s.vpn.found === false ? "не найден" :
                    `${s.vpn.status ?? "?"}${s.vpn.online_at ? ` · был в сети ${formatDate(s.vpn.online_at)}` : ""}`}
                </div>
              )}
              {s.sub_url && (
                <button
                  className="site-btn site-btn--outline site-btn--small admin-copy"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(s.sub_url!);
                      setCopied(true);
                      setTimeout(() => setCopied(false), 1500);
                    } catch { /* clipboard blocked */ }
                  }}
                >
                  <Copy size={14} aria-hidden /> {copied ? "Скопировано" : "Ссылка подписки"}
                </button>
              )}
            </>
          ) : (
            <p className="site-panel-description">Подписки никогда не было — выдайте ниже.</p>
          )}

          {s?.devices && s.devices.length > 0 && (
            <div className="admin-devices">
              {s.devices.map((d) => (
                <span className={`admin-device${d.is_blocked ? " is-blocked" : ""}`} key={d.id}>
                  {d.label}
                  <button
                    aria-label={`Отвязать ${d.label}`}
                    disabled={isBusy(`kick:${d.id}`)}
                    onClick={() =>
                      onAction(u.id, `kick:${d.id}`, () => siteApi.adminKickDevice(u.id, d.id), "Устройство отвязано")
                    }
                  >×</button>
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="admin-manage-block">
          <div className="admin-block-title">Прокси</div>
          {detail.proxy ? (
            <div className="admin-kv">
              <span>статус</span><b>{detail.proxy.title ?? "прокси"} · {detail.proxy.status}</b>
              {detail.proxy.ends_at && <><span>до</span><b>{formatDate(detail.proxy.ends_at)}</b></>}
              {detail.proxy.stats && !detail.proxy.stats.error && (
                <>
                  <span>онлайн</span><b>{detail.proxy.stats.unique_ips} устр. · {detail.proxy.stats.connections} соед.</b>
                  <span>трафик</span><b>{formatGbBytes(detail.proxy.stats.traffic_bytes)}</b>
                </>
              )}
            </div>
          ) : (
            <p className="site-panel-description">Прокси не выдавался.</p>
          )}
          <div className="admin-quick">
            {[30, 90].map((d) => (
              <button
                key={d}
                className="admin-chip"
                disabled={isBusy("pgrant")}
                onClick={() => onAction(u.id, "pgrant", () => siteApi.adminGrantProxy(u.id, d), `Прокси +${d} дн.`)}
              >
                +{d} дн.
              </button>
            ))}
            {detail.proxy?.tg_url && (
              <button
                className="admin-chip"
                onClick={() => navigator.clipboard?.writeText(detail.proxy!.tg_url!).then(() => setCopied(true)).then(() => setTimeout(() => setCopied(false), 1500))}
              >
                Ссылка прокси
              </button>
            )}
            {detail.proxy && detail.proxy.status !== "disabled" &&
              (confirming === `${u.id}:proxy` ? (
                <>
                  <button
                    className="admin-chip admin-chip--danger"
                    disabled={isBusy("prevoke")}
                    onClick={() => {
                      setConfirming(null);
                      onAction(u.id, "prevoke", () => siteApi.adminRevokeProxy(u.id), "Прокси отключён");
                    }}
                  >
                    Точно отключить?
                  </button>
                  <button className="admin-chip" onClick={() => setConfirming(null)}>Отмена</button>
                </>
              ) : (
                <button className="admin-chip admin-chip--danger" onClick={() => setConfirming(`${u.id}:proxy`)}>
                  Отключить прокси
                </button>
              ))}
          </div>
        </div>

        <div className="admin-manage-block">
          <div className="admin-block-title">YouTube без рекламы</div>
          {s?.vpn?.found ? (
            <>
              <div className="admin-kv">
                <span>статус</span><b>{s.vpn.youtube ? "выдан" : "не выдан"}</b>
              </div>
              <div className="admin-quick">
                {s.vpn.youtube ? (
                  confirming === `${u.id}:yt` ? (
                    <>
                      <button
                        className="admin-chip admin-chip--danger"
                        disabled={isBusy("ytrevoke")}
                        onClick={() => {
                          setConfirming(null);
                          onAction(u.id, "ytrevoke", () => siteApi.adminRevokeYoutube(u.id), "YouTube отозван");
                        }}
                      >
                        Точно отозвать?
                      </button>
                      <button className="admin-chip" onClick={() => setConfirming(null)}>Отмена</button>
                    </>
                  ) : (
                    <button className="admin-chip admin-chip--danger" onClick={() => setConfirming(`${u.id}:yt`)}>
                      Отозвать
                    </button>
                  )
                ) : (
                  <button
                    className="admin-chip"
                    disabled={isBusy("ytgrant")}
                    onClick={() => onAction(u.id, "ytgrant", () => siteApi.adminGrantYoutube(u.id), "YouTube выдан")}
                  >
                    Выдать
                  </button>
                )}
              </div>
            </>
          ) : (
            <p className="site-panel-description">нет VPN-подписки</p>
          )}
        </div>

        <div className="admin-manage-block">
          <div className="admin-block-title">Выдать / продлить</div>
          <div className="admin-quick">
            {[7, 30, 90, 365].map((d) => (
              <button key={d} className="admin-chip" disabled={isBusy("grant")} onClick={() => grant(d)}>
                +{d}
              </button>
            ))}
          </div>
          <div className="admin-form-row">
            <input
              className="admin-input" inputMode="numeric" value={days}
              onChange={(e) => setDays(e.target.value.replace(/[^0-9]/g, "").slice(0, 4))}
              aria-label="Дней"
            />
            <span>дн.</span>
            <input
              className="admin-input" inputMode="numeric" value={devices} placeholder="устр."
              onChange={(e) => setDevices(e.target.value.replace(/[^0-9]/g, "").slice(0, 2))}
              aria-label="Лимит устройств"
            />
            <span>устр.</span>
            <button
              className="site-btn site-btn--orange site-btn--small"
              disabled={isBusy("grant") || !Number(days)}
              onClick={() => grant(Number(days))}
            >
              {subActive ? "Продлить" : "Выдать"}
            </button>
          </div>

          <div className="admin-block-title">Действия</div>
          <div className="admin-quick">
            {s && (
              <button
                className="admin-chip"
                disabled={isBusy("reset")}
                onClick={() =>
                  onAction(u.id, "reset", () => siteApi.adminResetTraffic(u.id), "Трафик обнулён")
                }
              >
                Обнулить трафик
              </button>
            )}
            {u.email && !u.email_verified && (
              <button
                className="admin-chip"
                disabled={isBusy("verify")}
                onClick={() =>
                  onAction(u.id, "verify", () => siteApi.adminVerifyEmail(u.id), "Почта подтверждена, триал выдан")
                }
              >
                Подтвердить почту
              </button>
            )}
            {s && s.status !== "disabled" &&
              (confirming === u.id ? (
                <>
                  <button
                    className="admin-chip admin-chip--danger"
                    disabled={isBusy("revoke")}
                    onClick={() => {
                      setConfirming(null);
                      onAction(u.id, "revoke", () => siteApi.adminRevoke(u.id), "Подписка отключена");
                    }}
                  >
                    Точно отключить?
                  </button>
                  <button className="admin-chip" onClick={() => setConfirming(null)}>Отмена</button>
                </>
              ) : (
                <button className="admin-chip admin-chip--danger" onClick={() => setConfirming(u.id)}>
                  Отключить доступ
                </button>
              ))}
            <button className="admin-chip" disabled={loading} onClick={onRefresh}>Обновить</button>
            <button className="admin-chip" title="Жёсткое обновление: сбрасывает кэш и перезагружает страницу" onClick={async () => {
              try {
                if ("caches" in window) {
                  const keys = await caches.keys();
                  await Promise.all(keys.map((k) => caches.delete(k)));
                }
                if ("serviceWorker" in navigator) {
                  const regs = await navigator.serviceWorker.getRegistrations();
                  await Promise.all(regs.map((r) => r.unregister()));
                }
              } catch {}
              const url = new URL(window.location.href);
              url.searchParams.set("hard", String(Date.now()));
              window.location.replace(url.toString());
            }}>Обновить полностью</button>
          </div>
        </div>
      </div>

      {detail.orders.length > 0 && (
        <div className="admin-user-orders">
          {detail.orders.slice(0, 5).map((o) => (
            <span className="admin-order-chip" key={o.id}>
              {formatRub(o.amount)} · {o.status === "paid" ? "оплачен" : o.status} · {formatDate(o.created_at)}
            </span>
          ))}
        </div>
      )}

      <div className="admin-meta">
        зарегистрирован {formatDate(u.created_at)}
        {(u.registration_ip || u.last_seen_ip) && (
          <span className="admin-ips">
            {" · "}рег. ip {u.registration_ip || "—"}
            {u.last_seen_ip && u.last_seen_ip !== u.registration_ip ? ` · посл. ip ${u.last_seen_ip}` : ""}
          </span>
        )}
        {u.telegram_id ? ` · tg ${u.telegram_id}` : ""}
        {u.username ? ` · @${u.username}` : ""}
        {" · id "}{u.id.slice(0, 8)}
        {u.is_blocked && <span className="admin-chip--danger" style={{marginLeft: 6, padding: "1px 8px", borderRadius: 8}}>заблокирован</span>}
        {u.email_verified && <span className="admin-ok"><Check size={12} aria-hidden /> почта подтверждена</span>}
      </div>

      {detail.vpn_ips && detail.vpn_ips.length > 0 && (
        <div className="admin-vpn-ips">
          <span className="admin-vpn-ips-title">VPN IP ({detail.vpn_ips.length}):</span>
          {detail.vpn_ips.slice(0, 10).map((v) => (
            <span className="admin-order-chip" key={v.ip}>
              {v.ip} · {v.hits}× · {formatDate(v.last_seen)}
            </span>
          ))}
        </div>
      )}

      <div className="admin-danger">
        {confirming === `${u.id}:block` ? (
          <>
            {!u.is_blocked && (
              <select
                className="admin-input"
                style={{ width: "auto", minWidth: 240 }}
                value={blockReason}
                onChange={(e) => setBlockReason(e.target.value)}
                title="Причина блокировки"
              >
                {blockReasons.map((r) => (
                  <option key={r.code} value={r.code}>{r.title} ({r.clause})</option>
                ))}
              </select>
            )}
            <button
              className="admin-chip admin-chip--danger"
              disabled={isBusy("block")}
              onClick={() => {
                setConfirming(null);
                onAction(u.id, "block", async () => {
                  await siteApi.adminBlockUser(u.id, !u.is_blocked, u.is_blocked ? undefined : blockReason);
                  return siteApi.adminUser(u.id);
                }, u.is_blocked ? "Пользователь разблокирован." : "Пользователь заблокирован: сайт и VPN отключены, письмо с причиной отправлено на почту.");
              }}
            >
              {u.is_blocked ? "Точно разблокировать?" : "Точно заблокировать? VPN тоже отключится"}
            </button>
            <button className="admin-chip" onClick={() => setConfirming(null)}>Отмена</button>
          </>
        ) : (
          <button
            className="admin-chip admin-chip--danger"
            disabled={isBusy("block") || u.is_admin}
            title={u.is_admin ? "Администратора заблокировать нельзя" : undefined}
            onClick={() => setConfirming(`${u.id}:block`)}
          >
            {u.is_blocked ? "Разблокировать" : "Заблокировать"}
          </button>
        )}
        {confirming === `${u.id}:delete` ? (
          <>
            <button
              className="admin-chip admin-chip--danger"
              disabled={isBusy("delete")}
              onClick={() => {
                setConfirming(null);
                onDeleted(u.id);
              }}
            >
              Точно удалить? Доступ и данные сотрутся
            </button>
            <button className="admin-chip" onClick={() => setConfirming(null)}>Отмена</button>
          </>
        ) : (
          <button
            className="admin-chip admin-chip--danger"
            disabled={isBusy("delete") || u.is_admin}
            title={u.is_admin ? "Администратора удалить нельзя" : undefined}
            onClick={() => setConfirming(`${u.id}:delete`)}
          >
            Удалить пользователя
          </button>
        )}
      </div>
    </div>
  );
}
