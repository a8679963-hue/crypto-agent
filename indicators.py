"""
indicators.py -- Technical indicators computed from stored price data.
"""
import time
import json
import pandas as pd
import ta
from loguru import logger

from database import get_recent_prices

MIN_CANDLES = 250  # bumped from 100 for EMA200
TF_SECONDS = {"1h": 3600, "4h": 14400, "1d": 86400}
EMA_SHORT = 20
EMA_LONG = 50
EMA_VERY_LONG = 200
TREND_SPREAD_STRONG = 1.0
TREND_SPREAD_WEAK = 0.1
TREND_SLOPE_STRONG = 0.1
TREND_SLOPE_WEAK = 0.05
BB_SQUEEZE_BW = 2.0
VOL_LOW = 1.0
VOL_HIGH = 3.0


def _now_ms() -> int:
    return int(time.time() * 1000)


def _safe_last(series: pd.Series):
    if series is None or len(series) == 0:
        return None
    v = series.iloc[-1]
    return None if pd.isna(v) else float(v)


def _slope_pct(series: pd.Series, lookback: int = 5):
    if series is None or len(series) < lookback + 1:
        return None
    cur, prev = series.iloc[-1], series.iloc[-1 - lookback]
    if pd.isna(cur) or pd.isna(prev) or prev == 0:
        return None
    return float((cur - prev) / prev * 100)


def _compute_ichimoku(df, last_close):
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    tenkan = (high.rolling(9).max() + low.rolling(9).min()) / 2
    kijun = (high.rolling(26).max() + low.rolling(26).min()) / 2
    senkou_a = ((tenkan + kijun) / 2).shift(26)
    senkou_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)

    tenkan_v, kijun_v = _safe_last(tenkan), _safe_last(kijun)
    sa, sb = _safe_last(senkou_a), _safe_last(senkou_b)

    cloud_top = max(sa, sb) if sa is not None and sb is not None else None
    cloud_bottom = min(sa, sb) if sa is not None and sb is not None else None

    cloud_position = "unknown"
    if cloud_top and cloud_bottom and last_close:
        if last_close > cloud_top:
            cloud_position = "above"
        elif last_close < cloud_bottom:
            cloud_position = "below"
        else:
            cloud_position = "inside"

    tk_cross = "unknown"
    if tenkan_v is not None and kijun_v is not None:
        if tenkan_v > kijun_v:
            tk_cross = "bullish"
        elif tenkan_v < kijun_v:
            tk_cross = "bearish"
        else:
            tk_cross = "flat"

    return {
        "tenkan": tenkan_v, "kijun": kijun_v,
        "senkou_a": sa, "senkou_b": sb,
        "cloud_top": cloud_top, "cloud_bottom": cloud_bottom,
        "cloud_position": cloud_position,
        "tk_cross": tk_cross,
    }


def _compute_volume(df):
    vol = df["volume"].astype(float)
    if len(vol) < 20:
        return {"current": _safe_last(vol), "ma20": None, "ratio": None, "trend": "unknown"}
    ma20 = _safe_last(vol.rolling(20).mean())
    current = _safe_last(vol)
    ratio = current / ma20 if current is not None and ma20 and ma20 > 0 else None
    trend = "unknown"
    if len(vol) >= 5 and ma20 and ma20 > 0:
        recent = float(vol.tail(5).mean())
        if recent > ma20 * 1.2:
            trend = "rising"
        elif recent < ma20 * 0.8:
            trend = "falling"
        else:
            trend = "stable"
    return {"current": current, "ma20": ma20, "ratio": ratio, "trend": trend}


