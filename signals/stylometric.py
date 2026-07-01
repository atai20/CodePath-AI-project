"""Signal 2: Stylometric heuristics (pure Python)."""

import re
import statistics


def _sentence_lengths(text: str) -> list[int]:
    sentences = re.split(r"[.!?]+", text)
    return [len(s.split()) for s in sentences if s.strip()]


def _type_token_ratio(text: str) -> float:
    words = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    if not words:
        return 0.5
    return len(set(words)) / len(words)


def _punctuation_density(text: str) -> float:
    words = text.split()
    if not words:
        return 0.0
    punct = len(re.findall(r"[,;:\-—()\"']", text))
    return punct / len(words)


def _contraction_ratio(text: str) -> float:
    """Humans use contractions more; low ratio suggests AI."""
    words = re.findall(r"\b\w+\b", text.lower())
    if not words:
        return 0.5
    contractions = len(re.findall(r"\b\w+'\w+\b", text.lower()))
    ratio = contractions / len(words)
    return 1.0 - min(ratio * 20, 1.0)


def analyze_stylometrics(text: str) -> tuple[float, dict]:
    """
    Returns (ai_likelihood 0-1, metrics dict).
    Higher score = more AI-like structural patterns.
    """
    word_count = len(text.split())
    if word_count < 30:
        return 0.5, {"note": "text too short for reliable stylometrics"}

    lengths = _sentence_lengths(text)
    if len(lengths) < 2:
        variance_score = 0.5
    else:
        cv = statistics.stdev(lengths) / statistics.mean(lengths) if statistics.mean(lengths) > 0 else 0
        variance_score = max(0.0, min(1.0, 1.0 - cv / 0.8))

    ttr = _type_token_ratio(text)
    ttr_score = max(0.0, min(1.0, 1.0 - (ttr - 0.3) / 0.5))

    punct = _punctuation_density(text)
    punct_score = max(0.0, min(1.0, 1.0 - abs(punct - 0.08) / 0.08))

    contraction_score = _contraction_ratio(text)

    combined = (variance_score * 0.35 + ttr_score * 0.30 + punct_score * 0.20 + contraction_score * 0.15)
    combined = max(0.0, min(1.0, combined))

    metrics = {
        "sentence_length_variance_score": round(variance_score, 3),
        "type_token_ratio_score": round(ttr_score, 3),
        "punctuation_density_score": round(punct_score, 3),
        "contraction_score": round(contraction_score, 3),
        "type_token_ratio": round(ttr, 3),
    }
    return round(combined, 3), metrics
