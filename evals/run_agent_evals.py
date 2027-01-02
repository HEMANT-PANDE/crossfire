"""Measure the agents, and write evals/AGENT_SCORECARD.md.

1. CAN THE VERIFIER BE FOOLED? Runs it on hand-labelled claims (verifier_set.py), plus
   the same claims with an altered quote and with an invented source. Two numbers
   matter, and each is useless without the other:
     caught      - bad claims it rejected. Rejecting everything scores 100%.
     false alarm - good claims it rejected. Accepting everything scores 0%.

2. WHAT DID REAL RUNS DO? Reads the saved sample briefs: grounding before and after
   the retry loop, time, tokens, cost.

WHAT NEITHER PART SHOWS: whether the arguments are good lawyering. A claim can be true,
correctly quoted, and useless. Only a lawyer can score that.

Run:  python evals/run_agent_evals.py
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.verifier_set import CASES, REBUTTALS  # noqa: E402
from src.config import settings  # noqa: E402
from src.retrieval.hybrid import _corpus  # noqa: E402
from src.verifier.grounding import locate, opposition, verify  # noqa: E402

OUT = Path("evals/AGENT_SCORECARD.md")
BATCH = 6  # about what a real pass sends


def build() -> tuple[list[dict], dict[str, str], list[dict]]:
    chunks = _corpus().chunks
    claims, kinds = [], {}

    def add(kind, chunk_id, quote, claim):
        arg_id = f"T{len(claims) + 1}"
        kinds[arg_id] = kind
        claims.append({"arg_id": arg_id, "claim": claim, "reasoning": "", "rebuts": "",
                       "citations": [{"chunk_id": chunk_id, "quote": quote}]})

    for kind, quote, claim in CASES:
        chunk = next((c for c in chunks if locate(quote, c["text"])), None)
        if not chunk:
            raise SystemExit(f"Quote not found in the corpus any more: {quote[:60]}")
        add(kind, chunk["chunk_id"], quote, claim)
        if kind == "supported":
            words = quote.split()
            words[len(words) // 2] = "never"
            add("altered quote", chunk["chunk_id"], " ".join(words), claim)
            add("invented source", "", quote, claim)
    return claims, kinds, chunks


def verifier_section() -> list[str]:
    claims, kinds, chunks = build()
    # Mix good and bad within each batch, as real passes do. Same order every run.
    claims.sort(key=lambda c: int(c["arg_id"][1:]) * 7 % 37)
    verdicts = {}
    for i in range(0, len(claims), BATCH):
        for v in verify(claims[i:i + BATCH], chunks):
            verdicts[v["arg_id"]] = v

    lines = ["| Kind of claim | Count | Accepted | Rejected |", "|---|---|---|---|"]
    for kind in dict.fromkeys(kinds.values()):
        ids = [i for i, k in kinds.items() if k == kind]
        ok = sum(verdicts[i]["grounded"] for i in ids)
        lines.append(f"| {kind} | {len(ids)} | {ok} | {len(ids) - ok} |")

    bad = [i for i, k in kinds.items() if k != "supported"]
    good = [i for i, k in kinds.items() if k == "supported"]
    caught = sum(not verdicts[i]["grounded"] for i in bad)
    alarms = sum(not verdicts[i]["grounded"] for i in good)
    lines += ["", f"**Caught {caught} of {len(bad)} bad claims. "
                  f"False alarms: {alarms} of {len(good)} good claims.**"]

    text = {c["arg_id"]: c["claim"] for c in claims}
    wrong = [i for i in bad if verdicts[i]["grounded"]] + [i for i in good if not verdicts[i]["grounded"]]
    lines += ["", "Mistakes:", ""]
    lines += [f"- {kinds[i]}: \"{text[i]}\" ({verdicts[i]['reason']})" for i in wrong] or ["- none"]
    return lines


def opposition_section() -> list[str]:
    items = [{"arg_id": f"T{i}", "rebuts": f"X{i}", "claim": r, "reasoning": ""}
             for i, (_, _, r) in enumerate(REBUTTALS)]
    checks = opposition(items, {f"X{i}": a for i, (_, a, _) in enumerate(REBUTTALS)})
    right = [checks.get(f"T{i}", (None, ""))[0] == want for i, (want, _, _) in enumerate(REBUTTALS)]
    fake = [ok for ok, (want, _, _) in zip(right, REBUTTALS) if not want]
    real = [ok for ok, (want, _, _) in zip(right, REBUTTALS) if want]
    return [f"**Caught {sum(fake)} of {len(fake)} rebuttals that only repeat the argument. "
            f"Accepted {sum(real)} of {len(real)} real rebuttals.**", "",
            "The fake ones are real output from early runs. Every claim in them was true and",
            "correctly quoted, so the first three checks passed them."]


def runs_section() -> list[str]:
    lines = ["| Sample | Verified, first pass | Verified, final | Passes | Time | Tokens in / out | Cost |",
             "|---|---|---|---|---|---|---|"]
    for path in sorted(Path("demo").glob("*.json")):
        brief = json.loads(path.read_text(encoding="utf-8"))["brief"]
        checks = [re.match(r"(\d+) of (\d+)", e["note"]) for e in brief["trace"] if e["node"] == "verifier"]
        first, last = checks[0], checks[-1]
        total = {k: sum(e[k] for e in brief["trace"]) for k in ("ms", "tokens_in", "tokens_out")}
        lines.append(
            f"| {path.stem} | {first[1]}/{first[2]} | {last[1]}/{last[2]} | {brief['passes']} | "
            f"{total['ms'] / 1000:.0f} s | {total['tokens_in']:,} / {total['tokens_out']:,} | ${brief['cost_usd']:.4f} |")
    return lines


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    model = settings.bedrock_second_model  # the checker
    report = "\n".join([
        "# Agent Scorecard", "",
        "## Can the verifier be fooled?", "",
        f"Judge model: `{model}`. {len(CASES)} hand-labelled claims, plus altered copies of the good ones.", "",
        *verifier_section(), "",
        "## Do rebuttals really rebut?", "", *opposition_section(), "",
        "## Real runs", "", *runs_section(), "",
        "## Caveats", "",
        "- The labelled set is small and was written by the same people who wrote the prompts.",
        "  It shows large failures, not small differences.",
        "- Altered quotes and invented sources are caught by plain code, so those rows should",
        "  always be perfect. The judge is only tested by the other rows.",
        "- \"Verified\" means the passage supports the claim. It does not mean the argument is good.",
    ]) + "\n"
    OUT.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
