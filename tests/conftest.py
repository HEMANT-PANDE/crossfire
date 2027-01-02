"""Keep the test suite offline: no LangSmith traces, no LLM calls."""

import os

os.environ["LANGSMITH_TRACING"] = "false"
