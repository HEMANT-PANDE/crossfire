// Types mirror to_brief() in src/agents/graph.py and the routes in src/api/main.py.

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Side = "petitioner" | "respondent";

export type Case = {
  case_id?: string; // absent on sample cases, which are already finished
  filename: string;
  pages: number;
  ocr_pages: number;
  case_title: string;
  court: string;
  petitioner: string;
  respondent: string;
  case_facts: string;
  issues: string[];
};

export type Citation = { chunk_id: string; quote: string; span: [number, number] | null };

export type Claim = {
  arg_id: string;
  claim: string;
  reasoning: string;
  citations: Citation[];
  rebuts: string;
  grounded: boolean;
  reason: string;
};

export type TraceEvent = { node: string; pass: number; ms: number; note: string; detail: string[] };
export type Source = { title: string; text: string };

export type Brief = {
  side: Side;
  position: string;
  arguments: Claim[];
  rebuttals: Claim[];
  unresolved: { arg_id: string; claim: string; reason: string }[];
  sources: Record<string, Source>;
  grounding_rate: number;
  passes: number;
  cost_usd: number;
  trace: TraceEvent[];
};

export type Demo = { id: string; title: string; summary: string };

type Job<T> = {
  status: "queued" | "running" | "done" | "failed";
  events: TraceEvent[];
  result: T | null;
  error: string | null;
};

const OFFLINE = "Cannot reach the Crossfire server. Check that it is running, then try again.";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API + path, init);
  } catch (e) {
    if (init?.signal?.aborted) throw e;
    throw new Error(OFFLINE);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    // FastAPI sends a string for our own errors and a list for validation errors.
    throw new Error(typeof body?.detail === "string" ? body.detail : "The server refused this request.");
  }
  return body as T;
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Start a job, then poll until it ends. One dropped poll should not lose a two-minute run. */
async function runJob<T>(
  path: string,
  init: RequestInit,
  signal: AbortSignal,
  onUpdate?: (job: Job<T>) => void,
): Promise<T> {
  const { job_id } = await request<{ job_id: string }>(path, { ...init, method: "POST", signal });
  let misses = 0;
  for (;;) {
    await wait(1200);
    signal.throwIfAborted();
    let job: Job<T>;
    try {
      job = await request<Job<T>>(`/jobs/${job_id}`, { signal });
      misses = 0;
    } catch (e) {
      if (signal.aborted || (e as Error).message !== OFFLINE || ++misses >= 5) throw e;
      continue;
    }
    onUpdate?.(job);
    if (job.status === "failed") throw new Error(job.error ?? "The job failed.");
    if (job.status === "done") return job.result as T;
  }
}

export function ingest(file: File, signal: AbortSignal) {
  const body = new FormData();
  body.append("file", file);
  return runJob<Case>("/ingest", { body }, signal);
}

export function buildBrief(
  input: { case_id: string; side: Side; position: string },
  signal: AbortSignal,
  onUpdate: (job: Job<Brief>) => void,
) {
  return runJob<Brief>(
    "/brief",
    { body: JSON.stringify(input), headers: { "Content-Type": "application/json" } },
    signal,
    onUpdate,
  );
}

export const listDemos = (signal: AbortSignal) => request<Demo[]>("/demo", { signal });
export const getDemo = (id: string, signal: AbortSignal) =>
  request<{ case: Case; brief: Brief }>(`/demo/${id}`, { signal });
