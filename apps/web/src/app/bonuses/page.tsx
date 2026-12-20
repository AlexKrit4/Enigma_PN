import { Suspense } from "react";
import Bonuses from "@/components/site/Bonuses";
import SiteShell from "@/components/site/SiteShell";

export const metadata = { title: "Бонусы" };

export default function BonusesPage() {
  return (
    <SiteShell>
      <main id="main">
        <Suspense fallback={<div className="loading-state">Загружаем бонусы…</div>}>
          <Bonuses />
        </Suspense>
      </main>
    </SiteShell>
  );
}
