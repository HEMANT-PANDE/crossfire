FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY demo ./demo
COPY scripts ./scripts
COPY data/chunks.jsonl ./data/chunks.jsonl
RUN useradd -m app && mkdir -p .cache && chown -R app /app
USER app
# One worker on purpose: jobs and rate limits live in memory.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
