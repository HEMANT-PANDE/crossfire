"use client";

import { useEffect, useRef, useState } from "react";
import type { Brief, Citation, Claim, Source, TraceEvent } from "./api";

const NODE_NAMES: Record<string, string> = {
  researcher: "Researcher",
  counsel: "Counsel",
  opposing_counsel: "Opposing counsel",
  verifier: "Verifier",
  finalize: "Result",
};

export function Trace({ events }: { events: TraceEvent[] }) {
  return (
    <ol className="space-y-3">
      {events.map((e, i) => (
        <li key={i} className="grid gap-x-4 sm:grid-cols-[10rem_1fr]">
          <span className="font-semibold">
            {NODE_NAMES[e.node] ?? e.node}
            {e.pass > 1 && <span className="font-normal text-muted"> (pass {e.pass})</span>}
          </span>
          <div className="min-w-0">
            {e.note} <span className="text-muted tabular-nums">{(e.ms / 1000).toFixed(1)}s</span>
            {e.detail.map((d, j) => (
              <p key={j} className="mt-1 text-sm text-muted">{d}</p>
            ))}
          </div>
        </li>
      ))}
    </ol>
  );
}

export type OpenCitation = { citation: Citation; source: Source };

export function SourceDialog({ open, onClose }: { open: OpenCitation | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const mark = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open) return;
    ref.current?.showModal();
    mark.current?.scrollIntoView({ block: "center" });
  }, [open]);

  if (!open) return null;
  const { citation, source } = open;
  // Python counts code points, JavaScript counts UTF-16 units. Array.from keeps
  // the highlight in the right place if the text has characters outside the BMP.
  const chars = Array.from(source.text);
  const [start, end] = citation.span ?? [0, 0];

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current?.close()}
      aria-labelledby="source-title"
      className="m-auto w-[min(46rem,calc(100vw-2rem))] max-h-[85dvh] overflow-hidden rounded-lg border border-line bg-surface text-ink backdrop:bg-black/50"
    >
      <div className="flex max-h-[85dvh] flex-col">
        <header className="flex items-start justify-between gap-4 border-b border-line p-5">
          <div>
            <h2 id="source-title" className="font-serif text-lg font-semibold">{source.title}</h2>
            <p className="mt-1 text-sm text-muted">
              {citation.span
                ? "The highlighted words were matched against the judgment."
                : "The quoted words were not found in this passage."}
            </p>
          </div>
          <button onClick={() => ref.current?.close()} className="btn-quiet shrink-0">Close</button>
        </header>
        <div tabIndex={0} className="overflow-y-auto whitespace-pre-line p-5 font-serif leading-relaxed">
          {chars.slice(0, start).join("")}
          {citation.span && <mark ref={mark}>{chars.slice(start, end).join("")}</mark>}
          {chars.slice(end).join("")}
        </div>
      </div>
    </dialog>
  );
}

export function ClaimCard({
  claim, sources, onOpen,
}: { claim: Claim; sources: Brief["sources"]; onOpen: (c: OpenCitation) => void }) {
  return (
    <div className={claim.grounded ? "" : "rounded-md border border-dashed border-warn bg-warn-soft p-4"}>
      {!claim.grounded && (
        <p className="mb-2 text-sm text-warn">
          <strong>Unverified.</strong> {claim.reason}
        </p>
      )}
      <h3 className="font-serif text-lg font-semibold leading-snug">{claim.claim}</h3>
      <p className="mt-2 max-w-[75ch]">{claim.reasoning}</p>
      <ul className="mt-3 space-y-2">
        {claim.citations.map((c, i) => {
          const source = sources[c.chunk_id];
          return (
            <li key={i}>
              {source ? (
                <button
                  onClick={() => onOpen({ citation: c, source })}
                  className="w-full rounded-md border border-line bg-surface p-3 text-left text-sm hover:border-ink"
                >
                  <span className="font-serif">&ldquo;{c.quote}&rdquo;</span>
                  <span className="mt-1 block text-accent underline underline-offset-2">{source.title}</span>
                </button>
              ) : (
                <p className="rounded-md border border-line p-3 text-sm">
                  <span className="font-serif">&ldquo;{c.quote}&rdquo;</span>
                  <span className="mt-1 block text-warn">No such source in the library</span>
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function BriefView({ brief }: { brief: Brief }) {
  const [open, setOpen] = useState<OpenCitation | null>(null);
  const claims = [...brief.arguments, ...brief.rebuttals];
  const verified = claims.filter((c) => c.grounded).length;

  return (
    <section aria-labelledby="brief-heading">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="brief-heading" className="font-serif text-2xl font-semibold">
          Brief for the {brief.side}
        </h2>
        <p className="tabular-nums text-muted">
          {verified} of {claims.length} claims verified
          {brief.passes > 1 && `, after ${brief.passes} passes`}
        </p>
      </div>

      {brief.arguments.length === 0 && (
        <p className="mt-6">
          The library has no judgment that supports an argument here. It holds 60 Supreme Court
          judgments from 2025, so many topics are not covered.
        </p>
      )}

      {brief.arguments.map((a, i) => {
        const replies = brief.rebuttals.filter((r) => r.rebuts === a.arg_id);
        return (
          <article key={a.arg_id} className="mt-8 grid gap-6 border-t border-line pt-6 md:grid-cols-2 md:gap-10">
            <div className="min-w-0">
              <p className="mb-2 font-semibold text-ours">Argument {i + 1}</p>
              <ClaimCard claim={a} sources={brief.sources} onOpen={setOpen} />
            </div>
            <div className="min-w-0 border-l-2 border-theirs pl-5 md:pl-6">
              <p className="mb-2 font-semibold text-theirs">They will say</p>
              {replies.map((r) => (
                <ClaimCard key={r.arg_id} claim={r} sources={brief.sources} onOpen={setOpen} />
              ))}
              {replies.length === 0 && (
                <p className="text-muted">No judgment in the library answers this argument. Expect one they find elsewhere.</p>
              )}
            </div>
          </article>
        );
      })}

      {brief.unresolved.length > 0 && (
        <section className="mt-10 rounded-md border border-dashed border-warn bg-warn-soft p-5">
          <h2 className="font-serif text-xl font-semibold">Check these yourself</h2>
          <p className="mt-1">Crossfire could not verify these claims. Do not rely on them in court.</p>
          <ul className="mt-3 list-disc space-y-2 pl-5">
            {brief.unresolved.map((u) => (
              <li key={u.arg_id}>{u.claim} <span className="text-warn">{u.reason}</span></li>
            ))}
          </ul>
        </section>
      )}

      <details className="mt-10 border-t border-line pt-6">
        <summary className="cursor-pointer font-semibold">How the agents worked</summary>
        <div className="mt-4"><Trace events={brief.trace} /></div>
        <p className="mt-4 text-sm text-muted">AI cost of this brief: ${brief.cost_usd.toFixed(4)}</p>
      </details>

      <SourceDialog open={open} onClose={() => setOpen(null)} />
    </section>
  );
}
