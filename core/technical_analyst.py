import pandas as pd
import numpy as np
from typing import Dict, Any, Optional

class TechnicalAnalyst:
    """Computes technical indicators, chart patterns, and generates technical scores."""

    @staticmethod
    def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
        """Calculates Relative Strength Index using Wilder's EMA smoothing."""
        delta = series.diff()
        gain = delta.clip(lower=0.0)
        loss = (-delta).clip(lower=0.0)
        avg_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
        avg_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
        rs = avg_gain / (avg_loss + 1e-9)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        return rsi

    @staticmethod
    def latest_wilder_rsi(series: pd.Series, period: int = 14) -> float:
        """Returns the latest Wilder RSI(period) value rounded to 1 decimal place."""
        if series is None or len(series) < period + 2:
            return 50.0
        rsi_series = TechnicalAnalyst.calculate_rsi(series, period=period)
        val = rsi_series.iloc[-1]
        if pd.isna(val):
            return 50.0
        return round(float(val), 1)

    @staticmethod
    def compute_buy_sell_share(open_p: float, high_p: float, low_p: float, close_p: float) -> float:
        """
        Estimates per-candle buying volume share (0.05..0.95) blending close-in-range
        location (65%) with candle open-to-close direction (35%).
        """
        rng = max(float(high_p) - float(low_p), 1e-6)
        close_pos = max(0.0, min(1.0, (float(close_p) - float(low_p)) / rng))
        body_dir = 1.0 if close_p > open_p else (0.0 if close_p < open_p else 0.5)
        return max(0.05, min(0.95, 0.65 * close_pos + 0.35 * body_dir))

    @staticmethod
    def compute_up_down_volume_ratio(df: pd.DataFrame, window: int = 20) -> float:
        """Computes Up-Day Volume / Down-Day Volume ratio (Accumulation >= 1.25x)."""
        if df is None or len(df) < 5 or 'Close' not in df.columns or 'Volume' not in df.columns:
            return 1.0
        tail = df.tail(window + 1).copy()
        diff = tail['Close'].diff()
        up_vol = float(tail.loc[diff > 0, 'Volume'].sum())
        down_vol = float(tail.loc[diff < 0, 'Volume'].sum())
        if down_vol <= 0:
            return 2.5 if up_vol > 0 else 1.0
        return round(min(up_vol / down_vol, 5.0), 2)

    @staticmethod
    def compute_volume_price_action(df: pd.DataFrame) -> Dict[str, Any]:
        """
        Analyzes daily OHLCV to detect increasing buying volume (5D vs 20D),
        Pocket Pivots, VCP volatility contraction, closing strength, and price-action
        accumulation patterns, plus compact 30-bar buy/sell volume history.
        """
        default_res = {
            "avg_vol_20d": 0,
            "rvol_today": 1.0,
            "vol_surge_5d": 1.0,
            "buy_share_5d_pct": 50.0,
            "buy_share_20d_pct": 50.0,
            "buy_share_delta_pct": 0.0,
            "buying_vol_increase_pct": 0.0,
            "up_down_vol_ratio": 1.0,
            "pocket_pivot": False,
            "closing_strength_pct": 50.0,
            "vcp_tight_ratio": 1.0,
            "price_action_pattern": "⏳ Base Building",
            "volume_price_score": 5.0,
            "accumulation_signal": "⚪ Neutral / Base",
            "vpa_bars": [],
        }
        if df is None or len(df) < 12:
            return default_res

        work = df.tail(90).copy().reset_index(drop=True)
        opens = work["Open"].astype(float).tolist()
        highs = work["High"].astype(float).tolist()
        lows = work["Low"].astype(float).tolist()
        closes = work["Close"].astype(float).tolist()
        vols = work["Volume"].fillna(0).astype(float).tolist()
        ema20_s = work["Close"].astype(float).ewm(span=20, adjust=False).mean()
        ema50_s = work["Close"].astype(float).ewm(span=50, adjust=False).mean()
        vol_ma20_s = work["Volume"].fillna(0).astype(float).rolling(20, min_periods=5).mean().bfill()

        buy_vols: list = []
        sell_vols: list = []
        buy_shares: list = []
        for o, h, l, c, v in zip(opens, highs, lows, closes, vols):
            bs = TechnicalAnalyst.compute_buy_sell_share(o, h, l, c)
            buy_shares.append(bs)
            buy_vols.append(v * bs)
            sell_vols.append(v * (1.0 - bs))

        n = len(work)
        w20 = min(20, n)
        w5 = min(5, n)
        avg_vol_20 = max(float(np.mean(vols[-w20:])), 1.0)
        avg_buy_5 = float(np.mean(buy_vols[-w5:]))
        avg_buy_20 = max(float(np.mean(buy_vols[-w20:])), 1.0)
        buying_vol_inc_pct = round(max(-90.0, min(400.0, ((avg_buy_5 / avg_buy_20) - 1.0) * 100.0)), 1)

        tot_5 = max(sum(vols[-w5:]), 1.0)
        tot_20 = max(sum(vols[-w20:]), 1.0)
        buy_share_5_pct = round((sum(buy_vols[-w5:]) / tot_5) * 100.0, 1)
        buy_share_20_pct = round((sum(buy_vols[-w20:]) / tot_20) * 100.0, 1)
        buy_share_delta = round(buy_share_5_pct - buy_share_20_pct, 1)

        rvol_today = round(float(vols[-1] / avg_vol_20), 2)
        vol_surge_5d = round(float(max(vols[-w5:]) / avg_vol_20), 2)
        up_down_vol = TechnicalAnalyst.compute_up_down_volume_ratio(work, window=min(20, n - 1))

        last_rng = max(highs[-1] - lows[-1], 1e-6)
        close_strength = round(max(0.0, min(100.0, ((closes[-1] - lows[-1]) / last_rng) * 100.0)), 1)

        # Pocket Pivot check across recent 3 bars against prior 10 sessions' max down volume
        pocket_pivot = False
        for k in range(max(1, n - 3), n):
            if closes[k] > closes[k - 1] and vols[k] > avg_vol_20:
                down_vols_10 = [
                    vols[j] for j in range(max(1, k - 10), k)
                    if closes[j] < closes[j - 1]
                ]
                max_down_v = max(down_vols_10) if down_vols_10 else 0.0
                if vols[k] > max_down_v and vols[k] > 0:
                    pocket_pivot = True
                    break

        cmp = closes[-1]
        ema20 = float(ema20_s.iloc[-1])
        ema50 = float(ema50_s.iloc[-1])
        high_20_prev = max(highs[max(0, n - 21):max(1, n - 1)])
        r10 = (max(highs[-min(10, n):]) - min(lows[-min(10, n):])) / max(cmp, 1e-6)
        r30 = (max(highs[-min(30, n):]) - min(lows[-min(30, n):])) / max(cmp, 1e-6)
        vcp_ratio = round(r10 / max(r30, 1e-6), 2)

        if cmp >= high_20_prev * 0.985 and max(rvol_today, vol_surge_5d) >= 1.3 and buying_vol_inc_pct >= 12.0 and close_strength >= 52.0:
            pattern = "🔥 High-Vol Breakout"
        elif pocket_pivot and buying_vol_inc_pct >= 5.0:
            pattern = "⚡ Pocket Pivot Surge"
        elif vcp_ratio <= 0.72 and cmp >= ema20 * 0.97 and up_down_vol >= 1.15:
            pattern = "🧲 VCP Tight Coiling"
        elif ema20 >= ema50 * 0.99 and abs(cmp - ema20) / max(cmp, 1e-6) <= 0.04 and buy_share_5_pct >= 52.0:
            pattern = "🎯 Pullback Accumulation"
        elif cmp >= ema20 >= ema50:
            pattern = "📈 Stage-2 Uptrend"
        else:
            pattern = "⏳ Base Building"

        score = 3.2
        if buying_vol_inc_pct >= 40.0:
            score += 2.2
        elif buying_vol_inc_pct >= 15.0:
            score += 1.6
        elif buying_vol_inc_pct > 0.0:
            score += 0.8

        if up_down_vol >= 1.5:
            score += 1.4
        elif up_down_vol >= 1.2:
            score += 0.9
        elif up_down_vol <= 0.75:
            score -= 0.9

        if pocket_pivot:
            score += 1.0
        if max(rvol_today, vol_surge_5d) >= 1.4:
            score += 0.8
        if buy_share_5_pct >= 60.0 and buy_share_delta >= 2.0:
            score += 0.7
        if cmp >= ema20 >= ema50:
            score += 0.8
        elif cmp >= ema50:
            score += 0.4
        if close_strength >= 65.0:
            score += 0.4
        vpa_score = round(max(1.0, min(10.0, score)), 1)

        if vpa_score >= 7.2 and buying_vol_inc_pct >= 15.0:
            accum_sig = "🟢 Strong Buying Surge"
        elif buying_vol_inc_pct >= 5.0 or up_down_vol >= 1.2:
            accum_sig = "🟡 Rising Buy Volume"
        elif up_down_vol <= 0.75 and buying_vol_inc_pct < -5.0:
            accum_sig = "🔴 Distribution Pressure"
        else:
            accum_sig = "⚪ Neutral / Base"

        bars = []
        dates = work["Date"].tolist() if "Date" in work.columns else [str(i) for i in range(n)]
        start_b = max(0, n - 30)
        for idx in range(start_b, n):
            d_str = str(dates[idx])[:10]
            bars.append({
                "date": d_str,
                "open": round(opens[idx], 2),
                "high": round(highs[idx], 2),
                "low": round(lows[idx], 2),
                "close": round(closes[idx], 2),
                "volume": int(vols[idx]),
                "buy_vol": int(buy_vols[idx]),
                "sell_vol": int(sell_vols[idx]),
                "buy_pct": round(buy_shares[idx] * 100.0, 1),
                "vol_ma20": int(vol_ma20_s.iloc[idx]),
                "ema20": round(float(ema20_s.iloc[idx]), 2),
            })

        return {
            "avg_vol_20d": int(avg_vol_20),
            "rvol_today": rvol_today,
            "vol_surge_5d": vol_surge_5d,
            "buy_share_5d_pct": buy_share_5_pct,
            "buy_share_20d_pct": buy_share_20_pct,
            "buy_share_delta_pct": buy_share_delta,
            "buying_vol_increase_pct": buying_vol_inc_pct,
            "up_down_vol_ratio": up_down_vol,
            "pocket_pivot": pocket_pivot,
            "closing_strength_pct": close_strength,
            "vcp_tight_ratio": vcp_ratio,
            "price_action_pattern": pattern,
            "volume_price_score": vpa_score,
            "accumulation_signal": accum_sig,
            "vpa_bars": bars,
        }

    @staticmethod
    def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Calculates Average True Range."""
        high = df['High']
        low = df['Low']
        close_prev = df['Close'].shift(1)
        tr1 = high - low
        tr2 = (high - close_prev).abs()
        tr3 = (low - close_prev).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.rolling(window=period).mean()

    def analyze(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Performs full technical audit on historical OHLCV data."""
        if df.empty or len(df) < 30:
            return {
                "score": 0.0,
                "status": "Insufficient historical data for technical analysis",
                "signals": []
            }

        df = df.copy()
        close = df['Close']
        high = df['High']
        low = df['Low']
        volume = df['Volume']

        # Moving Averages
        df['EMA_20'] = close.ewm(span=20, adjust=False).mean()
        df['EMA_50'] = close.ewm(span=50, adjust=False).mean()
        df['EMA_200'] = close.ewm(span=200, adjust=False).mean() if len(df) >= 200 else close.ewm(span=len(df), adjust=False).mean()

        # RSI
        df['RSI'] = self.calculate_rsi(close, 14)

        # MACD
        ema_12 = close.ewm(span=12, adjust=False).mean()
        ema_26 = close.ewm(span=26, adjust=False).mean()
        df['MACD'] = ema_12 - ema_26
        df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
        df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']

        # Bollinger Bands (20, 2)
        df['BB_Mid'] = close.rolling(window=20).mean()
        bb_std = close.rolling(window=20).std()
        df['BB_Upper'] = df['BB_Mid'] + (2 * bb_std)
        df['BB_Lower'] = df['BB_Mid'] - (2 * bb_std)

        # Volume
        df['Vol_SMA20'] = volume.rolling(window=20).mean()

        # ATR
        df['ATR'] = self.calculate_atr(df, 14)

        # Current Values
        cmp = float(close.iloc[-1])
        ema20 = float(df['EMA_20'].iloc[-1])
        ema50 = float(df['EMA_50'].iloc[-1])
        ema200 = float(df['EMA_200'].iloc[-1])
        rsi = float(df['RSI'].iloc[-1]) if not pd.isna(df['RSI'].iloc[-1]) else 50.0
        macd = float(df['MACD'].iloc[-1])
        macd_signal = float(df['MACD_Signal'].iloc[-1])
        macd_hist = float(df['MACD_Hist'].iloc[-1])
        vol_curr = float(volume.iloc[-1])
        vol_avg20 = float(df['Vol_SMA20'].iloc[-1]) if not pd.isna(df['Vol_SMA20'].iloc[-1]) else vol_curr
        atr = float(df['ATR'].iloc[-1]) if not pd.isna(df['ATR'].iloc[-1]) else (cmp * 0.02)

        # Pivot Points calculation
        prev_high = float(high.iloc[-2]) if len(df) >= 2 else float(high.iloc[-1])
        prev_low = float(low.iloc[-2]) if len(df) >= 2 else float(low.iloc[-1])
        prev_close = float(close.iloc[-2]) if len(df) >= 2 else cmp
        pivot = (prev_high + prev_low + prev_close) / 3.0
        r1 = (2 * pivot) - prev_low
        s1 = (2 * pivot) - prev_high
        r2 = pivot + (prev_high - prev_low)
        s2 = pivot - (prev_high - prev_low)

        # Signal evaluation & Scoring (0 to 10 scale)
        tech_points = 0
        max_points = 10
        bullish_signals = []
        bearish_signals = []

        # 1. Moving Average Alignment
        if cmp > ema20:
            tech_points += 1.5
            bullish_signals.append("Price trading above 20-Day EMA (Short-term Bullish)")
        else:
            bearish_signals.append("Price trading below 20-Day EMA")

        if ema20 > ema50:
            tech_points += 1.5
            bullish_signals.append("20 EMA above 50 EMA (Medium-term Bullish Trend)")
        
        if cmp > ema200:
            tech_points += 2.0
            bullish_signals.append("Price above 200-Day EMA (Long-term Bull Market structure)")
        else:
            bearish_signals.append("Price below 200-Day EMA (Macro Bearish)")

        # 2. RSI Evaluation
        if 50 <= rsi <= 68:
            tech_points += 2.0
            bullish_signals.append(f"RSI at {rsi:.1f} in optimal bullish expansion territory (50-68)")
        elif rsi > 70:
            tech_points += 0.5
            bearish_signals.append(f"RSI at {rsi:.1f} indicates Overbought zone (consolidation risk)")
        elif rsi < 35:
            tech_points += 0.5
            bullish_signals.append(f"RSI at {rsi:.1f} indicates deep oversold (potential reversal bounce)")
        else:
            tech_points += 1.0

        # 3. MACD Evaluation
        if macd > macd_signal and macd_hist > 0:
            tech_points += 1.5
            bullish_signals.append("MACD Bullish Crossover above signal line with positive momentum")
        elif macd < macd_signal:
            bearish_signals.append("MACD Bearish Crossover below signal line")

        # 4. Volume Confirmation + Institutional Up/Down Volume Accumulation
        vol_ratio = vol_curr / (vol_avg20 + 1e-6)
        up_down_vol_ratio = self.compute_up_down_volume_ratio(df, window=20)
        if vol_ratio >= 1.5 and cmp > df['Close'].iloc[-2]:
            tech_points += 1.5
            bullish_signals.append(f"Volume Surge: {vol_ratio:.2f}x of 20-day average volume on green candle")
        elif vol_ratio >= 1.0:
            tech_points += 0.5
        if up_down_vol_ratio >= 1.35:
            tech_points += 0.5
            bullish_signals.append(f"Institutional Accumulation: Up/Down Vol Ratio {up_down_vol_ratio:.2f}x")
        elif up_down_vol_ratio <= 0.70:
            bearish_signals.append(f"Distribution Pressure: Up/Down Vol Ratio {up_down_vol_ratio:.2f}x")

        final_tech_score = min(round(tech_points, 1), 10.0)

        # Computed Price Targets and Dynamic Stop-Loss
        stop_loss = round(cmp - (1.5 * atr), 2)
        target_1 = round(cmp + (2.0 * atr), 2)
        target_2 = round(cmp + (3.5 * atr), 2)
        risk_per_share = round(cmp - stop_loss, 2)
        reward_per_share = round(target_1 - cmp, 2)
        risk_reward_ratio = round(reward_per_share / (risk_per_share + 1e-6), 2)

        return {
            "score": final_tech_score,
            "rsi": round(rsi, 2),
            "ema_20": round(ema20, 2),
            "ema_50": round(ema50, 2),
            "ema_200": round(ema200, 2),
            "macd": round(macd, 2),
            "macd_signal": round(macd_signal, 2),
            "volume_ratio": round(vol_ratio, 2),
            "up_down_vol_ratio": up_down_vol_ratio,
            "atr": round(atr, 2),
            "pivot_points": {
                "Pivot": round(pivot, 2),
                "R1": round(r1, 2),
                "R2": round(r2, 2),
                "S1": round(s1, 2),
                "S2": round(s2, 2)
            },
            "levels": {
                "current_price": cmp,
                "stop_loss": stop_loss,
                "target_1": target_1,
                "target_2": target_2,
                "risk_reward_ratio": f"1:{risk_reward_ratio}"
            },
            "bullish_signals": bullish_signals,
            "bearish_signals": bearish_signals,
            "df_indicators": df
        }

