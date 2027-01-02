"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  buildBrief, getDemo, ingest, listDemos,
  type Brief, type Case, type Demo, type Side, type TraceEvent,
} from "./api";

type Busy = null | "reading" | "loading" | "queued" | "running";

/**
 * The case being worked on. It lives in the layout, not the home page, because
 * Next.js discards a page after a few navigations and a running brief would go with it.
 */
function useCaseState() {
  const [demos, setDemos] = useState<Demo[] | null>(null);
  const [theCase, setCase] = useState<Case | null>(null);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState("");
  const [side, setSide] = useState<Side>("petitioner");
  const [position, setPosition] = useState("");
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    const c = new AbortController();
    listDemos(c.signal).then(setDemos).catch((e) => {
      if (!c.signal.aborted) { setDemos([]); setError(e.message); }
    });
    return () => { c.abort(); abort.current?.abort(); };
  }, []);

  /** Every action shares this: cancel the last one, show progress, catch errors once. */
  async function act(kind: Busy, work: (signal: AbortSignal) => Promise<void>) {
    abort.current?.abort();
    const c = (abort.current = new AbortController());
    setError("");
    setBusy(kind);
    try {
      await work(c.signal);
    } catch (e) {
      if (!c.signal.aborted) setError((e as Error).message);
    } finally {
      if (abort.current === c) setBusy(null);
    }
  }

  function startOver() {
    abort.current?.abort();
    abort.current = null;
    setCase(null); setBrief(null); setEvents([]); setBusy(null);
    setError(""); setPosition(""); setSide("petitioner");
    window.scrollTo(0, 0);
  }

  const upload = (file: File) =>
    act("reading", async (signal) => {
      const result = await ingest(file, signal);
      if (!signal.aborted) setCase(result);
    });

  const openDemo = (id: string) =>
    act("loading", async (signal) => {
      const demo = await getDemo(id, signal);
      if (signal.aborted) return;
      setCase(demo.case);
      setBrief(demo.brief);
      window.scrollTo(0, 0);
    });

  const build = () =>
    act("queued", async (signal) => {
      setEvents([]);
      const result = await buildBrief(
        { case_id: theCase!.case_id!, side, position },
        signal,
        (job) => {
          setEvents(job.events);
          if (job.status === "queued" || job.status === "running") setBusy(job.status);
        },
      );
      if (!signal.aborted) setBrief(result);
    });

  return {
    demos, theCase, brief, events, busy, error, side, setSide, position, setPosition, startOver, upload, openDemo, build,
  };
}

const CaseContext = createContext<ReturnType<typeof useCaseState> | null>(null);

export function CaseProvider({ children }: { children: React.ReactNode }) {
  return <CaseContext value={useCaseState()}>{children}</CaseContext>;
}

export const useCase = () => useContext(CaseContext)!;
