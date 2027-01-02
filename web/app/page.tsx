"use client";

import Link from "next/link";
import { BriefView, Trace } from "./brief";
import { useCase } from "./case-state";

export default function Home() {
  const {
    demos, theCase, brief, events, busy, error, side, setSide, position, setPosition, startOver, upload, openDemo, build,
  } = useCase();

  return (
    <>
        {error && (
          <p role="alert" className="mb-6 rounded-md border border-theirs p-4">{error}</p>
        )}

        {!theCase && (
          <>
            <div className="grid gap-10 lg:grid-cols-2 lg:items-center lg:gap-16 lg:py-8">
              <div>
                <h1 className="font-serif text-4xl font-semibold leading-tight text-balance xl:text-5xl xl:leading-tight">
                  Hear the other side&rsquo;s argument before the hearing
                </h1>
                <p className="mt-5 max-w-2xl text-lg">
                  Upload a case file. Crossfire argues your side from Supreme Court judgments, argues
                  against you, and checks every quotation against the judgment it came from.
                </p>
                <Link href="/demo" className="btn-quiet mt-6 inline-block">See how it works</Link>
              </div>

              <section aria-labelledby="upload-heading">
                <h2 id="upload-heading" className="text-lg font-semibold">Your case</h2>
                <label
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const file = e.dataTransfer.files[0];
                    if (file && !busy) upload(file);
                  }}
                  className="mt-3 block cursor-pointer rounded-lg border border-dashed border-muted bg-surface px-6 py-12 text-center hover:border-ink has-disabled:cursor-wait has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent"
                >
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    disabled={busy !== null}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = ""; // so picking the same file again still fires
                      if (file) upload(file);
                    }}
                  />
                  <span className="font-semibold">
                    {busy === "reading" ? "Reading your case…" : "Choose a PDF or drop it here"}
                  </span>
                  <span className="mt-1 block text-sm text-muted">
                    {busy === "reading" ? "Scanned pages take longer" : "Scans are fine. Up to 40 pages, 10 MB."}
                  </span>
                </label>
                <p className="mt-3 text-sm text-muted">
                  Do not upload confidential files. The text is sent to outside AI services to be
                  processed. The PDF may be kept in private storage.
                </p>
              </section>
            </div>

              <section aria-labelledby="demo-heading" className="mt-12 border-t border-line pt-8">
                <h2 id="demo-heading" className="text-lg font-semibold">Or open a finished brief</h2>
                <ul className="mt-3 grid gap-4 md:grid-cols-2">
                  {demos?.map((d) => (
                    <li key={d.id}>
                      <button
                        disabled={busy !== null}
                        onClick={() => openDemo(d.id)}
                        className="h-full w-full rounded-lg border border-line bg-surface p-5 text-left hover:border-ink disabled:opacity-60"
                      >
                        <span className="font-serif font-semibold">{d.title}</span>
                        <span className="mt-1 block text-sm text-muted">{d.summary}</span>
                      </button>
                    </li>
                  ))}
                  {demos === null && <li className="text-muted">Loading samples…</li>}
                  {demos?.length === 0 && <li className="text-muted">No samples available.</li>}
                </ul>
                <p className="mt-3 text-sm text-muted">The parties are invented. The judgments are real.</p>
              </section>
          </>
        )}

        {theCase && (
          <section aria-labelledby="case-heading" className="mb-10">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <h1 id="case-heading" className="min-w-0 flex-1 basis-72 font-serif text-3xl font-semibold text-balance">
                {theCase.case_title || theCase.filename}
              </h1>
              <button className="btn-quiet" onClick={startOver}>New case</button>
            </div>
            <p className="mt-1 text-muted">
              {[theCase.court, `${theCase.pages} ${theCase.pages === 1 ? "page" : "pages"}`,
                theCase.ocr_pages ? `${theCase.ocr_pages} read by OCR` : ""].filter(Boolean).join(" · ")}
            </p>
            <details className="mt-4" open={!brief}>
              <summary className="cursor-pointer font-semibold">Facts and issues</summary>
              <p className="mt-3 max-w-3xl whitespace-pre-line">{theCase.case_facts}</p>
              <ul className="mt-3 max-w-3xl list-disc space-y-1 pl-5">
                {theCase.issues.map((issue, i) => <li key={i}>{issue}</li>)}
              </ul>
            </details>
          </section>
        )}

        {theCase && !brief && !busy && (
          <form
            className="max-w-3xl space-y-6 border-t border-line pt-6"
            onSubmit={(e) => { e.preventDefault(); build(); }}
          >
            <fieldset>
              <legend className="font-semibold">Who do you act for?</legend>
              <div className="mt-2 flex flex-wrap gap-3">
                {(["petitioner", "respondent"] as const).map((s) => (
                  <label key={s} className="cursor-pointer rounded-md border border-line bg-surface px-4 py-3 has-checked:border-ours has-checked:ring-1 has-checked:ring-ours has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent">
                    <input type="radio" name="side" className="mr-2 accent-ours" checked={side === s} onChange={() => setSide(s)} />
                    <span className="capitalize">{s}</span>
                    {theCase[s] && <span className="block text-sm text-muted">{theCase[s]}</span>}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="block">
              <span className="font-semibold">What do you want to argue?</span>{" "}
              <span className="text-muted">(optional)</span>
              <textarea
                value={position}
                onChange={(e) => setPosition(e.target.value)}
                maxLength={500}
                rows={3}
                className="mt-2 block w-full rounded-md border border-muted bg-surface p-3"
              />
            </label>
            <button className="btn-primary">Build the brief</button>
          </form>
        )}

        {(busy === "queued" || busy === "running") && (
          <section aria-live="polite" className="max-w-3xl border-t border-line pt-6">
            <h2 className="font-serif text-2xl font-semibold">
              {busy === "queued" ? "Waiting for another brief to finish" : "Building your brief"}
            </h2>
            <p className="mb-5 mt-1 text-muted">This usually takes one to three minutes. Keep this page open.</p>
            <Trace events={events} />
            <p className="mt-3 animate-pulse text-muted motion-reduce:animate-none">Working…</p>
          </section>
        )}

        {brief && <BriefView brief={brief} />}
    </>
  );
}
