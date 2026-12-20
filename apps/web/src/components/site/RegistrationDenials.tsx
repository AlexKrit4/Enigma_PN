"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { getToken, pluralRu, siteApi, type AdminDenial } from "@/lib/siteApi";

function formatDenialTime(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return `${date.toLocaleDateString("ru-RU", { day: "numeric", month: "short" })} ${date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}`;
}

function errorStatus(error: unknown): number {
  return error instanceof Error && "status" in error
    ? Number((error as { status: number }).status)
    : 0;
}

export default function RegistrationDenials() {
  const router = useRouter();
  const [items, setItems] = useState<AdminDenial[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [denied, setDenied] = useState(false);
  const [busyEmail, setBusyEmail] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const result = await siteApi.adminDenials();
      setItems(result.items);
      setError(null);
    } catch (e) {
      if (errorStatus(e) === 401) {
        router.replace("/login");
      } else if (errorStatus(e) === 403) {
        setDenied(true);
      } else {
        setError(e instanceof Error ? e.message : "Не удалось загрузить отказы.");
      }
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    load();
  }, [load, router]);

  async function allow(email: string) {
    setBusyEmail(email);
    setError(null);
    try {
      await siteApi.adminWhitelistAdd(email);
      setItems((current) => current?.map((item) => (
        item.email === email ? { ...item, whitelisted: true } : item
      )) ?? null);
    } catch (e) {
      if (errorStatus(e) === 401) {
        router.replace("/login");
      } else if (errorStatus(e) === 403) {
        setDenied(true);
      } else {
        setError(e instanceof Error ? e.message : "Не удалось добавить email в вайтлист.");
      }
    } finally {
      setBusyEmail(null);
    }
  }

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

  if (!items) {
    return <div className="loading-state" role="status">{error ?? "Загружаем отказы…"}</div>;
  }

  return (
    <div className="site-container">
      <div className="page-heading dashboard-top">
        <div>
          <div className="site-eyebrow">АДМИН-ПАНЕЛЬ</div>
          <h1>Отказы в регистрации</h1>
        </div>
        <Link href="/panel" className="site-btn site-btn--outline site-btn--small">← В панель</Link>
      </div>
      {error && <div className="site-alert" role="alert">{error}</div>}
      <section className="site-panel">
        {items.length === 0 ? (
          <p className="site-muted denial-empty">Отказов пока нет</p>
        ) : (
          <ul className="registration-denial-list">
            {items.map((item) => (
              <li className="registration-denial-row" key={item.email}>
                <div className="registration-denial-info">
                  <strong className="registration-denial-email">{item.email}</strong>
                  <div className="registration-denial-meta">
                    {formatDenialTime(item.last_at)} · {item.ip ?? "—"}
                    {item.attempts > 1 && ` · ${item.attempts} ${pluralRu(item.attempts, "попытка", "попытки", "попыток")}`}
                  </div>
                  <p className="registration-denial-reason">{item.reason}</p>
                </div>
                <div className="registration-denial-action">
                  {item.registered ? (
                    <span className="admin-badge">зарегистрировался</span>
                  ) : item.whitelisted ? (
                    <span className="admin-badge">в вайтлисте</span>
                  ) : (
                    <button
                      className="admin-chip"
                      type="button"
                      disabled={busyEmail === item.email}
                      onClick={() => allow(item.email)}
                    >
                      {busyEmail === item.email ? "…" : "Разрешить"}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
