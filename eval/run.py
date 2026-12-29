"""Small document-level regression set. Run after ingestion."""
import re
from statistics import mean
from time import perf_counter

from app.agent import ask
from app.config import get_settings
from app.search import search

cases = [
    ("VAST error 303", "Understand VAST error codes"),
    ("VAST error 402", "Understand VAST error codes"),
    ("Why is my line item not delivering?", "Troubleshoot Ad Manager line item delivery"),
    ("unfilled impressions", "Troubleshoot unfilled impressions in Ad Manager"),
    ("Prebid no bids", "Prebid.js Troubleshooting Guide"),
]


def evaluate(mode):
    ranks, elapsed = [], []
    for q, title in cases:
        start = perf_counter()
        hits = search(q, mode)
        elapsed.append(perf_counter() - start)
        ranks.append(next((1/i for i, h in enumerate(hits, 1)
                           if h.chunk.metadata.doc_name == title), 0))
    print(mode, f"Recall@{get_settings().final_top_k}={mean(map(bool, ranks)):.3f}",
          f"MRR={mean(ranks):.3f} mean retrieval={mean(elapsed)*1000:.1f}ms")


if __name__ == "__main__":
    for mode in (["bm25", "dense", "hybrid", "reranked"] if get_settings().hybrid else ["bm25"]):
        evaluate(mode)
    valid, overlap = [], []
    for q, _ in cases:
        result = ask(q)
        ids = [int(i) for i in re.findall(r"\[(\d+)\]", result.answer)]
        valid.append(bool(ids) and all(1 <= i <= len(result.sources) for i in ids))
        words = lambda text: set(re.findall(r"\w+", text.lower()))
        evidence = set()
        for i in ids:
            if 1 <= i <= len(result.sources):
                c = result.sources[i-1].chunk
                evidence.update(words((c.metadata.section or c.metadata.doc_name) + " " + c.text))
        answer = words(re.sub(r"\[\d+\]", "", result.answer))
        overlap.append(len(answer & evidence) / max(1, len(answer)))
    print(f"valid citations={mean(valid):.3f} lexical faithfulness proxy={mean(overlap):.3f}")
