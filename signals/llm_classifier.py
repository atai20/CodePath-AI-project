"""Signal 1: LLM-based classification via Groq."""

import json
import os
import re

from groq import Groq

SYSTEM_PROMPT = (
    "You are an expert at distinguishing AI-generated text from human-written text. "
    "Analyze the provided text and respond with ONLY a JSON object containing:\n"
    '  "ai_probability": a float from 0.0 to 1.0 (1.0 = certainly AI-generated)\n'
    '  "reasoning": a brief one-sentence explanation\n'
    "Do not include any other text outside the JSON object."
)


def _fallback_llm_score(text: str) -> float:
    """Heuristic fallback when Groq API is unavailable."""
    ai_phrases = [
        "it is important to note",
        "furthermore",
        "in conclusion",
        "paradigm shift",
        "transformative",
        "stakeholders",
        "equally essential",
        "various sectors",
        "responsible deployment",
        "numerous benefits",
    ]
    lower = text.lower()
    hits = sum(1 for p in ai_phrases if p in lower)
    base = min(0.3 + hits * 0.12, 0.95)
    if len(text.split()) < 30:
        base = 0.5
    return round(base, 3)


def classify_with_llm(text: str) -> tuple[float, str]:
    """
    Returns (ai_probability 0-1, reasoning string).
  Higher score = more likely AI-generated.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_key_here":
        return _fallback_llm_score(text), "fallback heuristic (no API key)"

    client = Groq(api_key=api_key)
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Analyze this text:\n\n{text}"},
            ],
            temperature=0.1,
            max_tokens=150,
        )
        raw = response.choices[0].message.content.strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            data = json.loads(match.group())
            score = float(data.get("ai_probability", 0.5))
            score = max(0.0, min(1.0, score))
            reasoning = data.get("reasoning", "")
            return round(score, 3), reasoning
    except Exception:
        pass

    return _fallback_llm_score(text), "fallback heuristic (API error)"
