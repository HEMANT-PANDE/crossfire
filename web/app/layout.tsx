import type { Metadata } from "next";
import { Public_Sans, Source_Serif_4 } from "next/font/google";
import { CaseProvider } from "./case-state";
import { Header } from "./header";
import "./globals.css";

const sans = Public_Sans({ variable: "--font-public-sans", subsets: ["latin"] });
const serif = Source_Serif_4({ variable: "--font-source-serif", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "Crossfire", template: "%s | Crossfire" },
  description: "Argues your case, argues against it, and checks every quotation.",
};

// Runs before the first paint, so a saved dark theme never flashes white.
const setTheme = `(function(){var t;try{t=localStorage.getItem("theme")}catch(e){}
document.documentElement.dataset.theme=t==="light"||t==="dark"?t:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"})()`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable} antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: setTheme }} />
      </head>
      <body className="flex min-h-dvh flex-col">
        <Header />
        <main className="shell flex-1 py-8 lg:py-10"><CaseProvider>{children}</CaseProvider></main>
        <footer className="border-t border-line">
          <p className="shell py-5 text-sm text-muted">
            Crossfire is a research aid, not legal advice. Read the full judgment before you cite it.
          </p>
        </footer>
      </body>
    </html>
  );
}
