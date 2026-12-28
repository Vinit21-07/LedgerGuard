import json
import math
import re
from collections import Counter
from pathlib import Path

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CHECKLIST_PATH = Path(__file__).with_name("clause_checklist.json")
NO_REFERENCE_TEXT = "no reference found"


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def load_checklist() -> list[dict]:
    with _CHECKLIST_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def retrieve_checklist_reference(
    clause_type: str,
    quote_text: str,
    checklist: list[dict] | None = None,
) -> dict | None:
    """Retrieve the best-matching clause checklist entry using pure-Python BM25 scoring.

    Returns the matching entry dict with `score`, or None if no keywords match.
    """
    docs = checklist if checklist is not None else load_checklist()
    if not docs:
        return None

    query_tokens = set(_tokenize(f"{clause_type.replace('_', ' ')} {quote_text}"))
    if not query_tokens:
        return None

    # Build tokenized corpus per checklist item (title + keywords + guidance)
    corpus_tokens: list[list[str]] = []
    for entry in docs:
        text = " ".join(
            [
                entry.get("title", ""),
                " ".join(entry.get("keywords", [])),
                entry.get("guidance", ""),
            ]
        )
        corpus_tokens.append(_tokenize(text))

    n_docs = len(corpus_tokens)
    avgdl = sum(len(t) for t in corpus_tokens) / max(1, n_docs)
    k1 = 1.5
    b = 0.75

    df: Counter[str] = Counter()
    for tokens in corpus_tokens:
        for tok in set(tokens):
            df[tok] += 1

    best_entry = None
    best_score = 0.0

    for entry, doc_tokens in zip(docs, corpus_tokens):
        if not doc_tokens:
            continue
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        score = 0.0
        for q in query_tokens:
            if q not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            denom = tf[q] + k1 * (1.0 - b + b * dl / max(1.0, avgdl))
            score += idf * (tf[q] * (k1 + 1.0)) / denom

        # Small bonus when query overlaps explicitly authored keyword phrases
        quote_lower = quote_text.lower()
        for kw in entry.get("keywords", []):
            if kw.lower() in quote_lower:
                score += 0.5

        if score > best_score:
            best_score = score
            best_entry = entry

    if best_entry is None or best_score <= 0.0:
        return None

    return {
        "id": best_entry["id"],
        "title": best_entry["title"],
        "guidance": best_entry["guidance"],
        "score": round(best_score, 3),
    }
