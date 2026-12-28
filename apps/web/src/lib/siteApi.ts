"use client";

const API = (process.env.NEXT_PUBLIC_API_URL || "https://api.bigwinzone.ru").replace(/\/$/, "");
const TOKEN_KEY = "enigma_site_token";

export const GENERIC_ERROR = "Не удалось связаться с сервером. Проверьте интернет и попробуйте ещё раз.";

export type Device = {
  id: string;
  label: string;
  device_os?: string | null;
  device_model?: string | null;
  last_seen_at?: string | null;
};

export type Subscription = {
  id: string;
  status: "trial" | "active" | string;
  ends_at: string;
  days_left?: number | null;
  traffic_limit_gb: number | null;
  device_limit: number;
  devices_used: number;
  extra_devices?: number;
  extra_devices_until?: string | null;
  devices?: Device[] | null;
  title?: string | null;
  sub_url?: string | null;
  happ_deep_link?: string | null;
  happ_open_url?: string | null;
};

export type ProxyInfo = {
  id?: string;
  status: string;
  active: boolean;
  title?: string | null;
  mode?: string;
  starts_at?: string | null;
  ends_at?: string | null;
  host?: string;
  port?: string;
  secret?: string;
  tg_url?: string;
  https_url?: string;
  stats?: {
    connections: number;
    unique_ips: number;
    traffic_bytes: number;
    enabled?: boolean;
    error?: string;
  } | null;
};

export type Me = {
  id: string;
  email: string;
  created_at?: string | null;
  is_admin?: boolean;
  balance?: string;
  referral_code?: string;
  ref_discount?: boolean;
  subscription: Subscription | null;
  proxy: ProxyInfo | null;
  proxy_available?: boolean;
  bonuses_available?: number;
};

export type MyBonus = {
  code: string;
  days: number;
  created_at: string | null;
  redeemed_at: string | null;
  source: "vip" | "gift" | string;
};

export type ReferralRow = {
  label: string;
  orders_paid: number;
  paid_total: string;
  bonus_total: string;
};

export type Referrals = {
  code: string;
  link: string;
  balance: string;
  invited: number;
  paid_count: number;
  earned_total: string;
  referrals: ReferralRow[];
};

export type AdminOverview = {
  users_site: number;
  users_verified: number;
  users_bot: number;
  users_new_7d: number;
  users_new_30d: number;
  site_users_with_sub: number;
  paying_site_users: number;
  subscriptions_active: number;
  subscriptions_trial: number;
  subscriptions_paid: number;
  subscriptions_expiring_3d: number;
  orders_paid: number;
  orders_pending: number;
  orders_failed: number;
  paying_users: number;
  revenue_rub: string;
  revenue_7d: string;
  revenue_30d: string;
  avg_check: string;
  revenue_daily: { day: string; amount: string }[];
};

export type AdminUser = {
  id: string;
  email: string | null;
  telegram_id?: number | null;
  username?: string | null;
  created_at?: string | null;
  email_verified: boolean;
  registration_ip?: string | null;
  last_seen_ip?: string | null;
  is_admin: boolean;
  telegram_linked: boolean;
  orders_paid: number;
  total_paid: string;
  last_sub_ends_at?: string | null;
  subscription: {
    status: string;
    ends_at: string;
    days_left: number;
    device_limit: number;
    devices_connected: number;
    traffic_used_gb: string;
  } | null;
};

export type AdminDevice = {
  id: string;
  hwid: string;
  label: string;
  device_os?: string | null;
  device_model?: string | null;
  is_blocked: boolean;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
};

export type AdminSubDetail = {
  id: string;
  status: string;
  ends_at: string;
  days_left?: number | null;
  traffic_limit_gb: number | null;
  traffic_used_gb: string;
  device_limit: number;
  devices_used: number;
  devices?: AdminDevice[];
  sub_url?: string | null;
  happ_open_url?: string | null;
  marzban_username?: string | null;
  vpn?: {
    username?: string;
    status?: string;
    online_at?: string | null;
    used_traffic_gb?: number;
    found?: boolean;
    error?: string;
    youtube?: boolean;
  } | null;
};

