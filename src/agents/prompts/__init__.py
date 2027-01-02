"""Prompts live in .txt files so a wording change shows up as its own diff."""

from functools import lru_cache
from pathlib import Path


@lru_cache
def load_prompt(name: str) -> str:
    return (Path(__file__).parent / f"{name}.txt").read_text(encoding="utf-8")
