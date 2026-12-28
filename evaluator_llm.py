"""
evaluator_llm.py -- LLM judge for evaluated analyses.

Reads analyses that have numeric evaluations (was_correct IS NOT NULL)
but no LLM judgment yet, asks the LLM if the original reasoning was sound,
and stores the verdict in `judgments`.

Run after evaluator.py.
"""
import os
import json
import re
import requests
from loguru import logger
from dotenv import load_dotenv

from database import get_conn, init_db

load_dotenv()

CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID")
CF_API_TOKEN = os.getenv("CF_API_TOKEN")
CF_MODEL = os.getenv("CF_MODEL", "@cf/zai-org/glm-4.7-flash")

API_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{CF_ACCOUNT_ID}/ai/v1/chat/completions"
)

ALLOWED_VERDICTS = {"sound", "weak", "wrong"}


def _get_unevaluated_analyses(limit=10):
    """Analyses with numeric eval but no LLM judgment yet."""
    with get_conn() as conn:
        return conn.execute(
            """SELECT a.* FROM analyses a
               LEFT JOIN judgments j ON j.analysis_id = a.id
               WHERE a.evaluated_at IS NOT NULL
                 AND j.id IS NULL
               ORDER BY a.evaluated_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()


def _insert_judgment(analysis_id, verdict, confidence, reasoning):
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO judgments (analysis_id, judge_verdict, judge_confidence, judge_reasoning)
               VALUES (?, ?, ?, ?)""",
            (analysis_id, verdict, confidence, reasoning),
        )


def _build_messages(row):
    """Build messages to ask the judge."""
    system = (
        "You are an impartial judge evaluating a crypto trading analysis. "
        "You will receive the original indicators, the analyst's reasoning, "
        "the signal, and the actual price move that followed. "
        "Your job: was the REASONING sound, regardless of whether the signal "
        "turned out correct by chance?\n\n"
        "Output ONLY a JSON object with keys:\n"
        "  - verdict: one of 'sound' (reasoning was logical and supported), "
        "'weak' (partially supported or mixed signals), "
        "'wrong' (reasoning was illogical or contradicted the data)\n"
        "  - confidence: float 0..1\n"
        "  - reasoning: short English explanation (max 200 chars)\n"
        "No text outside the JSON."
    )
    payload = {
        "symbol": row["symbol"],
        "timeframe": row["timeframe"],
        "signal": row["signal"],
        "confidence_given": row["confidence"],
        "analyst_message": row["llm_message"],
        "actual_move_pct": row["actual_move"],
        "was_correct_numerically": bool(row["was_correct"]),
    }
    user = json.dumps(payload, ensure_ascii=False, indent=2)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _extract_json(text):
    if not text:
        return None
    text = text.strip()
    for c in [text]:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, TypeError):
            pass
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except (json.JSONDecodeError, TypeError):
            pass
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except (json.JSONDecodeError, TypeError):
            pass
    return None


def call_llm(messages, max_retries=2):
    if not CF_ACCOUNT_ID or not CF_API_TOKEN:
        raise RuntimeError("Missing CF_ACCOUNT_ID or CF_API_TOKEN in .env")
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    payload = {"model": CF_MODEL, "messages": messages, "temperature": 0.1}
    last_err = None
    for attempt in range(max_retries + 1):
        try:
            r = requests.post(API_URL, headers=headers, json=payload, timeout=60)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            last_err = e
            logger.warning(f"judge LLM failed (attempt {attempt+1}): {e}")
    raise RuntimeError(f"judge LLM failed: {last_err}")


def judge_one(row):
    messages = _build_messages(row)
    try:
        content = call_llm(messages)
    except Exception as e:
        logger.error(f"id={row['id']}: judge LLM error: {e}")
        return False

    parsed = _extract_json(content)
    if not parsed:
        logger.error(f"id={row['id']}: no JSON from judge")
        return False

    verdict = str(parsed.get("verdict", "")).lower()
    if verdict not in ALLOWED_VERDICTS:
        logger.warning(f"id={row['id']}: invalid verdict '{verdict}', using 'weak'")
        verdict = "weak"

    try:
        confidence = float(parsed.get("confidence", 0.5))
    except (TypeError, ValueError):
        confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))

    reasoning = str(parsed.get("reasoning", ""))[:400]

    _insert_judgment(row["id"], verdict, confidence, reasoning)
    logger.success(
        f"id={row['id']} {row['symbol']} {row['timeframe']}: "
        f"judge={verdict} (conf={confidence:.2f}) "
        f"numerical={'correct' if row['was_correct'] else 'wrong'}"
    )
    return True


def judge_all(limit=10):
    init_db()
    rows = _get_unevaluated_analyses(limit=limit)
    logger.info(f"analyses needing LLM judgment: {len(rows)}")
    done = 0
    for r in rows:
        try:
            if judge_one(r):
                done += 1
        except Exception as e:
            logger.error(f"id={r['id']}: {e}")
    logger.success(f"Judged {done}/{len(rows)}")
    return done


if __name__ == "__main__":
    judge_all()