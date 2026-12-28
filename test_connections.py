"""تست اتصال به Toobit و cryptocurrency.cv"""
import ccxt
import requests

def test_toobit():
    print("🔌 test Toobit...")
    try:
        ex = ccxt.toobit({"enableRateLimit": True})
        ticker = ex.fetch_ticker("BTC/USDT")
        print(f"✅ BTC/USDT Latest Bitcoin price {ticker['last']} USDT")
        ohlcv = ex.fetch_ohlcv("BTC/USDT", timeframe="1h", limit=5)
        print(f"✅ {len(ohlcv)} 1-hour candle received. Latest: {ohlcv[-1]}")
    except Exception as e:
        print(f"❌  error in  Toobit: {type(e).__name__}: {e}")

def test_news():
    print()
    print("📰 test cryptocurrency.cv...")
    try:
        r = requests.get("https://cryptocurrency.cv/api/news?limit=3", timeout=15)
        r.raise_for_status()
        data = r.json()
        articles = data.get("articles", [])
        print(f"✅ {len(articles)} News received:")
        for a in articles:
            print(f"   - {a.get('title', '?')[:70]} | {a.get('source', '?')}")
    except Exception as e:
        print(f"❌ Error in the news: {type(e).__name__}: {e}")

if __name__ == "__main__":
    test_toobit()
    test_news()