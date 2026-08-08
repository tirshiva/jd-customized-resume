import re
from typing import Iterable

import tiktoken


def chunk_text(text: str, max_tokens: int = 400, overlap: int = 50) -> list[str]:
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode(text)
    if not tokens:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + max_tokens, len(tokens))
        chunk = encoding.decode(tokens[start:end]).strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(tokens):
            break
        start = max(end - overlap, start + 1)
    return chunks


def infer_section(chunk: str) -> str | None:
    header = chunk.split("\n", 1)[0].strip()
    if re.match(r"^(experience|work history|employment|projects|skills|education|summary|achievements)", header, re.I):
        return header.title()
    return None


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
