"""
run.py -- CLI orchestrator for the whole pipeline.

Usage:
  python run.py --collect-prices
  python run.py --collect-news
  python run.py --analyze
  python run.py --evaluate
  python run.py --judge
  python run.py --report
  python run.py --all
"""
import sys
from loguru import logger

from database import init_db
from collect_prices import collect_all as collect_prices_all
from collect_news import collect_all as collect_news_all
from analyzer import analyze_all
from evaluator import evaluate_all
from evaluator_llm import judge_all
from notifier import send_message, format_analysis, is_configured


def main():
    args = set(sys.argv[1:])
    if not args:
        print(__doc__)
        sys.exit(1)

    init_db()
    do_all = "--all" in args

    if do_all or "--collect-prices" in args:
        logger.info("=== Collecting prices ===")
        collect_prices_all()

    if do_all or "--collect-news" in args:
        logger.info("=== Collecting news ===")
        collect_news_all()

    if do_all or "--analyze" in args:
        logger.info("=== Analyzing ===")
        results = analyze_all()
        if results and is_configured():
            logger.info(f"Sending {len(results)} messages to Telegram...")
            sent = sum(1 for r in results if send_message(format_analysis(r)))
            logger.success(f"Sent {sent}/{len(results)} messages")
        elif results:
            logger.warning("Telegram not configured; skipping notifications")

    if do_all or "--evaluate" in args:
        logger.info("=== Evaluating ===")
        evaluate_all()

    if do_all or "--judge" in args:
        logger.info("=== LLM Judging ===")
        judge_all()

    if do_all or "--report" in args:
        from report import print_latest
        print()
        print_latest(limit=9)


if __name__ == "__main__":
    main()