export type AdminUserDetail = {
  user: {
    id: string;
    email: string | null;
    telegram_id: number | null;
    username: string | null;
    is_admin: boolean;
    email_verified: boolean;
    registration_ip?: string | null;
    last_seen_ip?: string | null;
    is_blocked?: boolean;
    created_at?: string | null;
  };
  subscription: AdminSubDetail | null;
  proxy: ProxyInfo | null;
  orders: Order[];
  vpn_ips?: { ip: string; last_seen: string | null; hits: number }[];
};

export type AdminGrantBody = {
  days: number;
  device_limit?: number;
  traffic_gb?: number;
  clear_traffic_limit?: boolean;
};

export type AdminLimitsBody = {
  device_limit?: number;
  traffic_gb?: number;
  clear_traffic_limit?: boolean;
};

export type PromoInfo = {
  code: string;
  kind: "percent" | "days" | string;
  value: number;
  label: string;
  only_months?: number | null;
};

export type PeriodBonusKind = "weekly" | "monthly";
export type BonusInfo = {
  status: "available" | "redeemed" | "not_eligible" | "invalid";
  days?: number;
  hours?: number;
  kind?: PeriodBonusKind;
  ends_at?: string | null;
};

export type AdminBonus = {
  id: string;
  code: string;
  days: number;
  email: string | null;
  created_at: string | null;
  redeemed_at: string | null;
  email_sent?: boolean;
};

export type AdminPeriodBonus = {
  id: string;
  code: string;
  url: string;
  kind: PeriodBonusKind;
  period_start: string;
  period_end: string;
  created_at: string;
  eligible_count: number;
  total_hours: number;
  redeemed_count: number;
};

export type AdminPeriodBonusGrant = {
  email: string;
  traffic_bytes: number;
  vip_rank: number;
  rank_name: string;
  hours: number;
  redeemed_at: string | null;
};

export type AdminPeriodBonusDetail = AdminPeriodBonus & {
  grants: AdminPeriodBonusGrant[];
};

export type AdminDenial = {
  email: string;
  attempts: number;
  last_at: string | null;
  reason: string;
  ip: string | null;
  whitelisted: boolean;
  registered: boolean;
};

export type AdminPromo = {
  id: string;
  code: string;
  kind: string;
  percent?: number | null;
  days: number;
  value: number;
  label: string;
  is_active: boolean;
  used_count: number;
  max_uses?: number | null;
  only_months?: number | null;
  expires_at?: string | null;
  created_at?: string | null;
  note?: string | null;
};

export type AdminPromoBody = {
  code?: string;
  kind: "percent" | "days";
  value: number;
  max_uses?: number;
  valid_days?: number;
  only_months?: number | null;
  note?: string;
};

export type AdminPayment = {
  id: string;
  user: string;
  email: string | null;
  amount: string;
  currency: string;
  status: string;
  title?: string | null;
  kind?: string | null;
  duration_days?: number | null;
  device_limit?: number | null;
  provider: string;
  created_at?: string | null;
  paid_at?: string | null;
};

export type SupportMsg = { id: string; sender: string; text: string; created_at: string };
export type SupportThreadView = { thread_id: string | null; unread: number; messages: SupportMsg[] };
export type AdminThread = {
  id: string;
  email: string | null;
  unread: number;
  updated_at: string | null;
  last_message: SupportMsg | null;
};
export type AdminThreadView = { thread_id: string; email: string | null; messages: SupportMsg[] };

export type Session = { access_token: string; user: Me };
export type RegisterResult = { status: "pending_verification" | string; email: string };

