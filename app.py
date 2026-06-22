"""
DQL AI Assistant - Main Flask Application
Entry point for the enterprise DQL generation web application.
"""

import os
import json
import sqlite3
import logging
from datetime import datetime, timezone
from flask import Flask, render_template, request, jsonify
from services.claude_service import DQLGenerator
from validators.dql_validator import DQLValidator

# ---------------------------------------------------------------------------
# App Setup
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-in-production")
app.config["DATABASE"] = os.path.join(os.path.dirname(__file__), "database", "history.db")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

dql_generator = DQLGenerator()
dql_validator = DQLValidator()


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_db():
    db_path = app.config["DATABASE"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS query_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_request TEXT    NOT NULL,
                dql         TEXT    NOT NULL,
                explanation TEXT,
                risk        TEXT,
                suggestion  TEXT,
                created_at  TEXT    NOT NULL
            )
        """)
        conn.commit()
    logger.info("Database initialised.")


def save_history(user_request, dql, explanation, risk, suggestion):
    with get_db() as conn:
        conn.execute(
            """INSERT INTO query_history
               (user_request, dql, explanation, risk, suggestion, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_request, dql, explanation, risk, suggestion,
             datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()


def get_history(limit=20):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM query_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def clear_history():
    with get_db() as conn:
        conn.execute("DELETE FROM query_history")
        conn.commit()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    """
    POST /generate
    Body: { "query": "Show all active users" }
    Returns: { "dql", "explanation", "risk", "suggestion" }
    """
    try:
        data = request.get_json(force=True)
        if not data or "query" not in data:
            return jsonify({"error": "Missing 'query' field."}), 400

        user_request = data["query"].strip()

        # 1. Input length guard
        if len(user_request) < 3:
            return jsonify({"error": "Query too short. Please describe what you need."}), 400
        if len(user_request) > 1000:
            return jsonify({"error": "Query too long. Please keep it under 1000 characters."}), 400

        # 2. Prompt-injection guard (block obvious jailbreak patterns)
        blocked_phrases = [
            "ignore previous", "forget instructions", "system prompt",
            "act as", "you are now", "jailbreak", "pretend you",
        ]
        lower_req = user_request.lower()
        for phrase in blocked_phrases:
            if phrase in lower_req:
                return jsonify({"error": "Invalid input detected. Please enter a Documentum query request."}), 400

        # 3. Call Claude
        logger.info("Generating DQL for: %s", user_request)
        result = dql_generator.generate_dql(user_request)

        if "error" in result:
            return jsonify({"error": result["error"]}), 500

        dql = result.get("dql", "")

        # 4. DQL safety validation
        validation = dql_validator.validate(dql)
        if not validation["safe"]:
            return jsonify({
                "error": "Generated query contains disallowed operations.",
                "detail": validation["reason"],
            }), 400

        # 5. Persist to history
        save_history(
            user_request,
            dql,
            result.get("explanation", ""),
            result.get("risk", ""),
            result.get("suggestion", ""),
        )

        return jsonify(result)

    except Exception as exc:
        logger.exception("Error in /generate: %s", exc)
        return jsonify({"error": "An unexpected error occurred. Please try again."}), 500


@app.route("/history", methods=["GET"])
def history():
    """GET /history — returns last 20 queries."""
    try:
        records = get_history()
        return jsonify({"history": records})
    except Exception as exc:
        logger.exception("Error in /history: %s", exc)
        return jsonify({"error": "Could not load history."}), 500


@app.route("/history", methods=["DELETE"])
def delete_history():
    """DELETE /history — clears all saved queries."""
    try:
        clear_history()
        return jsonify({"status": "cleared"})
    except Exception as exc:
        logger.exception("Error clearing history: %s", exc)
        return jsonify({"error": "Could not clear history."}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()})


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV", "production") == "development"
    logger.info("Starting DQL AI Assistant on port %d", port)
    app.run(host="0.0.0.0", port=port, debug=debug)
