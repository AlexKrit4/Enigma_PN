import Link from "next/link";
import SiteShell from "@/components/site/SiteShell";
import SetupGuide from "@/components/site/SetupGuide";

export const metadata = { title: "Как подключить" };

export default function SetupPage() {
  return (
    <SiteShell>
      <main id="main" className="site-container">
        <div className="page-heading">
          <div className="site-eyebrow">ИНСТРУКЦИЯ ПО ПОДКЛЮЧЕНИЮ</div>
          <h1>Пара шагов — и вы в сети.</h1>
          <p>Подключение работает через бесплатное приложение Happ. Выберите своё устройство и следуйте инструкции. Подписка — в <Link href="/cabinet" className="site-link">личном кабинете</Link>.</p>
        </div>
        <div className="guide-grid">
          <SetupGuide />
          <aside className="guide-sidebar">
            <section className="site-panel subscription-panel">
              <h2>Какой сервер выбрать?</h2>
              <div className="server-choice"><strong>01 / Обход (Финляндия)</strong><p>Основное подключение. Начните с него.</p></div>
              <div className="server-choice"><strong>02 / Обход (Германия)</strong><p>Если Финляндия не подключается или работает медленно.</p></div>
              <div className="server-choice"><strong>03 / Обход (Польша)</strong><p>Запасной вариант.</p></div>
              <div className="server-choice"><strong>04 / YouTube без рекламы</strong><p>Только для YouTube: без рекламы. Другие сайты через него не открываются.</p></div>
            </section>
            <section className="site-panel">
              <h2>Не подключается?</h2>
              <ul className="troubleshoot-list">
                <li>Обновите подписку в Happ: потяните список вниз или нажмите «Обновить».</li>
                <li>Выберите другую страну: например, вместо «Обход (Финляндия)» — «Обход (Германия)».</li>
                <li>Проверьте лимит устройств в кабинете — лишние можно отключить.</li>
                <li>Напишите в поддержку — ссылка внизу страницы. Поможем.</li>
              </ul>
            </section>
          </aside>
        </div>
      </main>
    </SiteShell>
  );
}