export type Pricing = {
  plan_name: string;
  base_devices: number;
  max_devices: number;
  extra_device_price_per_month: number;
  trial_days: number;
  periods: { months: number; price: number; per_month: number }[];
  proxy?: { plan_name: string; periods: { months: number; price: number; per_month: number }[] };
};

export type Quote = {
  months: number;
  days: number;
  devices: number;
  extra_devices: number;
  base_price: number;
  extra_price: number;
  total: number;
  title: string;
};

export type DevicesQuote = { extra_devices: number; devices: number; months: number; days?: number; total: number; title: string };

export type Order = {
  id: string;
  status: "pending" | "paid" | "canceled" | string;
  amount: string;
  payment_url?: string | null;
  created_at: string;
  paid_at?: string | null;
  title?: string | null;
  meta?: Record<string, unknown> | null;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event("enigma-auth"));
}

async function request<T>(path: string, init: RequestInit = {}, auth = true): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = getToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { cache: "no-store", ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } });
  } catch {
    throw new ApiError(0, GENERIC_ERROR);
  }
  if (!res.ok) {
    let message = GENERIC_ERROR;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) message = humanizeValidation(data.detail[0]);
    } catch {
      /* keep generic message */
    }
    if (res.status === 401 && auth) {
      setToken(null);
      if (!path.startsWith("/api/v1/site/login")) message = "Сессия истекла. Войдите ещё раз.";
    }
    if (res.status >= 500) message = "На сервере что-то пошло не так. Мы уже разбираемся — попробуйте через минуту.";
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

function humanizeValidation(item: { loc?: unknown[]; msg?: string }): string {
  const field = String(item.loc?.[item.loc.length - 1] ?? "");
  if (field === "email") return "Введите корректный адрес электронной почты.";
  if (field === "password") return "Пароль должен быть не короче 8 символов.";
  return "Проверьте правильность заполнения формы.";
}

export type VipRank = { index: number; name: string; threshold_bytes: number; gift_days: number; reached?: boolean };
export type VipStatus = { traffic_bytes: number; rank: VipRank | null; next_rank: VipRank | null; ranks: VipRank[] };

export function formatTraffic(bytes: number): string {
  const tb = bytes / 1024 ** 4;
  if (tb >= 1) return `${Number.isInteger(tb) ? tb : tb.toFixed(2)} ТБ`;
  return formatGbBytes(bytes);
}

