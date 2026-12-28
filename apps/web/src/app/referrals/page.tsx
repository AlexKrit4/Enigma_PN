import { Suspense } from "react";
import Referrals from "@/components/site/Referrals";
import SiteShell from "@/components/site/SiteShell";

export const metadata = { title: "Реферальная система" };

export default function ReferralsPage() {
  return (
    <SiteShell>
      <main id="main">
        <Suspense fallback={<div className="loading-state">Загружаем реферальную систему…</div>}>
          <Referrals />
        </Suspense>
      </main>
    </SiteShell>
  );
}
