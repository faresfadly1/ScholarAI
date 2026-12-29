import type { Metadata, Viewport } from "next";
import { Readex_Pro } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";
// One family for English, Turkish and Arabic. Next.js serves it from our own domain.
const readex = Readex_Pro({
  subsets: ["latin", "latin-ext", "arabic"],
  display: "swap",
  variable: "--font-readex",
  // Only the Latin file is needed on most pages; the others load when their letters appear.
  preload: false,
});
export const metadata: Metadata = {
  title: { default: "ScholarAI", template: "%s | ScholarAI" },
  description:
    "Search scholarships from official sources, check your eligibility against your own documents, and keep track of your deadlines.",
  icons: { icon: "/favicon.svg" },
};
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={readex.variable}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