export const siteApi = {
  pricing: () => request<Pricing>("/api/v1/site/pricing", {}, false),
  quote: (months: number, extra_devices: number) =>
    request<Quote>("/api/v1/site/orders/quote", { method: "POST", body: JSON.stringify({ months, extra_devices }) }, false),
  register: (email: string, password: string, ref_code?: string, turnstile_token?: string) =>
    request<RegisterResult>("/api/v1/site/register", { method: "POST", body: JSON.stringify({ email, password, ref_code: ref_code || undefined, turnstile_token: turnstile_token || undefined }) }, false),
  login: (email: string, password: string) =>
    request<Session>("/api/v1/site/login", { method: "POST", body: JSON.stringify({ email, password }) }, false),
  verify: (email: string, code: string) =>
    request<Session>("/api/v1/site/verify", { method: "POST", body: JSON.stringify({ email, code }) }, false),
  resend: (email: string) =>
    request<{ ok: boolean; cooldown?: number }>("/api/v1/site/resend", { method: "POST", body: JSON.stringify({ email }) }, false),
  me: () => request<Me>("/api/v1/site/me"),
  createOrder: (months: number, extra_devices: number, promo?: string, use_balance?: boolean) =>
    request<Order>("/api/v1/site/orders", { method: "POST", body: JSON.stringify({ months, extra_devices, promo: promo || undefined, use_balance: !!use_balance }) }),
  referrals: () => request<Referrals>("/api/v1/site/referrals"),
  vip: () => request<VipStatus>("/api/v1/site/vip"),
  bonuses: () => request<{ available: number; items: MyBonus[] }>("/api/v1/site/bonuses"),
  promoCheck: (code: string, months?: number) =>
    request<PromoInfo>("/api/v1/site/promo/check", { method: "POST", body: JSON.stringify({ code, months }) }),
  devicesQuote: (extra_devices: number) =>
    request<DevicesQuote>("/api/v1/site/orders/devices/quote", { method: "POST", body: JSON.stringify({ extra_devices }) }),
  createDevicesOrder: (extra_devices: number) =>
    request<Order>("/api/v1/site/orders/devices", { method: "POST", body: JSON.stringify({ extra_devices }) }),
  createProxyOrder: (months: number) =>
    request<Order>("/api/v1/site/orders/proxy", { method: "POST", body: JSON.stringify({ months }) }),
  orders: () => request<Order[]>("/api/v1/site/orders"),
  order: (id: string) => request<Order>(`/api/v1/site/orders/${id}`),
  kickDevice: (id: string) => request<unknown>(`/api/v1/me/devices/${id}`, { method: "DELETE" }),
  adminOverview: () => request<AdminOverview>("/api/v1/site/admin/overview"),
  adminUsers: () => request<AdminUser[]>("/api/v1/site/admin/users"),
  adminPayments: (status: "paid" | "pending" | "failed" = "paid") =>
    request<AdminPayment[]>(`/api/v1/site/admin/payments?status=${status}`),
  adminUser: (id: string) => request<AdminUserDetail>(`/api/v1/site/admin/users/${id}`),
  adminGrant: (id: string, body: AdminGrantBody) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${id}/grant`, { method: "POST", body: JSON.stringify(body) }),
  adminRevoke: (id: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${id}/revoke`, { method: "POST" }),
  adminLimits: (id: string, body: AdminLimitsBody) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${id}/limits`, { method: "POST", body: JSON.stringify(body) }),
  adminResetTraffic: (id: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${id}/reset-traffic`, { method: "POST" }),
  adminVerifyEmail: (id: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${id}/verify-email`, { method: "POST" }),
  adminKickDevice: (userId: string, deviceId: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${userId}/devices/${deviceId}/kick`, { method: "POST" }),
  adminGrantProxy: (userId: string, days: number) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${userId}/grant-proxy`, { method: "POST", body: JSON.stringify({ days }) }),
  adminRevokeProxy: (userId: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${userId}/revoke-proxy`, { method: "POST" }),
  adminGrantYoutube: (userId: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${userId}/grant-youtube`, { method: "POST" }),
  adminRevokeYoutube: (userId: string) =>
    request<AdminUserDetail>(`/api/v1/site/admin/users/${userId}/revoke-youtube`, { method: "POST" }),
  adminConfirmOrder: (orderId: string) =>
    request<{ ok: boolean; order_status: string; created: boolean }>(
      `/api/v1/site/admin/orders/${orderId}/confirm`, { method: "POST" }
    ),
  adminDeleteUser: (userId: string) =>
    request<{ ok: boolean; deleted: string }>(`/api/v1/site/admin/users/${userId}`, { method: "DELETE" }),
  adminBlockUser: (userId: string, blocked: boolean, reason?: string) =>
    request<{ ok: boolean; blocked: boolean; email_sent?: boolean }>(`/api/v1/site/admin/users/${userId}/block`, { method: "POST", body: JSON.stringify({ blocked, reason }) }),
  adminBlockReasons: () => request<{ reasons: { code: string; title: string; clause: string }[] }>("/api/v1/site/admin/block-reasons"),
  adminDenials: () => request<{ items: AdminDenial[]; total: number }>("/api/v1/site/admin/registration-denials"),
  adminWhitelist: () => request<{ items: { id: string; email: string; note: string | null }[] }>("/api/v1/site/admin/whitelist"),
  adminWhitelistAdd: (email: string, note?: string) => request<{ ok: boolean }>("/api/v1/site/admin/whitelist", { method: "POST", body: JSON.stringify({ email, note }) }),
  adminWhitelistDelete: (id: string) => request<{ ok: boolean }>(`/api/v1/site/admin/whitelist/${id}`, { method: "DELETE" }),
  bonusInfo: (code: string) => request<BonusInfo>(`/api/v1/site/bonus/${encodeURIComponent(code)}`),
  bonusRedeem: (code: string) =>
    request<BonusInfo>(`/api/v1/site/bonus/${encodeURIComponent(code)}/redeem`, { method: "POST" }),
  adminBonuses: () => request<AdminBonus[]>("/api/v1/site/admin/bonuses"),
  adminBonusCreate: (body: { email: string; days: number }) =>
    request<AdminBonus>("/api/v1/site/admin/bonuses", { method: "POST", body: JSON.stringify(body) }),
  adminBonusDelete: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/site/admin/bonuses/${id}`, { method: "DELETE" }),
  adminPeriodBonuses: () => request<AdminPeriodBonus[]>("/api/v1/site/admin/period-bonuses"),
  adminPeriodBonusCreate: (kind: PeriodBonusKind) =>
    request<AdminPeriodBonus>("/api/v1/site/admin/period-bonuses", { method: "POST", body: JSON.stringify({ kind }) }),
  adminPeriodBonus: (id: string) =>
    request<AdminPeriodBonusDetail>(`/api/v1/site/admin/period-bonuses/${id}`),
  adminPeriodBonusDelete: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/site/admin/period-bonuses/${id}`, { method: "DELETE" }),
  adminPromos: () => request<AdminPromo[]>("/api/v1/site/admin/promos"),
  adminPromoCreate: (body: AdminPromoBody) =>
    request<AdminPromo>("/api/v1/site/admin/promos", { method: "POST", body: JSON.stringify(body) }),
  adminPromoToggle: (id: string) =>
    request<AdminPromo>(`/api/v1/site/admin/promos/${id}/toggle`, { method: "POST" }),
  adminPromoDelete: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/site/admin/promos/${id}`, { method: "DELETE" }),
  supportThread: () => request<SupportThreadView>("/api/v1/site/support/thread"),
  supportUnread: () => request<{ unread: number }>("/api/v1/site/support/unread"),
  supportSend: (text: string) =>
    request<{ thread_id: string; message: SupportMsg }>(
      "/api/v1/site/support/messages", { method: "POST", body: JSON.stringify({ text }) }
    ),
  adminThreads: () => request<AdminThread[]>("/api/v1/site/admin/support/threads"),
  adminThread: (id: string) => request<AdminThreadView>(`/api/v1/site/admin/support/threads/${id}`),
  adminReply: (id: string, text: string) =>
    request<{ message: SupportMsg }>(
      `/api/v1/site/admin/support/threads/${id}/reply`, { method: "POST", body: JSON.stringify({ text }) }
    ),
};

export function formatRub(value: number | string): string {
  const n = typeof value === "string" ? Number(value) : value;
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(n)} ₽`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" }).format(new Date(iso));
}

export function pluralRu(n: number, one: string, few: string, many: string): string {
  const abs = Math.abs(n) % 100;
  const last = abs % 10;
  if (abs > 10 && abs < 20) return many;
  if (last > 1 && last < 5) return few;
  if (last === 1) return one;
  return many;
}

export function monthsLabel(n: number) {
  return `${n} ${pluralRu(n, "месяц", "месяца", "месяцев")}`;
}

export function devicesLabel(n: number) {
  return `${n} ${pluralRu(n, "устройство", "устройства", "устройств")}`;
}

export function formatGbBytes(bytes: number): string {
  const gb = bytes / (1024 ** 3);
  return gb < 10 ? `${gb.toFixed(2)} ГБ` : `${Math.round(gb)} ГБ`;
}
