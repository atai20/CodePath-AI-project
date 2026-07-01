"""Provenance Guard — AI content attribution backend."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from labels import generate_label
from scoring import combine_scores, score_to_attribution
from signals import analyze_stylometrics, classify_with_llm
from storage import file_appeal, get_audit_log, init_db, save_submission

load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    body = request.get_json(silent=True)
    if not body or "text" not in body or "creator_id" not in body:
        return jsonify({"error": "text and creator_id are required"}), 400

    text = body["text"].strip()
    creator_id = body["creator_id"]

    if len(text) < 10:
        return jsonify({"error": "text must be at least 10 characters"}), 400

    llm_score, llm_reasoning = classify_with_llm(text)
    style_score, style_metrics = analyze_stylometrics(text)
    confidence = combine_scores(llm_score, style_score)
    attribution = score_to_attribution(confidence)
    label = generate_label(confidence, attribution)

    signals_detail = {
        "llm_score": llm_score,
        "llm_reasoning": llm_reasoning,
        "style_score": style_score,
        "style_metrics": style_metrics,
    }

    content_id = save_submission(
        creator_id=creator_id,
        text=text,
        attribution=attribution,
        confidence=confidence,
        llm_score=llm_score,
        style_score=style_score,
        label=label,
        signals_detail=signals_detail,
    )

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label,
        "status": "classified",
        "signals": signals_detail,
    })


@app.route("/appeal", methods=["POST"])
def appeal():
    body = request.get_json(silent=True)
    if not body or "content_id" not in body or "creator_reasoning" not in body:
        return jsonify({"error": "content_id and creator_reasoning are required"}), 400

    result = file_appeal(body["content_id"], body["creator_reasoning"])
    if not result:
        return jsonify({"error": "content_id not found"}), 404

    return jsonify({
        "content_id": result["content_id"],
        "status": result["status"],
        "message": "Appeal received. Your content is now under review by a human moderator.",
    })


@app.route("/log", methods=["GET"])
def log():
    entries = get_audit_log()
    return jsonify({"entries": entries})


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(debug=True, port=port)
