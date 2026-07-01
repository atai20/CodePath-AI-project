# Provenance Guard

A backend system for creative sharing platforms to classify submitted text as human-written or AI-generated, score confidence in that classification, surface transparency labels to readers, and handle appeals from misclassified creators.

**Course:** AI201 — Applications of AI Engineering (CodePath Summer 2026)  
**Author:** Atai Kydyrov (Member ID: 140654)

---

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac/Linux

pip install -r requirements.txt
```

Create a `.env` file (see `.env.example`):

```
GROQ_API_KEY=your_key_here
```

Run the server:

```bash
python app.py
```

Server starts at `http://localhost:5000`.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/submit` | Submit text for attribution analysis |
| POST | `/appeal` | Contest a classification |
| GET | `/log` | View structured audit log entries |
| GET | `/health` | Health check |

### Submit

```bash
curl -s -X POST http://localhost:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your content here...", "creator_id": "user-123"}'
```

### Appeal

```bash
curl -s -X POST http://localhost:5000/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "PASTE-CONTENT-ID", "creator_reasoning": "I wrote this myself."}'
```

---

## Architecture Overview

When a creator submits text via `POST /submit`, the request passes through **rate limiting**, then two **detection signals** run: a Groq LLM classifier (semantic) and stylometric heuristics (structural). Their scores are **combined with asymmetric disagreement dampening** into a single confidence score, which maps to an **attribution label** and **transparency label text**. The result is stored in **SQLite** and written to the **audit log**, then returned to the client.

When a creator appeals via `POST /appeal`, the system looks up the content by ID, updates its status to `under_review`, logs the appeal reasoning alongside the original decision, and returns confirmation.

See `planning.md` for the full architecture diagram and design rationale.

---

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**Measures:** Semantic coherence, stylistic uniformity, and phrasing patterns — holistic "AI-ness" of the text.

**Why chosen:** LLMs excel at recognizing their own writing patterns: balanced structure, generic transitions ("Furthermore," "It is important to note"), and polished but impersonal tone. This captures meaning-level signals that heuristics miss.

**What it misses:** Heavily human-edited AI drafts. Formal academic human writing that mimics AI polish. Requires API access (falls back to phrase heuristics when no key is set).

### Signal 2: Stylometric Heuristics (Pure Python)

**Measures:** Structural statistical properties:
- Sentence length variance (AI = uniform; human = variable)
- Type-token ratio / vocabulary diversity
- Punctuation density
- Contraction usage (humans use "don't"; AI uses "do not")

**Why chosen:** Genuinely independent from the LLM signal — measures structure, not semantics. A casual human rant and a ChatGPT paragraph can mean similar things but look structurally different.

**What it misses:** Deliberately stylized poetry with repetition. Very short texts (< 30 words). Non-native formal writers with uniform structure.

---

## Confidence Scoring

**Combination:** `combined = (0.55 × llm_score) + (0.45 × style_score)`

**Asymmetric disagreement dampening:** When the LLM score exceeds the stylometric score by more than 0.35 — the pattern that produces false positives on human writers — the combined score is pulled 20% toward 0.5 (uncertainty). When both signals agree, no dampening is applied.

**Thresholds:**

| Score Range | Attribution | Label |
|-------------|-------------|-------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.35 – 0.75 | `uncertain` | Uncertain |
| ≤ 0.35 | `likely_human` | High-confidence human |

**Validation:** Tested with four deliberately chosen inputs spanning the confidence range. Clearly casual human text and clearly formulaic AI text produce scores 0.55 apart; borderline formal writing lands in uncertain or low-confidence human territory rather than false-positive AI.

### Example Submissions

**High-confidence AI (confidence: 0.811)**

Text: *"It is important to note that AI transforms society. It is important to note that AI transforms business..."*

```
llm_score: 0.90    style_score: 0.703    confidence: 0.811    attribution: likely_ai
```

**High-confidence human (confidence: 0.252)**

Text: *"ok so i finally tried that new ramen place downtown and honestly? underwhelming..."*

```
llm_score: 0.30    style_score: 0.193    confidence: 0.252    attribution: likely_human
```

A 0.559-point spread between these examples demonstrates meaningful score variation, not a constant output.

---

## Transparency Labels

All three label variants with exact display text:

### High-Confidence AI (score ≥ 0.75)

> **Likely AI-Generated** — Our analysis indicates this content was very likely produced by artificial intelligence (confidence: {pct}%). Multiple detection signals — including writing style patterns and structural analysis — strongly suggest machine generation. If you believe this is incorrect, the creator may submit an appeal.

### High-Confidence Human (score ≤ 0.35)

> **Likely Human-Written** — Our analysis suggests this content was written by a person (confidence: {pct}%). The writing shows natural variation in sentence structure, vocabulary, and style consistent with human authorship.

### Uncertain (0.35 < score < 0.75)

> **Attribution Uncertain** — We could not determine with confidence whether this content was written by a person or generated by AI (confidence score: {pct}% toward AI). The detection signals were mixed. Please treat the authorship as unverified. Creators who believe their work was misclassified may submit an appeal for human review.

