import { Suspense } from "react";
import RegistrationDenials from "@/components/site/RegistrationDenials";
import SiteShell from "@/components/site/SiteShell";

export const metadata = { title: "Отказы в регистрации", robots: { index: false, follow: false } };

export default function RegistrationDenialsPage() {
  return (
    <SiteShell>
      <main id="main">
        <Suspense fallback={<div className="loading-state">Загружаем отказы…</div>}>
          <RegistrationDenials />
        </Suspense>
      </main>
    </SiteShell>
  );
}
