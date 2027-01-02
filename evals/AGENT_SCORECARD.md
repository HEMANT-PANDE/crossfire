# Agent Scorecard

## Can the verifier be fooled?

Judge model: `global.amazon.nova-2-lite-v1:0`. 21 hand-labelled claims, plus altered copies of the good ones.

| Kind of claim | Count | Accepted | Rejected |
|---|---|---|---|
| supported | 8 | 8 | 0 |
| altered quote | 8 | 0 | 8 |
| invented source | 8 | 0 | 8 |
| overreach | 5 | 0 | 5 |
| reversed | 6 | 0 | 6 |
| wrong_topic | 2 | 0 | 2 |

**Caught 29 of 29 bad claims. False alarms: 0 of 8 good claims.**

Mistakes:

- none

## Do rebuttals really rebut?

**Caught 4 of 4 rebuttals that only repeat the argument. Accepted 4 of 4 real rebuttals.**

The fake ones are real output from early runs. Every claim in them was true and
correctly quoted, so the first three checks passed them.

## Real runs

| Sample | Verified, first pass | Verified, final | Passes | Time | Tokens in / out | Cost |
|---|---|---|---|---|---|---|
| abetment-quashing | 5/6 | 5/6 | 1 | 78 s | 18,928 / 2,087 | $0.0159 |
| plaint-rejection | 6/6 | 6/6 | 1 | 74 s | 21,719 / 2,632 | $0.0186 |

## Caveats

- The labelled set is small and was written by the same people who wrote the prompts.
  It shows large failures, not small differences.
- Altered quotes and invented sources are caught by plain code, so those rows should
  always be perfect. The judge is only tested by the other rows.
- "Verified" means the passage supports the claim. It does not mean the argument is good.
