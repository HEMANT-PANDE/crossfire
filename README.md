# Crossfire

Upload a case PDF. Four AI agents research it in real Supreme Court judgments, argue your side,
argue against you, and check every quotation against the judgment it came from. Anything that
cannot be verified is shown as unverified, never hidden.

![Architecture](docs/architecture.png)

Researcher → Counsel → Opposing Counsel → Verifier. If fewer than 80% of claims pass, the
Verifier sends the work back to the Researcher, up to twice. Design and trade-offs:
[docs/DESIGN.md](docs/DESIGN.md).

## Run it

Needs Python 3.11, Node 22, Docker, Tesseract, and an Amazon Bedrock API key.

```bash
cp .env.example .env                 # then fill in AWS_BEARER_TOKEN_BEDROCK
pip install -r requirements.txt
docker run -d --name qdrant -p 6333:6333 -v "$PWD/qdrant_storage:/qdrant/storage" qdrant/qdrant
python scripts/index_corpus.py       # loads the judgments into Qdrant
python scratch_check.py              # checks every service

python -m uvicorn src.api.main:app --port 8000
cd web && npm install && npm run dev # http://localhost:3000
```

The finished samples open without spending anything.

## Test and measure

```bash
python -m pytest                     # no network, no cost
python evals/run_agent_evals.py      # can the checker be fooled? a few cents at most
python scripts/build_demo.py         # rebuild the samples, about $0.03 each
```

Results: [retrieval](evals/SCORECARD.md), [agents](evals/AGENT_SCORECARD.md).

## Uploaded files

With `S3_BUCKET` set, each PDF is saved to that private bucket under a random name. Without it,
nothing is kept. The IAM key needs only this:

```json
{"Version": "2012-10-17", "Statement": [{
  "Effect": "Allow", "Action": "s3:PutObject",
  "Resource": "arn:aws:s3:::YOUR-BUCKET/uploads/*"}]}
```

## Deploy

- **Vectors:** create a Qdrant Cloud cluster, set `QDRANT_URL` and `QDRANT_API_KEY`, then run
  `python scripts/index_corpus.py` once.
- **API:** deploy the `Dockerfile` with the values from `.env.example`, plus `PORT=8000`,
  `CORS_ORIGINS=https://your-site` and `FORWARDED_ALLOW_IPS=*`. Without the last one, every visitor
  behind the host's proxy shares one hourly limit. Use it only behind a proxy. A visitor may still
  fake their address; the daily limits apply to everyone together, so they still hold.
- **Website:** deploy `web/` with `NEXT_PUBLIC_API_URL` set to the API's address.

## Data source

The 60 judgments come from
[sc-judgments-indic-v1](https://huggingface.co/datasets/therajasekhar/sc-judgments-indic-v1) by
therajasekhar, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It is built from the
[Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments) collection on
AWS Open Data. We kept 60 judgments from [2025] 4 S.C.R. and split them into passages.

## Limits

- 60 judgments, all from one law report volume. Many real cases will find nothing relevant.
- "Verified" means the passage supports the claim, not that the argument is good.
- Jobs and rate limits live in memory: one server process, and a restart forgets them.
- Case text goes to Amazon Bedrock, and to LangSmith when tracing is on.
- There are no user accounts. Do not upload confidential files.
