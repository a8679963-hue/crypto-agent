"""
backtest.py -- Walk-forward backtest of the multi-layer strategy (fixed).

Fixes:
  - proper compounding PnL
  - proper max drawdown (equity starts at 1.0)
  - fees included (0.1% per side)
  - stop-loss checked candle-by-candle
  - confidence-weighted position sizing
"""
import json
from loguru import logger
import pandas as pd
import numpy as np

from database import get_recent_prices
from indicators import compute_indicators
from strategy import evaluate_strategy
from position_sizing import compute_position

SYMBOLS = ["BTC/USDT", "ETH/USDT", "XRP/USDT", "SOL/USDT", "DOT/USDT"]
TIMEFRAMES = ["1h", "4h", "1d"]
HORIZONS = {"1h": 6, "4h": 6, "1d": 3}
MIN_CONFIDENCE = 0.5
FEE_PCT = 0.1  # per side -> 0.2% round trip


def _simulate_trade(df, entry_idx, signal, confidence, stop_loss, take_profit, timeframe):
    """Simulate one trade with stop/target checked each candle.
    Returns dict or None."""
    horizon = HORIZONS[timeframe]
    last_idx = min(entry_idx + horizon, len(df) - 1)
    entry_price = float(df["close"].iloc[entry_idx])
    exit_price = float(df["close"].iloc[last_idx])
    exit_reason = "horizon"

    for j in range(entry_idx + 1, last_idx + 1):
        high = float(df["high"].iloc[j])
        low = float(df["low"].iloc[j])
        if signal == "bullish":
            if low <= stop_loss:
                exit_price, exit_reason = stop_loss, "stop"
                break
            if high >= take_profit:
                exit_price, exit_reason = take_profit, "target"
                break
        else:  # bearish
            if high >= stop_loss:
                exit_price, exit_reason = stop_loss, "stop"
                break
            if low <= take_profit:
                exit_price, exit_reason = take_profit, "target"
                break

    if signal == "bullish":
        raw_pnl = (exit_price - entry_price) / entry_price * 100
    else:
        raw_pnl = (entry_price - exit_price) / entry_price * 100

    pnl_net = raw_pnl - 2 * FEE_PCT  # fees both sides

    return {
        "entry_idx": entry_idx, "exit_idx": last_idx,
        "entry_price": entry_price, "exit_price": exit_price,
        "exit_reason": exit_reason,
        "raw_pnl_pct": round(raw_pnl, 3),
        "pnl_pct": round(pnl_net, 3),
    }


def backtest_symbol_timeframe(symbol, timeframe, limit=500, confidence_threshold=MIN_CONFIDENCE):
    rows = get_recent_prices(symbol, timeframe, limit=limit)
    if not rows:
        return {"error": "no data"}
    df = pd.DataFrame([dict(r) for r in rows])
    n = len(df)
    if n < 260:
        return {"error": f"only {n} candles"}

    trades = []
    start_idx = 250
    end_idx = n - max(HORIZONS.values()) - 1

    for i in range(start_idx, end_idx + 1):
        try:
            sub_df = df.iloc[:i + 1].reset_index(drop=True)
            ind = compute_indicators(sub_df, symbol, timeframe)
        except Exception:
            continue

        strat = evaluate_strategy(ind)
        signal = strat["signal"]
        confidence = strat["confidence"]

        if signal == "neutral" or confidence < confidence_threshold:
            continue

        risk = compute_position(ind, signal, confidence)
        if not risk:
            continue

        trade = _simulate_trade(
            df, i, signal, confidence,
            risk["stop_loss"], risk["take_profit"], timeframe,
        )
        if trade:
            trade["signal"] = signal
            trade["confidence"] = confidence
            trade["position_pct"] = risk["position_size_pct"]
            trades.append(trade)

    if not trades:
        return {"symbol": symbol, "timeframe": timeframe, "trades": 0,
                "win_rate": None, "total_pnl_pct": 0.0}

    pnls = [t["pnl_pct"] for t in trades]
    pos_sizes = [t["position_pct"] / 100 for t in trades]

    # position-weighted pnls (as % of account)
    weighted_pnls = [p * ps for p, ps in zip(pnls, pos_sizes)]

    wins = [p for p in weighted_pnls if p > 0]
    losses = [p for p in weighted_pnls if p <= 0]
    win_rate = len(wins) / len(weighted_pnls) * 100

    # proper compounding of equity (start at 1.0)
    equity = np.cumprod([1.0] + [1 + p / 100 for p in weighted_pnls])
    total_return_pct = (equity[-1] - 1.0) * 100

    # proper max drawdown
    peak = np.maximum.accumulate(equity)
    drawdown = (peak - equity) / peak * 100
    max_dd = float(np.max(drawdown)) if len(drawdown) > 1 else 0.0

    avg_win = float(np.mean(wins)) if wins else 0.0
    avg_loss = float(np.mean(losses)) if losses else 0.0
    profit_factor = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else None

    sharpe = 0.0
    if len(weighted_pnls) > 1:
        sharpe = float(np.mean(weighted_pnls) / (np.std(weighted_pnls) + 1e-9) * np.sqrt(len(weighted_pnls)))

    exit_counts = {"horizon": 0, "stop": 0, "target": 0}
    for t in trades:
        exit_counts[t["exit_reason"]] += 1

    return {
        "symbol": symbol, "timeframe": timeframe,
        "trades": len(trades),
        "win_rate": round(win_rate, 1),
        "total_pnl_pct": round(total_return_pct, 2),
        "avg_win_pct": round(avg_win, 3),
        "avg_loss_pct": round(avg_loss, 3),
        "profit_factor": round(profit_factor, 2) if profit_factor else None,
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe": round(sharpe, 2),
        "exit_reasons": exit_counts,
    }


def run_all(confidence_threshold=MIN_CONFIDENCE):
    results = []
    for symbol in SYMBOLS:
        for tf in TIMEFRAMES:
            logger.info(f"backtesting {symbol} {tf}...")
            res = backtest_symbol_timeframe(symbol, tf, confidence_threshold=confidence_threshold)
            results.append(res)
    return results


def print_report(results):
    print("\n" + "=" * 85)
    print(f"{'Symbol':<12} {'TF':<5} {'Trades':>7} {'Win%':>7} {'Return%':>9} {'PF':>6} {'MaxDD%':>8} {'Sharpe':>7}")
    print("-" * 85)
    for r in results:
        if "error" in r:
            print(f"{r.get('symbol', '?'):<12} {r.get('timeframe', '?'):<5}  ERROR: {r['error']}")
            continue
        print(
            f"{r['symbol']:<12} {r['timeframe']:<5} "
            f"{r['trades']:>7} {str(r['win_rate']):>7} "
            f"{r['total_pnl_pct']:>9.2f} "
            f"{str(r['profit_factor']):>6} "
            f"{r['max_drawdown_pct']:>8.2f} "
            f"{r['sharpe']:>7.2f}"
        )
    print("=" * 85)


if __name__ == "__main__":
    results = run_all()
    print_report(results)
    with open("backtest_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print("\nSaved to backtest_results.json")