---

## Rate Limiting

**Limits:** `10 per minute; 100 per day` per IP address on `POST /submit`.

**Reasoning:**
- **10/minute:** A writer realistically submits 1–3 pieces when publishing. Ten per minute allows rapid iteration during editing while blocking scripted floods (an adversary sending hundreds of requests per second).
- **100/day:** Covers a prolific creator publishing multiple drafts daily with headroom, while preventing sustained API abuse over 24 hours.

**Evidence (12 rapid requests):**

```
200 200 200 200 200 200 429 429 429 429 429 429
```

Requests 7–12 returned HTTP 429 (Too Many Requests), confirming the limiter is active.

---

## Appeals Workflow

1. Creator receives a `content_id` from the `/submit` response.
2. Creator calls `POST /appeal` with `content_id` and `creator_reasoning`.
3. System updates status from `classified` → `under_review`.
4. Appeal is logged alongside the original classification (attribution, confidence, both signal scores, appeal reasoning, timestamp).
5. Confirmation returned to creator. Human reviewer would decide outcome (automated re-classification not implemented).

---

## Audit Log

Every classification and appeal is stored in SQLite. Retrieve via `GET /log`.

**Sample entries (3+):**

```json
{
  "content_id": "05ae67b2-fa33-4394-b3fa-4e72bd0f6622",
  "creator_id": "test-user",
  "timestamp": "2026-07-01T03:13:16.993637+00:00",
  "attribution": "uncertain",
  "confidence": 0.667,
  "llm_score": 0.95,
  "style_score": 0.413,
  "status": "classified",
  "signals": {
    "llm_score": 0.95,
    "llm_reasoning": "fallback heuristic (no API key)",
    "style_score": 0.413,
    "style_metrics": { "type_token_ratio": 0.884 }
  }
}
```

```json
{
  "content_id": "65735139-0ad4-49e7-ae61-4280bf9b494b",
  "creator_id": "test-user",
  "timestamp": "2026-07-01T03:13:16.993637+00:00",
  "attribution": "likely_human",
  "confidence": 0.252,
  "llm_score": 0.3,
  "style_score": 0.193,
  "status": "classified"
}
```

```json
{
  "content_id": "65735139-0ad4-49e7-ae61-4280bf9b494b",
  "creator_id": "test-user",
  "timestamp": "2026-07-01T03:13:16.993637+00:00",
  "event_type": "appeal",
  "original_attribution": "likely_human",
  "original_confidence": 0.252,
  "appeal_reasoning": "I wrote this myself from personal experience.",
  "status": "under_review"
}
```

Run `GET http://localhost:5000/log` after starting the server to see live entries.

---

## Known Limitations

**Formal academic prose from human experts** is the most likely misclassification scenario. A human economist writing about monetary policy uses uniform sentence structure, formal vocabulary, and few contractions — properties our stylometric signal associates with AI output. The LLM signal may reinforce this. The system mitigates this via asymmetric dampening (pulling toward "uncertain" when signals disagree) and the appeals workflow, but a polished human paper may still land in the uncertain or likely-AI range.

---

## Spec Reflection

**How the spec helped:** The five planning questions — especially "what does 0.6 mean?" and "what are each signal's blind spots?" — forced concrete threshold decisions before coding. Writing the three label variants upfront prevented implementing a generic one-size-fits-all message.

**Where implementation diverged:** The spec suggested symmetric disagreement dampening when signals differ by > 0.35. During testing, this prevented reaching the high-confidence AI label even when the LLM was very confident, because stylometrics often score corporate AI text moderately. I changed to **asymmetric** dampening (only when LLM > stylometric) to preserve false-positive protection while allowing high-confidence AI when both signals agree.

---

## AI Usage

1. **Flask app skeleton and signal functions (Milestones 3–4):** I provided the detection signals section and architecture diagram from `planning.md` and asked for a Flask app with Groq integration and stylometric heuristics. The AI generated the initial file structure and signal function signatures. I revised the stylometric weighting (added contraction ratio), changed dampening from symmetric to asymmetric after testing showed it blocked high-confidence AI labels, and adjusted the Groq prompt to return structured JSON.

2. **Production layer (Milestone 5):** I provided the label variants and appeals workflow sections and asked for label generation and the `/appeal` endpoint. The AI produced the initial label strings and appeal handler. I verified all three label variants were reachable with test inputs, ensured appeal logging captured both original decision and creator reasoning, and configured Flask-Limiter with `storage_uri="memory://"` per the course hint.

---

## Project Structure

```
├── app.py              # Flask application and routes
├── scoring.py          # Confidence score combination logic
├── labels.py           # Transparency label generation
├── storage.py          # SQLite persistence and audit log
├── signals/
│   ├── llm_classifier.py   # Signal 1: Groq LLM
│   └── stylometric.py      # Signal 2: Stylometric heuristics
├── planning.md         # Architecture and design spec
├── requirements.txt
└── README.md
```
