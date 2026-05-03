"""
retriever.py — BM25 retrieval over the support corpus.
Handles missing / empty / corrupt JSON files gracefully.
"""

import os, json, re
from typing import Optional
from rank_bm25 import BM25Okapi

STOPWORDS = {
    "i","me","my","we","our","you","your","he","him","his","she","her","it","its",
    "they","them","their","what","which","who","this","that","these","those","am",
    "is","are","was","were","be","been","have","has","had","do","does","did","will",
    "would","shall","should","may","might","must","can","could","a","an","the","and",
    "but","if","or","as","of","at","by","for","with","about","into","through","to",
    "from","in","out","on","off","then","here","there","when","where","why","how",
    "all","both","each","more","most","other","some","no","not","only","so","than",
    "too","very","just","now","s","t","re","don","also","been","its","during",
}


def tokenise(text: str) -> list:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return [t for t in text.split() if t not in STOPWORDS and len(t) > 1]


def _load_json_safe(path: str):
    """Returns list of articles or None on any failure."""
    try:
        raw = open(path, encoding="utf-8").read().strip()
        if not raw:
            return None
        data = json.loads(raw)
        if not isinstance(data, list) or len(data) == 0:
            return None
        return data
    except Exception as e:
        print(f"  [Retriever] Could not load '{path}': {e}")
        return None


class Retriever:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.docs: dict = {}
        self.indices: dict = {}
        self._load()

    def _load(self):
        from src.scraper import (
            _hackerrank_fallback, _claude_fallback, _visa_fallback, save_articles
        )
        fallbacks = {
            "hackerrank": _hackerrank_fallback,
            "claude":     _claude_fallback,
            "visa":       _visa_fallback,
        }
        all_docs = []

        for domain in ["hackerrank", "claude", "visa"]:
            path = os.path.join(self.data_dir, domain, "articles.json")
            articles = _load_json_safe(path) if os.path.exists(path) else None

            if articles is None:
                print(f"  [Retriever] Rebuilding fallback corpus for '{domain}' ...")
                articles = fallbacks[domain]()
                save_articles(articles, domain, self.data_dir)

            # Ensure every article has a domain tag
            for a in articles:
                a.setdefault("domain", domain)

            self.docs[domain] = articles
            all_docs.extend(articles)

            # Title gets 3x weight via repetition in token list
            tok = [tokenise(a["title"] * 3 + " " + a["content"]) for a in articles]
            if tok:
                self.indices[domain] = BM25Okapi(tok)

        if all_docs:
            tok_all = [tokenise(a["title"] * 3 + " " + a["content"]) for a in all_docs]
            self.indices["_all"] = BM25Okapi(tok_all)
            self.docs["_all"] = all_docs

    def search(self, query: str, domain: Optional[str] = None, top_k: int = 6) -> list:
        tokens = tokenise(query)
        if not tokens:
            return []

        # Try domain-specific first
        target = domain if (domain and domain in self.indices) else "_all"
        scores = self.indices[target].get_scores(tokens)
        paired = sorted(zip(scores, self.docs[target]), key=lambda x: x[0], reverse=True)

        results = []
        for score, doc in paired:
            if score <= 0:
                continue
            # Strict domain filter when domain is specified
            if domain and doc.get("domain") != domain:
                continue
            results.append({**doc, "score": round(float(score), 4)})
            if len(results) >= top_k:
                break

        # Cross-domain fallback
        if not results and target != "_all":
            return self.search(query, domain=None, top_k=top_k)

        return results

    def all_domains_loaded(self) -> list:
        return [d for d in ["hackerrank", "claude", "visa"] if self.docs.get(d)]