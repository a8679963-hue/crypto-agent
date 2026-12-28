"""report.py -- Print latest analyses with strategy breakdown."""
import json
from database import get_conn
from position_sizing import compute_position

EMOJI = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}


def print_latest(limit=10):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM analyses ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    if not rows:
        print("No analyses yet. Run: python run.py --all")
        return
    for r in rows:
        ind = json.loads(r["indicators_json"]) if r["indicators_json"] else {}
        strat = json.loads(r["strategy_json"]) if r["strategy_json"] else None
        risk = compute_position(ind, r["signal"], r["confidence"])
        emoji = EMOJI.get(r["signal"], "⚪")

        print(f"{emoji} #{r['id']} {r['symbol']} {r['timeframe']}: "
              f"{r['signal']} ({r['confidence']:.0%})")

        if strat:
            print(f"   Score: {strat.get('score')} | Layers:")
            for name, layer in (strat.get("layers") or {}).items():
                d = layer.get("direction", 0)
                arrow = "▲" if d > 0 else ("▼" if d < 0 else "●")
                print(f"     {name:7s} {arrow} {d:+.2f} (w={layer.get('weight')}): {layer.get('reason')}")
            for w in strat.get("warnings", []):
                print(f"     ⚠️  {w}")

        msg = (r["llm_message"] or "").strip().replace("\n", " ")
        if msg:
            print(f"   💬 {msg[:220]}")

        if risk:
            print(f"   📊 Position: {risk['position_size_pct']}% of account")
            print(f"   🛑 Stop: {risk['stop_loss']}  (-{risk['stop_distance_pct']}%)")
            print(f"   🎯 Target: {risk['take_profit']}  (R:R {risk['risk_reward_ratio']}:1)")
        else:
            print("   📊 No trade")

        if r["evaluated_at"]:
            mark = "✅" if r["was_correct"] else "❌"
            print(f"   {mark} Evaluated: move {r['actual_move']:+.2f}%")
        print()


if __name__ == "__main__":
    print_latest(limit=10)