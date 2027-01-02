"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { getDemo, type Brief, type Case } from "../api";
import { BriefView, ClaimCard, SourceDialog, type OpenCitation } from "../brief";

const DEMO_ID = "plaint-rejection";

const STEPS = [
  ["Upload the case", "You choose a PDF. Crossfire reads it and pulls out the facts and the legal issues."],
  ["Pick your side", "You say who you act for. Everything after this is argued from that side."],
  ["Research", "The Researcher agent searches 60 Supreme Court judgments twice: once for you, once against you."],
  ["Your argument", "The Counsel agent argues your side. Every argument must quote a judgment. Here is one of them."],
  ["Their reply", "The Opposing Counsel agent attacks that same argument, using its own search."],
  ["Checking", "The Verifier agent checks every claim. If too many fail, the agents research and write again."],
  ["The finished brief", "This is what you get. Click any quotation to see it highlighted in the judgment."],
] as const;

const CHECKS = [
  "The cited judgment is one the agents really found.",
  "The quoted words appear in that judgment.",
  "The quoted passage supports the claim.",
  "A reply really opposes the argument, and does not repeat it.",
];

export function Walkthrough() {
  const [data, setData] = useState<{ case: Case; brief: Brief } | null>(null);
  const [error, setError] = useState("");
  const [step, setStep] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const c = new AbortController();
    getDemo(DEMO_ID, c.signal)
      .then((d) => { setData(d); setError(""); })
      .catch((e) => { if (!c.signal.aborted) setError(e.message); });
    return () => c.abort();
  }, []);

  function go(to: number) {
    setStep(to);
    // Keyboard and screen reader users land on the new step, not on a button that moved.
    requestAnimationFrame(() => {
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView({ block: "nearest" });
    });
  }

  const last = step === STEPS.length - 1;
  return (
    <div className="mt-8 grid gap-8 border-t border-line pt-8 lg:grid-cols-[16rem_minmax(0,1fr)] lg:gap-12">
      <ol aria-label="Steps" className="flex flex-wrap gap-1 lg:flex-col">
        {STEPS.map(([name], i) => (
          <li key={name}>
            <button
              onClick={() => go(i)}
              aria-current={i === step ? "step" : undefined}
              aria-label={`Step ${i + 1}: ${name}`}
              className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-muted hover:text-ink aria-[current=step]:bg-ink aria-[current=step]:font-semibold aria-[current=step]:text-page"
            >
              <span className="tabular-nums">{i + 1}</span>
              <span className="hidden lg:inline">{name}</span>
            </button>
          </li>
        ))}
      </ol>

      <div className="min-w-0">
        <h2 ref={heading} tabIndex={-1} className="scroll-mt-4 font-serif text-2xl font-semibold outline-none">
          {step + 1}. {STEPS[step][0]}
        </h2>
        <p className="mt-2 max-w-3xl">{STEPS[step][1]}</p>

        <div className="mt-6 min-h-64">
          {error && <p role="alert" className="rounded-md border border-theirs p-4">{error}</p>}
          {!data && !error && <p className="text-muted">Loading the sample…</p>}
          {data && <StepBody step={step} theCase={data.case} brief={data.brief} />}
        </div>

        <div className="mt-8 flex flex-wrap gap-3 border-t border-line pt-6">
          {step > 0 && <button className="btn-quiet" onClick={() => go(step - 1)}>Back</button>}
          {last
            ? <Link href="/" className="btn-primary">Try your own case</Link>
            : <button className="btn-primary" onClick={() => go(step + 1)}>Next: {STEPS[step + 1][0]}</button>}
        </div>
      </div>
    </div>
  );
}

const BOX = "rounded-lg border border-line bg-surface p-5";

function StepBody({ step, theCase, brief }: { step: number; theCase: Case; brief: Brief }) {
  const [open, setOpen] = useState<OpenCitation | null>(null);
  const argument = brief.arguments[1];
  const reply = brief.rebuttals.find((r) => r.rebuts === argument.arg_id);
  const claims = [...brief.arguments, ...brief.rebuttals];
  const note = (node: string) => brief.trace.find((e) => e.node === node);

  if (step === 0) {
    return (
      <div className={BOX}>
        <p className="text-sm text-muted">{theCase.filename}, {theCase.pages} {theCase.pages === 1 ? "page" : "pages"}</p>
        <h3 className="mt-1 font-serif text-xl font-semibold">{theCase.case_title}</h3>
        <p className="mt-3 max-w-[75ch] whitespace-pre-line">{theCase.case_facts}</p>
        <h4 className="mt-4 font-semibold">Issues</h4>
        <ul className="mt-1 max-w-[75ch] list-disc space-y-1 pl-5">
          {theCase.issues.map((issue) => <li key={issue}>{issue}</li>)}
        </ul>
      </div>
    );
  }
  if (step === 1) {
    return (
      <ul className="grid gap-4 md:grid-cols-2">
        {(["petitioner", "respondent"] as const).map((s) => (
          <li key={s} className={`rounded-lg border bg-surface p-5 ${s === brief.side ? "border-ours ring-1 ring-ours" : "border-line"}`}>
            <span className="font-semibold capitalize">{s}</span>
            {s === brief.side && <span className="text-ours"> (chosen in this run)</span>}
            <span className="mt-1 block text-muted">{theCase[s]}</span>
          </li>
        ))}
      </ul>
    );
  }
  if (step === 2) {
    const titles = [...new Set(Object.values(brief.sources).map((s) => s.title))];
    return (
      <div className="grid gap-4 xl:grid-cols-2">
        <div className={BOX}>
          <h3 className="font-semibold">What it searched for</h3>
          <ul className="mt-2 space-y-3">{note("researcher")?.detail.map((d) => <li key={d}>{d}</li>)}</ul>
        </div>
        <div className={BOX}>
          <h3 className="font-semibold">Judgments used in the brief</h3>
          <ul className="mt-2 space-y-3 font-serif">{titles.map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
      </div>
    );
  }
  if (step === 5) {
    return (
      <div className={BOX}>
        <p className="font-serif text-xl font-semibold text-ours">
          {claims.filter((c) => c.grounded).length} of {claims.length} claims verified
        </p>
        <h3 className="mt-4 font-semibold">What it checks</h3>
        <ol className="mt-1 list-decimal space-y-1 pl-5">{CHECKS.map((c) => <li key={c}>{c}</li>)}</ol>
        <p className="mt-4 text-muted">A claim that fails is never hidden. It stays in the brief, marked Unverified.</p>
      </div>
    );
  }
  if (step === 6) return <BriefView brief={brief} />;

  return (
    <div className={step === 4 ? "grid gap-6 xl:grid-cols-2 xl:gap-10" : ""}>
      <div className="min-w-0">
        <p className="mb-2 font-semibold text-ours">You argue</p>
        <ClaimCard claim={argument} sources={brief.sources} onOpen={setOpen} />
      </div>
      {step === 4 && reply && (
        <div className="min-w-0 border-l-2 border-theirs pl-5">
          <p className="mb-2 font-semibold text-theirs">They will say</p>
          <ClaimCard claim={reply} sources={brief.sources} onOpen={setOpen} />
        </div>
      )}
      <SourceDialog open={open} onClose={() => setOpen(null)} />
    </div>
  );
}
