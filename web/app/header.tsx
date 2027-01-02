"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [["/", "Home"], ["/demo", "Demo"], ["/about", "About us"], ["/contact", "Contact us"]];

function toggleTheme() {
  const root = document.documentElement;
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try {
    localStorage.setItem("theme", next);
  } catch {
    // Storage can be blocked. The theme still changes for this visit.
  }
}

export function Header() {
  const path = usePathname();
  return (
    <header className="border-b border-line bg-surface">
      <div className="shell flex flex-wrap items-center gap-x-8 gap-y-2 py-3">
        <Link href="/" className="font-serif text-xl font-semibold">Crossfire</Link>
        <nav aria-label="Main" className="order-last -mx-2 flex w-full flex-wrap sm:order-none sm:mx-0 sm:w-auto sm:gap-2">
          {LINKS.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className="rounded-md px-2 py-2 text-muted underline-offset-8 hover:text-ink aria-[current=page]:font-semibold aria-[current=page]:text-ink aria-[current=page]:underline sm:px-3"
            >
              {label}
            </Link>
          ))}
        </nav>
        {/* CSS picks the label, so the server and the browser render the same HTML. */}
        <button onClick={toggleTheme} className="btn-quiet ml-auto">
          <span className="dark:hidden">Dark mode</span>
          <span className="hidden dark:inline">Light mode</span>
        </button>
      </div>
    </header>
  );
}
