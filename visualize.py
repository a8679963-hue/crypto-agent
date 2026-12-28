"""
visualize.py -- Matplotlib charts for the crypto agent.

Usage:
  python visualize.py price BTC/USDT 1h
  python visualize.py price ETH/USDT 4h --limit 300
  python visualize.py backtest
"""
import argparse
import json
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt

from database import get_recent_prices

CHARTS_DIR = Path("charts")
CHARTS_DIR.mkdir(exist_ok=True)


def plot_price(symbol, timeframe, limit=200):
    rows = get_recent_prices(symbol, timeframe, limit=limit)
    if not rows:
        print(f"No data for {symbol} {timeframe}")
        return

    df = pd.DataFrame([dict(r) for r in rows])
    df["dt"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.set_index("dt")

    fig, axes = plt.subplots(
        4, 1, figsize=(14, 10), sharex=True,
        gridspec_kw={"height_ratios": [3, 1, 1, 1]},
    )

    ax = axes[0]
    ax.plot(df.index, df["close"], label="Close", color="black", lw=1.2)
    ax.plot(df.index, df["close"].ewm(span=20).mean(), label="EMA20", color="orange", alpha=0.8)
    ax.plot(df.index, df["close"].ewm(span=50).mean(), label="EMA50", color="blue", alpha=0.8)
    ax.plot(df.index, df["close"].ewm(span=200).mean(), label="EMA200", color="red", alpha=0.8)

    mid = df["close"].rolling(20).mean()
    std = df["close"].rolling(20).std()
    ax.fill_between(df.index, mid - 2 * std, mid + 2 * std,
                    alpha=0.08, color="blue", label="BB (20,2)")

    ax.set_title(f"{symbol} {timeframe} — last {len(df)} candles", fontsize=12)
    ax.legend(loc="upper left", fontsize=8, ncol=3)
    ax.grid(True, alpha=0.3)
    ax.set_ylabel("Price")

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rsi = 100 - 100 / (1 + gain / loss)

    ax = axes[1]
    ax.plot(df.index, rsi, color="purple", lw=1)
    ax.axhline(70, color="red", ls="--", alpha=0.5)
    ax.axhline(30, color="green", ls="--", alpha=0.5)
    ax.axhline(50, color="gray", ls=":", alpha=0.3)
    ax.set_ylabel("RSI(14)")
    ax.set_ylim(0, 100)
    ax.grid(True, alpha=0.3)

    ema12 = df["close"].ewm(span=12).mean()
    ema26 = df["close"].ewm(span=26).mean()
    macd = ema12 - ema26
    signal_line = macd.ewm(span=9).mean()
    hist = macd - signal_line

    ax = axes[2]
    ax.bar(df.index, hist, color=["green" if x > 0 else "red" for x in hist],
           alpha=0.5, width=0.015)
    ax.plot(df.index, macd, label="MACD", color="blue", lw=1)
    ax.plot(df.index, signal_line, label="Signal", color="orange", lw=1)
    ax.axhline(0, color="black", lw=0.5)
    ax.set_ylabel("MACD")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(True, alpha=0.3)

    ax = axes[3]
    ax.bar(df.index, df["volume"], color="gray", alpha=0.5, width=0.015)
    ax.set_ylabel("Volume")
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    out = CHARTS_DIR / f"price_{symbol.replace('/', '_')}_{timeframe}.png"
    plt.savefig(out, dpi=120, bbox_inches="tight")
    plt.close()
    print(f"✅ Saved: {out}")
    print(f"   Last close: {df['close'].iloc[-1]:.2f}")
    print(f"   RSI: {rsi.iloc[-1]:.1f}")


def plot_backtest():
    p = Path("backtest_results.json")
    if not p.exists():
        print("Run 'python backtest.py' first.")
        return

    results = json.loads(p.read_text(encoding="utf-8"))
    valid = [r for r in results if "error" not in r and r.get("total_pnl_pct") is not None]
    if not valid:
        print("No valid results.")
        return

    valid.sort(key=lambda r: r.get("sharpe") or 0, reverse=True)
    labels = [f"{r['symbol'].replace('/USDT', '')}\n{r['timeframe']}" for r in valid]

    fig, axes = plt.subplots(1, 2, figsize=(15, 6))

    ax = axes[0]
    returns = [r.get("total_pnl_pct", r.get("total_return_pct", 0)) for r in valid]
    colors = ["#2ca02c" if x > 0 else "#d62728" for x in returns]
    ax.bar(range(len(labels)), returns, color=colors, alpha=0.85)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=8, rotation=45)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("Total Return % (sorted by Sharpe)")
    ax.set_ylabel("Return %")
    ax.grid(True, alpha=0.3, axis="y")

    ax = axes[1]
    sharpes = [r.get("sharpe") or 0 for r in valid]
    colors = ["#2ca02c" if x > 0 else "#d62728" for x in sharpes]
    ax.bar(range(len(labels)), sharpes, color=colors, alpha=0.85)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=8, rotation=45)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("Sharpe Ratio")
    ax.set_ylabel("Sharpe")
    ax.grid(True, alpha=0.3, axis="y")

    plt.tight_layout()
    out = CHARTS_DIR / "backtest_summary.png"
    plt.savefig(out, dpi=120, bbox_inches="tight")
    plt.close()
    print(f"✅ Saved: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["price", "backtest"])
    parser.add_argument("symbol", nargs="?", default="BTC/USDT")
    parser.add_argument("timeframe", nargs="?", default="1h")
    parser.add_argument("--limit", type=int, default=200)
    args = parser.parse_args()

    if args.cmd == "price":
        plot_price(args.symbol, args.timeframe, args.limit)
    elif args.cmd == "backtest":
        plot_backtest()