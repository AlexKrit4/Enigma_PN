import { Suspense } from "react";
import Vip from "@/components/site/Vip";
import SiteShell from "@/components/site/SiteShell";

export const metadata = { title: "VIP-уровни" };

export default function VipPage() {
  return (
    <SiteShell>
      <main id="main">
        <Suspense fallback={<div className="loading-state">Загружаем VIP-уровни…</div>}>
          <Vip />
        </Suspense>
      </main>
    </SiteShell>
  );
}
