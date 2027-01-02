import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "About us", description: "Why Crossfire exists, how it works, and what it cannot do." };

const AGENTS = [
  ["Researcher", "Searches the judgments for passages that help you and passages that hurt you."],
  ["Counsel", "Writes your arguments, each with a quotation from a judgment."],
  ["Opposing Counsel", "Writes the reply the other side could make to each argument."],
  ["Verifier", "Checks every claim and quotation, and sends weak work back."],
];

const LIMITS = [
  "The library holds 60 Supreme Court judgments from 2025. Many topics are not covered.",
  "The checker tests quotations and claims. It does not check every fact in the reasoning.",
  "It can reject a real quotation when the judgment's page layout breaks up the sentence.",
  "Your file's text goes to outside AI services, so do not upload confidential papers.",
];

export default function AboutPage() {
  return (
    <>
      <h1 className="max-w-4xl font-serif text-4xl font-semibold text-balance">
        We built Crossfire to argue back
      </h1>
      <div className="mt-4 max-w-3xl space-y-4 text-lg">
        <p>
          Most AI tools agree with you. That is risky before a hearing, because the other side will
          not. Crossfire writes your argument, then attacks it, so you meet the hard questions early.
        </p>
        <p>
          AI tools also invent judgments and quotations. Crossfire checks each quotation against the
          judgment it came from, and marks anything it cannot confirm.
        </p>
      </div>

      <section className="mt-12 border-t border-line pt-8">
        <h2 className="font-serif text-2xl font-semibold">Four agents, one brief</h2>
        <ol className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {AGENTS.map(([name, text], i) => (
            <li key={name} className="rounded-lg border border-line bg-surface p-5">
              <h3 className="font-semibold">{i + 1}. {name}</h3>
              <p className="mt-1">{text}</p>
            </li>
          ))}
        </ol>
        <Link href="/demo" className="btn-primary mt-6">See them work on a case</Link>
      </section>

      <div className="mt-12 grid gap-10 border-t border-line pt-8 lg:grid-cols-2 lg:gap-16">
        <section>
          <h2 className="font-serif text-2xl font-semibold">What it cannot do</h2>
          <ul className="mt-4 list-disc space-y-2 pl-5">{LIMITS.map((l) => <li key={l}>{l}</li>)}</ul>
        </section>
        <section>
          <h2 className="font-serif text-2xl font-semibold">Who it is for</h2>
          <p className="mt-4">
            Advocates and law students preparing for a hearing or a moot. It is a starting point for
            your own reading, not a replacement for it.
          </p>
          <p className="mt-4">
            Crossfire is an independent project, and the code is public{" "}
            <a className="text-accent underline underline-offset-2" href="https://github.com/HEMANT-PANDE/crossfire">on GitHub</a>.
          </p>
        </section>
      </div>
    </>
  );
}