def compute_indicators(df: pd.DataFrame, symbol: str, timeframe: str) -> dict:
    if timeframe not in TF_SECONDS:
        raise ValueError(f"unsupported timeframe: {timeframe}")

    now_ms = _now_ms()
    tf_ms = TF_SECONDS[timeframe] * 1000

    original_last_ts = int(df["timestamp"].iloc[-1])
    original_last_closed = now_ms >= original_last_ts + tf_ms
    if not original_last_closed:
        df = df.iloc[:-1].reset_index(drop=True)

    if len(df) < MIN_CANDLES:
        raise ValueError(f"{symbol} {timeframe}: only {len(df)} candles, need >= {MIN_CANDLES}")

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    last_close = float(close.iloc[-1])

    rsi_series = ta.momentum.RSIIndicator(close=close, window=14).rsi()
    macd_ind = ta.trend.MACD(close=close, window_slow=26, window_fast=12, window_sign=9)
    macd_line, macd_signal, macd_hist = macd_ind.macd(), macd_ind.macd_signal(), macd_ind.macd_diff()

    ema20_s = ta.trend.EMAIndicator(close=close, window=EMA_SHORT).ema_indicator()
    ema50_s = ta.trend.EMAIndicator(close=close, window=EMA_LONG).ema_indicator()
    ema200_s = ta.trend.EMAIndicator(close=close, window=EMA_VERY_LONG).ema_indicator()

    ema20 = _safe_last(ema20_s)
    ema50 = _safe_last(ema50_s)
    ema200 = _safe_last(ema200_s)
    slope_20 = _slope_pct(ema20_s, 5)
    slope_50 = _slope_pct(ema50_s, 5)
    slope_200 = _slope_pct(ema200_s, 5)

    spread_pct = (ema20 - ema50) / ema50 * 100 if ema20 and ema50 else None
    spread_50_200_pct = (ema50 - ema200) / ema200 * 100 if ema50 and ema200 else None

    trend_long = "unknown"
    if ema50 is not None and ema200 is not None:
        if ema50 > ema200:
            trend_long = "bullish"
        elif ema50 < ema200:
            trend_long = "bearish"
        else:
            trend_long = "flat"

    price_vs_ema200_pct = (last_close - ema200) / ema200 * 100 if ema200 not in (None, 0) else None

    trend_strength = "unknown"
    trend_score = None
    if spread_pct is not None and slope_20 is not None:
        if abs(spread_pct) < TREND_SPREAD_WEAK and abs(slope_20) < TREND_SLOPE_WEAK:
            trend_score, trend_strength = 0.0, "sideways"
        else:
            score = (spread_pct / 2.0) * 0.6 + (slope_20 / 0.3) * 0.4
            if spread_pct * slope_20 < 0:
                score = max(-0.3, min(0.3, score))
            trend_score = max(-1.0, min(1.0, score))
            if trend_score > 0.5:
                trend_strength = "strong_up"
            elif trend_score > 0.1:
                trend_strength = "weak_up"
            elif trend_score >= -0.1:
                trend_strength = "sideways"
            elif trend_score >= -0.5:
                trend_strength = "weak_down"
            else:
                trend_strength = "strong_down"

    bb = ta.volatility.BollingerBands(close=close, window=20, window_dev=2)
    bb_u, bb_m, bb_l = _safe_last(bb.bollinger_hband()), _safe_last(bb.bollinger_mavg()), _safe_last(bb.bollinger_lband())
    percent_b = bandwidth_pct = squeeze = None
    if bb_u and bb_l and bb_m:
        if bb_u != bb_l:
            percent_b = (last_close - bb_l) / (bb_u - bb_l)
        if bb_m != 0:
            bandwidth_pct = (bb_u - bb_l) / bb_m * 100
            squeeze = bandwidth_pct < BB_SQUEEZE_BW

    atr_s = ta.volatility.AverageTrueRange(high=high, low=low, close=close, window=14).average_true_range()
    atr = _safe_last(atr_s)
    atr_pct = regime = None
    if atr is not None and last_close != 0:
        atr_pct = atr / last_close * 100
        regime = "low" if atr_pct < VOL_LOW else ("high" if atr_pct >= VOL_HIGH else "normal")

    returns = close.pct_change().tail(20)
    realized_vol = float(returns.std() * 100) if len(returns.dropna()) >= 10 else None

    ichimoku = _compute_ichimoku(df, last_close)
    volume_info = _compute_volume(df)

    last_closed_ts_ms = int(df["timestamp"].iloc[-1])
    age_ms = now_ms - (last_closed_ts_ms + tf_ms)
    is_stale = age_ms > tf_ms

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "last_close": last_close,
        "rsi": _safe_last(rsi_series),
        "macd": {"line": _safe_last(macd_line), "signal": _safe_last(macd_signal), "histogram": _safe_last(macd_hist)},
        "ema": {
            "ema20": ema20, "ema50": ema50, "ema200": ema200,
            "spread_pct": spread_pct, "spread_50_200_pct": spread_50_200_pct,
            "slope_20": slope_20, "slope_50": slope_50, "slope_200": slope_200,
            "trend_strength": trend_strength, "trend_score": trend_score,
            "trend_long": trend_long, "price_vs_ema200_pct": price_vs_ema200_pct,
        },
        "bollinger": {"upper": bb_u, "middle": bb_m, "lower": bb_l, "percent_b": percent_b, "bandwidth_pct": bandwidth_pct, "squeeze": squeeze},
        "volatility": {"atr_14": atr, "atr_pct": atr_pct, "realized_vol_20": realized_vol, "regime": regime},
        "ichimoku": ichimoku,
        "volume": volume_info,
        "meta": {
            "last_candle_ts": last_closed_ts_ms,
            "data_age_seconds": age_ms // 1000,
            "is_stale": is_stale,
            "candles_used": len(df),
            "dropped_incomplete_candle": not original_last_closed,
        },
    }


def compute_for_symbol(symbol: str, timeframe: str, limit: int = 500) -> dict:
    rows = get_recent_prices(symbol, timeframe, limit=limit)
    if not rows:
        raise ValueError(f"{symbol} {timeframe}: no prices in DB")
    df = pd.DataFrame([dict(r) for r in rows])
    return compute_indicators(df, symbol, timeframe)


if __name__ == "__main__":
    for symbol in ["BTC/USDT", "ETH/USDT", "XRP/USDT", "SOL/USDT", "DOT/USDT"]:
        for tf in ["1h", "4h", "1d"]:
            print(f"\n=== {symbol} {tf} ===")
            try:
                print(json.dumps(compute_for_symbol(symbol, tf), indent=2, default=str))
            except Exception as e:
                logger.error(f"failed: {type(e).__name__}: {e}")