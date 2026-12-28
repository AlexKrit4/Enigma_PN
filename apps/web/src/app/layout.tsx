import type { Metadata } from "next";
import "./globals.css";

const brand = process.env.NEXT_PUBLIC_BRAND_NAME || "Enigma_PN";

const description =
  "VPN для сетей с белыми списками: подключается там, где другие не работают. Безлимитный трафик, 5 устройств, настройка в одно нажатие через Happ.";
const siteUrl = `https://${process.env.NEXT_PUBLIC_DOMAIN || "bigwinzone.ru"}`;

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: `${brand} — VPN, который проходит через белые списки`, template: `%s — ${brand}` },
  description,
  openGraph: {
    type: "website",
    url: siteUrl,
    siteName: brand.replace("_", " / "),
    title: `${brand} — VPN, который проходит через белые списки`,
    description,
    images: [{ url: "/og.png", width: 1200, height: 630, alt: brand.replace("_", " / ") }],
    locale: "ru_RU",
  },
  twitter: {
    card: "summary_large_image",
    title: `${brand} — VPN, который проходит через белые списки`,
    description,
    images: ["/og.png"],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning>
      <body className="min-h-screen antialiased">
        <script
          dangerouslySetInnerHTML={{
            __html: `try{if(localStorage.getItem("enigma-theme")==="dark")document.documentElement.dataset.theme="dark"}catch(e){}`,
          }}
        />
        {children}
      </body>
    </html>
  );
}
