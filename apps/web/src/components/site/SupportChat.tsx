"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChatCircleDots, PaperPlaneRight, X } from "@phosphor-icons/react";
import { getToken, siteApi, type SupportMsg } from "@/lib/siteApi";

function fmtTime(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date();
  const sameDay = d.toDateString() === today.toDateString();
  return sameDay
    ? d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("ru-RU", { day: "numeric", month: "short" }) +
        " " +
        d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}

export default function SupportChat() {
  const [authed, setAuthed] = useState(false);
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<SupportMsg[]>([]);
  const [unread, setUnread] = useState(0);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const check = () => setAuthed(Boolean(getToken()));
    check();
    window.addEventListener("enigma-auth", check);
    window.addEventListener("storage", check);
    return () => {
      window.removeEventListener("enigma-auth", check);
      window.removeEventListener("storage", check);
    };
  }, []);

  useEffect(() => {
    const openChat = () => setOpen(true);
    window.addEventListener("enigma-open-chat", openChat);
    return () => window.removeEventListener("enigma-open-chat", openChat);
  }, []);

  const scrollDown = useCallback(() => {
    requestAnimationFrame(() => {
      listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
    });
  }, []);

  const loadThread = useCallback(async () => {
    try {
      const t = await siteApi.supportThread();
      setMessages(t.messages);
      setUnread(0);
      setError(null);
    } catch {
      /* тихо — не мешаем странице */
    }
  }, []);

  // Поллинг: открыто — вся переписка, закрыто — только счётчик
  useEffect(() => {
    if (!authed) return;
    let alive = true;
    const tick = async () => {
      if (!alive) return;
      try {
        if (open) await loadThread();
        else {
          const u = await siteApi.supportUnread();
          setUnread(u.unread);
        }
      } catch {
        /* тихо */
      }
    };
    tick();
    const id = setInterval(tick, open ? 4000 : 12000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [authed, open, loadThread]);

  useEffect(() => {
    if (open) scrollDown();
  }, [open, messages.length, scrollDown]);

  async function send() {
    const value = text.trim();
    if (!value || busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await siteApi.supportSend(value);
      setMessages((m) => [...m, r.message]);
      setText("");
      scrollDown();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось отправить сообщение.");
    } finally {
      setBusy(false);
    }
  }

  if (!authed) return null;

  return (
    <div className={`support-chat${open ? " is-open" : ""}`}>
      {open && (
        <section className="chat-panel" aria-label="Чат поддержки">
          <header className="chat-head">
            <div>
              <strong>Поддержка</strong>
              <small>Отвечаем лично, обычно быстро</small>
            </div>
            <button
              type="button"
              className="chat-close"
              onClick={() => setOpen(false)}
              aria-label="Закрыть чат"
            >
              <X size={18} aria-hidden />
            </button>
          </header>
          <div className="chat-messages" ref={listRef}>
            {messages.length === 0 ? (
              <p className="chat-empty">
                Напишите — поможем с подключением, оплатой и любыми вопросами.
              </p>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={`chat-msg chat-msg--${m.sender === "admin" ? "admin" : "user"}`}>
                  <div className="chat-bubble">{m.text}</div>
                  <small>{fmtTime(m.created_at)}</small>
                </div>
              ))
            )}
          </div>
          {error && <div className="chat-error" role="alert">{error}</div>}
          <footer className="chat-input-row">
            <input
              type="text"
              value={text}
              maxLength={2000}
              placeholder="Ваше сообщение…"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <button
              type="button"
              className="chat-send"
              onClick={send}
              disabled={busy || !text.trim()}
              aria-label="Отправить"
            >
              <PaperPlaneRight size={18} aria-hidden />
            </button>
          </footer>
        </section>
      )}
      <button
        type="button"
        className="chat-fab"
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? "Свернуть чат поддержки" : "Открыть чат поддержки"}
      >
        <ChatCircleDots size={24} aria-hidden />
        {unread > 0 && <span className="chat-badge">{unread}</span>}
      </button>
    </div>
  );
}
