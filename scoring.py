"""Combine detection signals into a calibrated confidence score."""

LLM_WEIGHT = 0.55
STYLE_WEIGHT = 0.45
DISAGREEMENT_THRESHOLD = 0.35
DAMPENING_FACTOR = 0.20

AI_THRESHOLD = 0.75
HUMAN_THRESHOLD = 0.35


def combine_scores(llm_score: float, style_score: float) -> float:
    combined = (LLM_WEIGHT * llm_score) + (STYLE_WEIGHT * style_score)

    # Asymmetric dampening: only when LLM flags AI but stylometrics disagree
    # (classic false-positive scenario for human writers)
    if (
        llm_score > style_score
        and abs(llm_score - style_score) > DISAGREEMENT_THRESHOLD
    ):
        combined = combined + DAMPENING_FACTOR * (0.5 - combined)

    return round(max(0.0, min(1.0, combined)), 3)


def score_to_attribution(confidence: float) -> str:
    if confidence >= AI_THRESHOLD:
        return "likely_ai"
    if confidence <= HUMAN_THRESHOLD:
        return "likely_human"
    return "uncertain"
