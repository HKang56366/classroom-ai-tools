"""텍스트 유사도 계산 (외부 임베딩 API 없이 순수 Python으로 계산)."""
from __future__ import annotations

import math
import re
from collections import Counter
from difflib import SequenceMatcher


def _tokenize(text: str) -> list[str]:
    text = text.lower()
    tokens = re.findall(r"[가-힣]+|[a-z0-9]+", text)
    return [t for t in tokens if len(t) > 1]


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    cleaned = re.sub(r"\s+", "", text.lower())
    if len(cleaned) < n:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + n] for i in range(len(cleaned) - n + 1)}


def _tf(tokens: list[str]) -> Counter:
    return Counter(tokens)


def tfidf_cosine_similarity(text_a: str, text_b: str) -> float:
    tokens_a = _tokenize(text_a)
    tokens_b = _tokenize(text_b)
    if not tokens_a or not tokens_b:
        return 0.0

    tf_a = _tf(tokens_a)
    tf_b = _tf(tokens_b)

    vocab = set(tf_a) | set(tf_b)
    df = {w: (1 if w in tf_a else 0) + (1 if w in tf_b else 0) for w in vocab}
    idf = {w: math.log(2 / df[w]) + 1 for w in vocab}

    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for w in vocab:
        wa = tf_a.get(w, 0) * idf[w]
        wb = tf_b.get(w, 0) * idf[w]
        dot += wa * wb
        norm_a += wa * wa
        norm_b += wb * wb

    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def ngram_jaccard_similarity(text_a: str, text_b: str, n: int = 3) -> float:
    set_a = _char_ngrams(text_a, n)
    set_b = _char_ngrams(text_b, n)
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a & set_b)
    union = len(set_a | set_b)
    return inter / union if union else 0.0


def sequence_similarity(text_a: str, text_b: str) -> float:
    a = re.sub(r"\s+", " ", text_a.lower()).strip()
    b = re.sub(r"\s+", " ", text_b.lower()).strip()
    if not a or not b:
        return 0.0
    max_len = 20000
    return SequenceMatcher(None, a[:max_len], b[:max_len]).ratio()


def combined_similarity(text_a: str, text_b: str) -> dict:
    tfidf = tfidf_cosine_similarity(text_a, text_b)
    jaccard = ngram_jaccard_similarity(text_a, text_b)
    seq = sequence_similarity(text_a, text_b)
    combined = tfidf * 0.5 + jaccard * 0.3 + seq * 0.2
    return {
        "tfidf": round(tfidf * 100, 1),
        "ngram_jaccard": round(jaccard * 100, 1),
        "sequence": round(seq * 100, 1),
        "combined": round(combined * 100, 1),
    }
