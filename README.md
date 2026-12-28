# 🤖 Crypto Agent

> An automated crypto market analysis pipeline with a 4-layer confirmation
> strategy, LLM-powered narration, dual-layer evaluation, and walk-forward backtesting.

[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code style](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![LLM](https://img.shields.io/badge/LLM-Cloudflare%20Workers%20AI-orange)](https://developers.cloudflare.com/workers-ai/)
[![Status](https://img.shields.io/badge/status-active-brightgreen)]()

---

## 📌 What is this?

**Crypto Agent** is a production-style automation system that:

1. **Collects** OHLCV candles from **Toobit** (via `ccxt`) and news headlines from **cryptocurrency.cv**
2. **Computes** technical indicators (RSI, MACD, EMA20/50/200, Bollinger Bands, ATR, Ichimoku, Volume) with `ta` + `pandas`
3. **Evaluates** a deterministic 4-layer confirmation strategy (EMA + MACD + RSI + Volume)
4. **Narrates** the signal in Persian using an LLM (Cloudflare Workers AI — `glm-4.7-flash`) with prompt-injection guards
5. **Stores** everything in SQLite (prices, news, analyses, judgments)
6. **Evaluates** itself after the fact: numeric accuracy (`evaluator.py`) + LLM judgment (`evaluator_llm.py`)
7. **Runs** on a rule-based watchdog (triggers only when something interesting happens)
8. **Backtests** the strategy walk-forward on historical data with fees, stop-loss, and compounding

Built as a portfolio project for **automation + AI engineering + security**.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🧠 **4-Layer Strategy** | Deterministic, weighted voting across EMA, MACD, RSI, Volume |
| 🎯 **Trigger-based Watchdog** | Analyzes only when rules fire (cooldown-aware) |
| 🛡️ **Prompt-Injection Guard** | News is sandboxed in `<news>` tags with explicit "untrusted data" system prompt |
| 🧪 **Dual-Layer Evaluation** | Numeric `was_correct` + LLM `judge_verdict` (catches lucky wins) |
| 📊 **Walk-Forward Backtest** | Fees, stop-loss, target, compounding, Sharpe, max drawdown |
| 🖥️ **GUI Launcher** | Tkinter dashboard with live charts, colored output, command history |
| 📈 **Visualization** | Matplotlib charts (price + indicators, backtest summary) |
| 🐳 **Container-ready** | (roadmap) Dockerfile + docker-compose for reproducible deploy |
| 🔄 **Exchange Fallback** | toobit → bybit → okx → kucoin (via `ccxt`) |
| 🌐 **Multi-symbol** | BTC, ETH, XRP, SOL, DOT × 3 timeframes (1h / 4h / 1d) |

---

## 🏗️ Architecture
