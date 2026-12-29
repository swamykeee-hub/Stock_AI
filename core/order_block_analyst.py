import concurrent.futures
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import config
from core.market_data import MarketDataManager
from core.news_sentiment_analyst import NewsSentimentAnalyst
from core.technical_analyst import TechnicalAnalyst
from core.universe_manager import UniverseManager

logger = logging.getLogger("STOCK_AI.OrderBlockAnalyst")
IST = timezone(timedelta(hours=5, minutes=30))


class OrderBlockAnalyst:
    """
    Institutional Order Block, Liquidity Sweep, Buying-Volume Delta & Volume Profile Engine.

    Combines key analytics from order-block.com (one-directional strength vs 50D ATR,
    >2:1 anti-chop filter, finished 5m/15m/1d Order Block + FVG proof, First-Retest aging,
    R1/R2 & S1-S4 liquidity lines, Market X-Ray scatter & sector baskets) with deep
    institutional volume footprint metrics:
      - Horizontal Volume Profile (POC, High-Volume Nodes HVN, Value Area VAH/VAL)
      - Bar-level Buying Pressure %, Up/Down Volume Ratio & Cumulative Volume Delta (CVD)
      - Big-Player Entry Footprints (RVOL >= 1.8x + directional close conviction)
    """

    CACHE_FILE = Path(config.CACHE_DIR / "order_block_cache.json")

    DEFAULT_TERMINAL_UNIVERSE: List[Dict[str, str]] = [
        {"symbol": "SBIN", "name": "State Bank of India", "sector": "Financial Services"},
        {"symbol": "HDFCBANK", "name": "HDFC Bank Ltd.", "sector": "Financial Services"},
        {"symbol": "ICICIBANK", "name": "ICICI Bank Ltd.", "sector": "Financial Services"},
        {"symbol": "AXISBANK", "name": "Axis Bank Ltd.", "sector": "Financial Services"},
        {"symbol": "KOTAKBANK", "name": "Kotak Mahindra Bank Ltd.", "sector": "Financial Services"},
        {"symbol": "BAJFINANCE", "name": "Bajaj Finance Ltd.", "sector": "Financial Services"},
        {"symbol": "BSE", "name": "BSE Ltd.", "sector": "Financial Services"},
        {"symbol": "MCX", "name": "Multi Commodity Exchange of India Ltd.", "sector": "Financial Services"},
        {"symbol": "CDSL", "name": "Central Depository Services Ltd.", "sector": "Financial Services"},
        {"symbol": "RELIANCE", "name": "Reliance Industries Ltd.", "sector": "Oil Gas & Consumable Fuels"},
        {"symbol": "ONGC", "name": "Oil & Natural Gas Corporation Ltd.", "sector": "Oil Gas & Consumable Fuels"},
        {"symbol": "TCS", "name": "Tata Consultancy Services Ltd.", "sector": "Information Technology"},
        {"symbol": "INFY", "name": "Infosys Ltd.", "sector": "Information Technology"},
        {"symbol": "HCLTECH", "name": "HCL Technologies Ltd.", "sector": "Information Technology"},
        {"symbol": "WIPRO", "name": "Wipro Ltd.", "sector": "Information Technology"},
        {"symbol": "PERSISTENT", "name": "Persistent Systems Ltd.", "sector": "Information Technology"},
        {"symbol": "COFORGE", "name": "Coforge Ltd.", "sector": "Information Technology"},
        {"symbol": "KPITTECH", "name": "KPIT Technologies Ltd.", "sector": "Information Technology"},
        {"symbol": "LAURUSLABS", "name": "Laurus Labs Ltd.", "sector": "Healthcare"},
        {"symbol": "DIVISLAB", "name": "Divi's Laboratories Ltd.", "sector": "Healthcare"},
        {"symbol": "SUNPHARMA", "name": "Sun Pharmaceutical Industries Ltd.", "sector": "Healthcare"},
        {"symbol": "CIPLA", "name": "Cipla Ltd.", "sector": "Healthcare"},
        {"symbol": "AUROPHARMA", "name": "Aurobindo Pharma Ltd.", "sector": "Healthcare"},
        {"symbol": "LUPIN", "name": "Lupin Ltd.", "sector": "Healthcare"},
        {"symbol": "BEL", "name": "Bharat Electronics Ltd.", "sector": "Capital Goods"},
        {"symbol": "HAL", "name": "Hindustan Aeronautics Ltd.", "sector": "Capital Goods"},
        {"symbol": "MAZDOCK", "name": "Mazagon Dock Shipbuilders Ltd.", "sector": "Capital Goods"},
        {"symbol": "LT", "name": "Larsen & Toubro Ltd.", "sector": "Construction"},
        {"symbol": "DIXON", "name": "Dixon Technologies Ltd.", "sector": "Consumer Durables"},
        {"symbol": "KAYNES", "name": "Kaynes Technology India Ltd.", "sector": "Capital Goods"},
        {"symbol": "APARINDS", "name": "Apar Industries Ltd.", "sector": "Capital Goods"},
        {"symbol": "POLYCAB", "name": "Polycab India Ltd.", "sector": "Capital Goods"},
        {"symbol": "BHEL", "name": "Bharat Heavy Electricals Ltd.", "sector": "Capital Goods"},
        {"symbol": "SUZLON", "name": "Suzlon Energy Ltd.", "sector": "Capital Goods"},
        {"symbol": "CUMMINSIND", "name": "Cummins India Ltd.", "sector": "Capital Goods"},
        {"symbol": "TITAN", "name": "Titan Company Ltd.", "sector": "Consumer Durables"},
        {"symbol": "TRENT", "name": "Trent Ltd.", "sector": "Consumer Services"},
        {"symbol": "ETERNAL", "name": "Eternal Ltd.", "sector": "Consumer Services"},
        {"symbol": "MARUTI", "name": "Maruti Suzuki India Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "M&M", "name": "Mahindra & Mahindra Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "BAJAJ-AUTO", "name": "Bajaj Auto Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "TVSMOTOR", "name": "TVS Motor Company Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "MOTHERSON", "name": "Samvardhana Motherson International Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "TATASTEEL", "name": "Tata Steel Ltd.", "sector": "Metals & Mining"},
        {"symbol": "HINDALCO", "name": "Hindalco Industries Ltd.", "sector": "Metals & Mining"},
        {"symbol": "JSWSTEEL", "name": "JSW Steel Ltd.", "sector": "Metals & Mining"},
        {"symbol": "VEDL", "name": "Vedanta Ltd.", "sector": "Metals & Mining"},
        {"symbol": "BHARTIARTL", "name": "Bharti Airtel Ltd.", "sector": "Telecommunication"},
        {"symbol": "INDIGO", "name": "InterGlobe Aviation Ltd.", "sector": "Services"},
        {"symbol": "ADANIPORTS", "name": "Adani Ports & SEZ Ltd.", "sector": "Services"},
        {"symbol": "ADANIENT", "name": "Adani Enterprises Ltd.", "sector": "Metals & Mining"},
        {"symbol": "NTPC", "name": "NTPC Ltd.", "sector": "Power"},
        {"symbol": "POWERGRID", "name": "Power Grid Corporation Ltd.", "sector": "Power"},
        {"symbol": "TATAPOWER", "name": "Tata Power Company Ltd.", "sector": "Power"},
        {"symbol": "PFC", "name": "Power Finance Corporation Ltd.", "sector": "Financial Services"},
        {"symbol": "RECLTD", "name": "REC Ltd.", "sector": "Financial Services"},
        {"symbol": "ITC", "name": "ITC Ltd.", "sector": "Fast Moving Consumer Goods"},
        {"symbol": "VBL", "name": "Varun Beverages Ltd.", "sector": "Fast Moving Consumer Goods"},
        {"symbol": "CUPID", "name": "Cupid Ltd.", "sector": "Healthcare"},
        {"symbol": "SOLARINDS", "name": "Solar Industries India Ltd.", "sector": "Chemicals"},
    ]

    def __init__(self):
        self.market_data = MarketDataManager()
        self.news_analyst = NewsSentimentAnalyst()
        self.universe_mgr = UniverseManager()
        self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _period_for_timeframe(timeframe: str) -> Tuple[str, str]:
        tf = str(timeframe or "5m").strip().lower()
        if tf == "5m":
            return "5d", "5m"
        if tf == "15m":
            return "1mo", "15m"
        return "6mo", "1d"

    @staticmethod
    def _format_ist_timestamps(dates: pd.Series, is_intraday: bool) -> List[str]:
        out: List[str] = []
        for d in dates:
            try:
                ts = pd.Timestamp(d)
                if ts.tzinfo is None:
                    ts = ts.tz_localize("UTC")
                ts_ist = ts.tz_convert(IST) if is_intraday else ts
                out.append(ts_ist.strftime("%Y-%m-%d %H:%M") if is_intraday else ts_ist.strftime("%Y-%m-%d"))
            except Exception:
                out.append(str(d)[:16])
        return out

    @staticmethod
    def _candle_buy_share(open_p: float, high_p: float, low_p: float, close_p: float) -> float:
        """
        Blends close-position-in-range (65%) with candle body direction (35%) so
        gap/surge green candles aren't misread as heavy selling on small upper wicks.
        """
        rng = max(float(high_p) - float(low_p), 1e-6)
        close_pos = max(0.0, min(1.0, (float(close_p) - float(low_p)) / rng))
        body_dir = 1.0 if close_p > open_p else (0.0 if close_p < open_p else 0.5)
        return max(0.05, min(0.95, 0.65 * close_pos + 0.35 * body_dir))

    @staticmethod
    def _pick_spaced_levels(levels: List[float], min_gap: float, max_count: int = 2) -> List[float]:
        """Selects distinct price levels separated by at least min_gap so chart lines never overlap."""
        picked: List[float] = []
        for lvl in levels:
            if not picked or all(abs(lvl - prev) >= min_gap for prev in picked):
                picked.append(lvl)
                if len(picked) >= max_count:
                    break
        return picked

    @staticmethod
    def compute_volume_profile(df: pd.DataFrame, bins: int = 24) -> Dict[str, Any]:
        """
        Computes horizontal Volume-at-Price Profile across OHLCV candles to pinpoint
        exact price shelves where huge institutional volume traded (POC, HVN, VAH/VAL).
        """
        if df is None or df.empty:
            return {"poc_price": 0.0, "vah": 0.0, "val": 0.0, "hvn_levels": [], "buckets": []}

        p_min = float(df["Low"].min())
        p_max = float(df["High"].max())
        if p_max <= p_min or p_max <= 0:
            mid = round(float(df["Close"].iloc[-1]), 2)
            return {"poc_price": mid, "vah": mid, "val": mid, "hvn_levels": [mid], "buckets": []}

        edges = np.linspace(p_min, p_max, bins + 1)
        buy_hist = np.zeros(bins, dtype=float)
        sell_hist = np.zeros(bins, dtype=float)

        opens_vp = df["Open"].to_numpy(dtype=float)
        highs = df["High"].to_numpy(dtype=float)
        lows = df["Low"].to_numpy(dtype=float)
        closes = df["Close"].to_numpy(dtype=float)
        vols = df["Volume"].fillna(0).to_numpy(dtype=float)

        for op, lo, hi, cl, v in zip(opens_vp, lows, highs, closes, vols):
            if v <= 0:
                continue
            buy_share = OrderBlockAnalyst._candle_buy_share(op, hi, lo, cl)
            b_idx = np.where((edges[1:] >= lo) & (edges[:-1] <= hi))[0]
            if len(b_idx) == 0:
                idx = int(np.clip(np.searchsorted(edges, cl, side="right") - 1, 0, bins - 1))
                b_idx = np.array([idx])
            per_bin = v / len(b_idx)
            buy_hist[b_idx] += per_bin * buy_share
            sell_hist[b_idx] += per_bin * (1.0 - buy_share)

        tot_hist = buy_hist + sell_hist
        max_bin = float(tot_hist.max()) if tot_hist.size else 0.0
        poc_idx = int(np.argmax(tot_hist)) if max_bin > 0 else 0
        poc_price = round(float((edges[poc_idx] + edges[poc_idx + 1]) / 2.0), 2)

        # Value Area (70% of total traded volume expanding around POC)
        total_vol = float(tot_hist.sum()) or 1.0
        covered = {poc_idx}
        cum = float(tot_hist[poc_idx])
        l_ptr, r_ptr = poc_idx - 1, poc_idx + 1
        while cum / total_vol < 0.70 and (l_ptr >= 0 or r_ptr < bins):
            l_val = tot_hist[l_ptr] if l_ptr >= 0 else -1.0
            r_val = tot_hist[r_ptr] if r_ptr < bins else -1.0
            if r_val >= l_val and r_ptr < bins:
                covered.add(r_ptr)
                cum += float(r_val)
                r_ptr += 1
            elif l_ptr >= 0:
                covered.add(l_ptr)
                cum += float(l_val)
                l_ptr -= 1
            else:
                break
        val_price = round(float(edges[min(covered)]), 2)
        vah_price = round(float(edges[max(covered) + 1]), 2)

        buckets: List[Dict[str, Any]] = []
        hvn_levels: List[float] = []
        for i in range(bins):
            mid = round(float((edges[i] + edges[i + 1]) / 2.0), 2)
            tv = float(tot_hist[i])
            pct_max = round((tv / max_bin) * 100.0, 1) if max_bin > 0 else 0.0
            is_hvn = max_bin > 0 and (tv / max_bin) >= 0.65
            if is_hvn:
                hvn_levels.append(mid)
            buckets.append({
                "low": round(float(edges[i]), 2),
                "high": round(float(edges[i + 1]), 2),
                "mid": mid,
                "total_vol": int(tv),
                "buy_vol": int(buy_hist[i]),
                "sell_vol": int(sell_hist[i]),
                "pct_of_poc": pct_max,
                "is_poc": i == poc_idx,
                "is_hvn": is_hvn,
            })

        return {
            "poc_price": poc_price,
            "vah": vah_price,
            "val": val_price,
            "hvn_levels": hvn_levels[:5],
            "buckets": buckets,
        }

    @staticmethod
    def detect_order_blocks_and_liquidity(
        df: pd.DataFrame,
        times: List[str],
        is_intraday: bool = True,
    ) -> Dict[str, Any]:
        """
        Detects Order Blocks (last opposing candle before swing break + FVG/impulse displacement),
        Equal-High / Equal-Low Liquidity pools, Stop Hunts (Sweeps), and First-Retest status.
        """
        n = len(df)
        if n < 12:
            return {
                "bullish_obs": [],
                "bearish_obs": [],
                "primary_bullish_ob": None,
                "primary_bearish_ob": None,
                "liquidity_lines": [],
                "sweeps": [],
                "big_player_events": [],
                "fvgs": [],
            }

        opens = df["Open"].to_numpy(dtype=float)
        highs = df["High"].to_numpy(dtype=float)
        lows = df["Low"].to_numpy(dtype=float)
        closes = df["Close"].to_numpy(dtype=float)
        vols = df["Volume"].fillna(0).to_numpy(dtype=float)

        bodies = np.abs(closes - opens)
        avg_body = float(np.nanmean(bodies[-min(n, 30):])) or 0.1
        vol_series = pd.Series(vols)
        vol_ma20 = vol_series.rolling(20, min_periods=5).mean().fillna(vol_series.mean() or 1.0).to_numpy()

        # 1. Swing Highs & Swing Lows (fractal width = 2 left/right bars)
        swing_highs: List[Tuple[int, float]] = []
        swing_lows: List[Tuple[int, float]] = []
        for i in range(2, n - 2):
            if highs[i] >= max(highs[i - 2:i]) and highs[i] > max(highs[i + 1:i + 3]):
                swing_highs.append((i, round(float(highs[i]), 2)))
            if lows[i] <= min(lows[i - 2:i]) and lows[i] < min(lows[i + 1:i + 3]):
                swing_lows.append((i, round(float(lows[i]), 2)))

        # 2. Fair Value Gaps (FVG) & Big-Player RVOL Volume Spikes
        fvgs: List[Dict[str, Any]] = []
        big_player_events: List[Dict[str, Any]] = []
        for i in range(n):
            rng = max(highs[i] - lows[i], 1e-6)
            buy_share = (closes[i] - lows[i]) / rng
            rvol = round(float(vols[i] / max(vol_ma20[i], 1.0)), 2)

            if rvol >= 1.8 and vols[i] > 0:
                side = "BUY_SURGE" if (buy_share >= 0.60 and closes[i] >= opens[i]) else (
                    "SELL_SURGE" if (buy_share <= 0.40 and closes[i] <= opens[i]) else "ABSORPTION"
                )
                big_player_events.append({
                    "index": i,
                    "time": times[i],
                    "price": round(float(closes[i]), 2),
                    "high": round(float(highs[i]), 2),
                    "low": round(float(lows[i]), 2),
                    "rvol": rvol,
                    "buy_pct": round(float(buy_share * 100.0), 1),
                    "volume": int(vols[i]),
                    "side": side,
                    "label": f"{side.replace('_', ' ').title()} ({rvol:.1f}x Vol)",
                })

            if i <= n - 3:
                if lows[i + 2] > highs[i] and (lows[i + 2] - highs[i]) > avg_body * 0.15:
                    fvgs.append({"type": "BULLISH_FVG", "start_idx": i, "low": round(float(highs[i]), 2), "high": round(float(lows[i + 2]), 2)})
                elif highs[i + 2] < lows[i] and (lows[i] - highs[i + 2]) > avg_body * 0.15:
                    fvgs.append({"type": "BEARISH_FVG", "start_idx": i, "low": round(float(highs[i + 2]), 2), "high": round(float(lows[i]), 2)})

        fvg_bull_indices = {f["start_idx"] for f in fvgs if f["type"] == "BULLISH_FVG"}
        fvg_bear_indices = {f["start_idx"] for f in fvgs if f["type"] == "BEARISH_FVG"}

        # 3. Order Blocks: Last opposing candle before BOS + impulse/FVG displacement
        bullish_obs: List[Dict[str, Any]] = []
        bearish_obs: List[Dict[str, Any]] = []
        closed_limit = max(3, n - 1) if is_intraday else n  # Use finished candles for OB zones

        for i in range(2, closed_limit - 2):
            recent_sh_list = [h for idx, h in swing_highs if (i - 25) <= idx < i]
            recent_sl_list = [l for idx, l in swing_lows if (i - 25) <= idx < i]
            prior_sh = recent_sh_list[-1] if recent_sh_list else float(np.max(highs[max(0, i - 10):i]))
            prior_sl = recent_sl_list[-1] if recent_sl_list else float(np.min(lows[max(0, i - 10):i]))

            # Check Bullish Order Block candidate (last red candle before BOS rally)
            if closes[i] < opens[i]:
                broke_idx = None
                for k in range(i + 1, min(closed_limit, i + 5)):
                    has_fvg = any(idx in fvg_bull_indices for idx in range(i, k))
                    strong_disp = closes[k] > highs[i] + avg_body * 0.9
                    if closes[k] > prior_sh and (has_fvg or strong_disp):
                        broke_idx = k
                        break
                if broke_idx is not None:
                    z_low, z_high = round(float(lows[i]), 2), round(float(highs[i]), 2)
                    z_mid = round((z_low + z_high) / 2.0, 2)
                    retests = 0
                    broken = False
                    for m in range(broke_idx + 1, closed_limit):
                        if closes[m] < z_low:
                            broken = True
                            break
                        if lows[m] <= z_high and closes[m] >= z_low:
                            retests += 1
                    rvol_ob = round(float(max(vols[i:broke_idx + 1]) / max(vol_ma20[i], 1.0)), 2)
                    status = "Broken" if broken else ("First Retest" if retests == 0 else f"Tested ({retests}x)")
                    bullish_obs.append({
                        "direction": "BULLISH",
                        "ob_idx": i,
                        "bos_idx": broke_idx,
                        "time": times[i],
                        "ob_low": z_low,
                        "ob_high": z_high,
                        "zone_level": round(z_high, 2),
                        "mid_level": z_mid,
                        "invalidation": round(z_low - max(avg_body * 0.25, z_low * 0.001), 2),
                        "rvol": rvol_ob,
                        "volume_confirmed": rvol_ob >= 1.5,
                        "retests": retests,
                        "status": status,
                        "is_active": not broken,
                    })

            # Check Bearish Order Block candidate (last green candle before BOS drop)
            if closes[i] > opens[i]:
                broke_idx = None
                for k in range(i + 1, min(closed_limit, i + 5)):
                    has_fvg = any(idx in fvg_bear_indices for idx in range(i, k))
                    strong_disp = closes[k] < lows[i] - avg_body * 0.9
                    if closes[k] < prior_sl and (has_fvg or strong_disp):
                        broke_idx = k
                        break
                if broke_idx is not None:
                    z_low, z_high = round(float(lows[i]), 2), round(float(highs[i]), 2)
                    z_mid = round((z_low + z_high) / 2.0, 2)
                    retests = 0
                    broken = False
                    for m in range(broke_idx + 1, closed_limit):
                        if closes[m] > z_high:
                            broken = True
                            break
                        if highs[m] >= z_low and closes[m] <= z_high:
                            retests += 1
                    rvol_ob = round(float(max(vols[i:broke_idx + 1]) / max(vol_ma20[i], 1.0)), 2)
                    status = "Broken" if broken else ("First Retest" if retests == 0 else f"Tested ({retests}x)")
                    bearish_obs.append({
                        "direction": "BEARISH",
                        "ob_idx": i,
                        "bos_idx": broke_idx,
                        "time": times[i],
                        "ob_low": z_low,
                        "ob_high": z_high,
                        "zone_level": round(z_low, 2),
                        "mid_level": z_mid,
                        "invalidation": round(z_high + max(avg_body * 0.25, z_high * 0.001), 2),
                        "rvol": rvol_ob,
                        "volume_confirmed": rvol_ob >= 1.5,
                        "retests": retests,
                        "status": status,
                        "is_active": not broken,
                    })

        # Deduplicate close zones keeping most recent intact blocks
        active_bull = [b for b in bullish_obs if b["is_active"]]
        active_bear = [b for b in bearish_obs if b["is_active"]]
        primary_bull = active_bull[-1] if active_bull else (bullish_obs[-1] if bullish_obs else None)
        primary_bear = active_bear[-1] if active_bear else (bearish_obs[-1] if bearish_obs else None)

        # 4. Liquidity Lines (well-spaced swing highs/lows) + Stop Sweeps
        curr_cmp = float(closes[-1])
        min_liq_gap = max(curr_cmp * 0.004, avg_body * 0.8)
        raw_res = sorted({round(h, 2) for _, h in swing_highs if h > curr_cmp * 1.001})
        raw_sup = sorted({round(l, 2) for _, l in swing_lows if l < curr_cmp * 0.999}, reverse=True)
        res_levels = OrderBlockAnalyst._pick_spaced_levels(raw_res, min_liq_gap, max_count=2)
        sup_levels = OrderBlockAnalyst._pick_spaced_levels(raw_sup, min_liq_gap, max_count=2)

        liquidity_lines: List[Dict[str, Any]] = []
        for idx_r, lvl in enumerate(res_levels, 1):
            liquidity_lines.append({"label": f"R{idx_r} Liquidity", "price": lvl, "kind": "resistance"})
        for idx_s, lvl in enumerate(sup_levels, 1):
            liquidity_lines.append({
                "label": f"S{idx_s} {'Support' if idx_s == 1 else 'Liquidity Floor'}",
                "price": lvl,
                "kind": "support" if idx_s == 1 else "historical",
            })

        sweeps: List[Dict[str, Any]] = []
        for idx, sw_lo in swing_lows[-6:]:
            for m in range(idx + 1, n):
                if lows[m] < sw_lo * 0.999 and closes[m] > sw_lo:
                    sweeps.append({"type": "BULL_SWEEP", "index": m, "time": times[m], "level": sw_lo, "price": round(float(lows[m]), 2)})
                    break
        for idx, sw_hi in swing_highs[-6:]:
            for m in range(idx + 1, n):
                if highs[m] > sw_hi * 1.001 and closes[m] < sw_hi:
                    sweeps.append({"type": "BEAR_SWEEP", "index": m, "time": times[m], "level": sw_hi, "price": round(float(highs[m]), 2)})
                    break

        clean_bull_obs = active_bull[-3:] if active_bull else bullish_obs[-1:]
        clean_bear_obs = active_bear[-3:] if active_bear else bearish_obs[-1:]

        return {
            "bullish_obs": clean_bull_obs,
            "bearish_obs": clean_bear_obs,
            "primary_bullish_ob": primary_bull,
            "primary_bearish_ob": primary_bear,
            "liquidity_lines": liquidity_lines,
            "sweeps": sweeps[-4:],
            "big_player_events": big_player_events[-8:],
            "fvgs": fvgs[-8:],
        }

    def analyze_stock_order_block(
        self,
        symbol: str,
        timeframe: str = "5m",
        quote: Optional[Dict[str, Any]] = None,
        daily_df: Optional[pd.DataFrame] = None,
        has_event_risk: bool = False,
        name: str = "",
        sector: str = "Equities",
    ) -> Optional[Dict[str, Any]]:
        """
        Produces complete OrderBlock + Institutional Volume Profile + Buying Delta chart payload
        and setup metrics for one NSE stock.
        """
        clean_sym = str(symbol or "").strip().upper().replace(".NS", "").replace(".BO", "")
        tf = str(timeframe or "5m").strip().lower()
        is_intraday = tf in ("5m", "15m")
        period, interval = self._period_for_timeframe(tf)

        df = self.market_data.get_historical_candles(clean_sym, period=period, interval=interval)
        if df.empty or len(df) < 15:
            if is_intraday:
                # Fallback gracefully to daily candles if intraday feed momentarily missing
                tf = "1d"
                is_intraday = False
                df = self.market_data.get_historical_candles(clean_sym, period="6mo", interval="1d")
            if df.empty or len(df) < 12:
                return None

        if daily_df is None:
            daily_df = self.market_data.get_historical_candles(clean_sym, period="3mo", interval="1d")

        # Keep visible window crisp: ~90 bars (1-2 intraday sessions or 90 daily candles)
        view_df = df.tail(96).copy().reset_index(drop=True)
        times = self._format_ist_timestamps(view_df["Date"], is_intraday=is_intraday)

        # Compute Daily / Session VWAP series
        closes_s = view_df["Close"].astype(float)
        highs_s = view_df["High"].astype(float)
        lows_s = view_df["Low"].astype(float)
        vols_s = view_df["Volume"].fillna(0).astype(float)
        tp = (highs_s + lows_s + closes_s) / 3.0

        if is_intraday:
            day_keys = [t[:10] for t in times]
            vwap_arr: List[float] = []
            cum_pv, cum_v, prev_day = 0.0, 0.0, None
            for d_key, p_val, v_val in zip(day_keys, tp.tolist(), vols_s.tolist()):
                if d_key != prev_day:
                    cum_pv, cum_v, prev_day = 0.0, 0.0, d_key
                cum_pv += p_val * max(v_val, 0.0)
                cum_v += max(v_val, 0.0)
                vwap_arr.append(round(cum_pv / cum_v, 2) if cum_v > 0 else round(p_val, 2))
            session_mask = [i for i, dk in enumerate(day_keys) if dk == day_keys[-1]]
        else:
            cum_pv = (tp * vols_s).cumsum()
            cum_v = vols_s.cumsum().replace(0, np.nan)
            vwap_series = (cum_pv / cum_v).fillna(tp)
            vwap_arr = [round(float(x), 2) for x in vwap_series.tolist()]
            session_mask = list(range(max(0, len(view_df) - 5), len(view_df)))

        # Live CMP & quote stats
        cmp = float((quote or {}).get("currentPrice") or closes_s.iloc[-1])
        day_change = float((quote or {}).get("change") or 0.0)
        day_change_pct = float((quote or {}).get("changePercent") or 0.0)
        if not quote or not quote.get("currentPrice"):
            if len(daily_df) >= 2:
                prev_close = float(daily_df["Close"].iloc[-2])
                if prev_close > 0:
                    day_change = round(cmp - prev_close, 2)
                    day_change_pct = round(((cmp - prev_close) / prev_close) * 100.0, 2)

        # 50-Day Avg Daily Move & One-Directional Strength Score (order-block.com /disclosures method)
        avg_daily_move_pct = 2.0
        if daily_df is not None and len(daily_df) >= 10:
            tail_d = daily_df.tail(50)
            rng_pcts = ((tail_d["High"] - tail_d["Low"]) / tail_d["Open"].replace(0, np.nan)).dropna() * 100.0
            if not rng_pcts.empty:
                avg_daily_move_pct = max(0.5, float(rng_pcts.mean()))

        sess_df = view_df.iloc[session_mask] if session_mask else view_df.tail(15)
        sess_open = float(sess_df["Open"].iloc[0])
        sess_hi = float(sess_df["High"].max())
        sess_lo = float(sess_df["Low"].min())
        dir_move_pct = ((cmp - sess_open) / max(sess_open, 1e-6)) * 100.0

        up_travel = max(0.0, sess_hi - sess_open)
        down_travel = max(0.0, sess_open - sess_lo)
        raw_one_sided = (
            up_travel / max(down_travel, sess_open * 0.0005)
            if dir_move_pct >= 0
            else down_travel / max(up_travel, sess_open * 0.0005)
        )
        one_sided_ratio = min(9.99, raw_one_sided)
        is_one_sided = one_sided_ratio >= 2.0
        # Normalize strength with directional travel / 50D avg daily move
        ref_move = abs(day_change_pct) if abs(day_change_pct) >= abs(dir_move_pct) * 0.5 else abs(dir_move_pct)
        raw_strength = ref_move / max(avg_daily_move_pct, 0.4)
        strength_score = round(raw_strength * (1.15 if one_sided_ratio >= 2.0 else 0.75 if one_sided_ratio >= 1.35 else 0.0), 2)

        # Buying Pressure %, Up/Down Volume Ratio, RVOL & Peak Big-Player Spike
        sess_buy_vol = 0.0
        sess_tot_vol = 0.0
        candle_rows: List[Dict[str, Any]] = []
        cvd_running = 0.0
        vol_ma20 = vols_s.rolling(20, min_periods=3).mean().fillna(vols_s.mean() or 1.0)
        peak_rvol = 1.0
        latest_rvol = round(float(vols_s.iloc[-1] / max(float(vol_ma20.iloc[-1]), 1.0)), 2)

        for idx in range(len(view_df)):
            o = round(float(view_df["Open"].iloc[idx]), 2)
            h = round(float(view_df["High"].iloc[idx]), 2)
            l = round(float(view_df["Low"].iloc[idx]), 2)
            c = round(float(view_df["Close"].iloc[idx]), 2)
            v = int(vols_s.iloc[idx])
            b_share = self._candle_buy_share(o, h, l, c)
            b_vol = v * b_share
            s_vol = v * (1.0 - b_share)
            cvd_running += (b_vol - s_vol)
            rv = round(float(v / max(float(vol_ma20.iloc[idx]), 1.0)), 2)
            if idx in session_mask:
                sess_buy_vol += b_vol
                sess_tot_vol += v
                if rv > peak_rvol:
                    peak_rvol = rv
            candle_rows.append({
                "time": times[idx],
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v,
                "buy_vol": int(b_vol),
                "sell_vol": int(s_vol),
                "buy_pct": round(b_share * 100.0, 1),
                "rvol": rv,
                "vwap": vwap_arr[idx],
                "cvd": int(cvd_running),
            })

        buy_vol_pct = round((sess_buy_vol / max(sess_tot_vol, 1.0)) * 100.0, 1)
        up_down_vol = TechnicalAnalyst.compute_up_down_volume_ratio(view_df, window=min(20, len(view_df) - 1))

        # Volume Profile + Order Blocks + Liquidity
        vol_profile = self.compute_volume_profile(view_df, bins=24)
        ob_data = self.detect_order_blocks_and_liquidity(view_df, times, is_intraday=is_intraday)

        side = "BULLISH" if dir_move_pct >= 0 else "BEARISH"
        active_ob = ob_data["primary_bullish_ob"] if side == "BULLISH" else ob_data["primary_bearish_ob"]
        fallback_ob = ob_data["primary_bearish_ob"] if side == "BULLISH" else ob_data["primary_bullish_ob"]
        chosen_ob = active_ob or fallback_ob

        latest_vwap = vwap_arr[-1] if vwap_arr else cmp
        vwap_aligned = (cmp >= latest_vwap) if side == "BULLISH" else (cmp <= latest_vwap)

        res_levels = [l["price"] for l in ob_data["liquidity_lines"] if l["kind"] == "resistance"]
        sup_levels = [l["price"] for l in ob_data["liquidity_lines"] if l["kind"] in ("support", "historical")]

        if chosen_ob and chosen_ob["direction"] == "BULLISH":
            z_lvl = chosen_ob["zone_level"]
            inv_lvl = chosen_ob["invalidation"]
            t1_lvl = res_levels[0] if res_levels else round(max(cmp * 1.025, z_lvl + (z_lvl - inv_lvl) * 1.8), 2)
            t2_lvl = res_levels[1] if len(res_levels) > 1 else round(max(t1_lvl * 1.015, z_lvl + (z_lvl - inv_lvl) * 2.8), 2)
            risk_per_share = max(0.05, z_lvl - inv_lvl)
            reward_per_share = max(0.05, t2_lvl - z_lvl)
            ob_status = chosen_ob["status"]
        elif chosen_ob and chosen_ob["direction"] == "BEARISH":
            z_lvl = chosen_ob["zone_level"]
            inv_lvl = chosen_ob["invalidation"]
            t1_lvl = sup_levels[0] if sup_levels else round(min(cmp * 0.975, z_lvl - (inv_lvl - z_lvl) * 1.8), 2)
            t2_lvl = sup_levels[1] if len(sup_levels) > 1 else round(min(t1_lvl * 0.985, z_lvl - (inv_lvl - z_lvl) * 2.8), 2)
            risk_per_share = max(0.05, inv_lvl - z_lvl)
            reward_per_share = max(0.05, z_lvl - t2_lvl)
            ob_status = chosen_ob["status"]
        else:
            # Anchor synthetically to Volume Profile POC / Session Open when no clean OB box formed yet
            z_lvl = vol_profile["poc_price"] or round(cmp * (0.992 if side == "BULLISH" else 1.008), 2)
            spread = max(cmp * 0.008, abs(cmp - z_lvl) * 0.5)
            inv_lvl = round(z_lvl - spread if side == "BULLISH" else z_lvl + spread, 2)
            t1_lvl = round(cmp + spread * 1.8 if side == "BULLISH" else cmp - spread * 1.8, 2)
            t2_lvl = round(cmp + spread * 3.0 if side == "BULLISH" else cmp - spread * 3.0, 2)
            risk_per_share = max(0.05, abs(z_lvl - inv_lvl))
            reward_per_share = max(0.05, abs(t2_lvl - z_lvl))
            ob_status = "POC Watch (No Fresh OB)"

        rr_val = round(reward_per_share / risk_per_share, 2)
        dist_from_z_pct = round(((cmp - z_lvl) / max(z_lvl, 1e-6)) * 100.0, 2)

        # Build concise intraday sparkline points for header popup preview
        spark_pts = [round(float(x), 2) for x in sess_df["Close"].tolist()[-24:]]

        return {
            "symbol": clean_sym,
            "name": name or clean_sym,
            "sector": sector or "Equities",
            "timeframe": tf,
            "cmp": round(cmp, 2),
            "day_change": round(day_change, 2),
            "day_change_pct": round(day_change_pct, 2),
            "side": side,
            "strength_score": strength_score,
            "one_sided_ratio": round(one_sided_ratio, 2),
            "is_one_sided": is_one_sided,
            "is_choppy": one_sided_ratio < 1.35 or has_event_risk,
            "event_risk": bool(has_event_risk),
            "avg_daily_move_pct": round(avg_daily_move_pct, 2),
            "latest_vwap": latest_vwap,
            "vwap_aligned": vwap_aligned,
            "rvol": latest_rvol,
            "peak_rvol": round(peak_rvol, 2),
            "buy_vol_pct": buy_vol_pct,
            "up_down_vol_ratio": up_down_vol,
            "poc_price": vol_profile["poc_price"],
            "vah": vol_profile["vah"],
            "val": vol_profile["val"],
            "hvn_levels": vol_profile["hvn_levels"],
            "zone_level": round(z_lvl, 2),
            "ob_low": chosen_ob["ob_low"] if chosen_ob else round(z_lvl * 0.996, 2),
            "ob_high": chosen_ob["ob_high"] if chosen_ob else round(z_lvl * 1.004, 2),
            "ob_status": ob_status,
            "ob_volume_confirmed": bool(chosen_ob.get("volume_confirmed")) if chosen_ob else False,
            "invalidation": round(inv_lvl, 2),
            "target_1": round(t1_lvl, 2),
            "target_2": round(t2_lvl, 2),
            "risk_per_share": round(risk_per_share, 2),
            "rr_ratio": f"1 : {rr_val}",
            "rr_num": rr_val,
            "dist_from_zone_pct": dist_from_z_pct,
            "sparkline": spark_pts,
            "candles": candle_rows,
            "volume_profile": vol_profile,
            "bullish_obs": ob_data["bullish_obs"],
            "bearish_obs": ob_data["bearish_obs"],
            "liquidity_lines": ob_data["liquidity_lines"],
            "sweeps": ob_data["sweeps"],
            "big_player_events": ob_data["big_player_events"],
            "fvgs": ob_data["fvgs"],
        }

    def _get_terminal_universe(self, limit: int = 85) -> List[Dict[str, str]]:
        """Builds liquid NSE terminal watchlist merging benchmark F&O core + NSE Total Market."""
        merged: Dict[str, Dict[str, str]] = {}
        for item in self.DEFAULT_TERMINAL_UNIVERSE:
            merged[item["symbol"]] = dict(item)
        try:
            for item in self.universe_mgr.refresh_universe(force=False):
                sym = str(item.get("symbol") or "").strip().upper()
                if sym and sym not in merged:
                    merged[sym] = {
                        "symbol": sym,
                        "name": item.get("name", sym),
                        "sector": item.get("sector", "Equities"),
                    }
                if len(merged) >= limit:
                    break
        except Exception:
            pass
        return list(merged.values())[:limit]

    @staticmethod
    def _strip_heavy_chart(entry: Dict[str, Any]) -> Dict[str, Any]:
        """Creates compact board row stripping full candle/profile arrays while retaining sparkline & key zones."""
        heavy_keys = {"candles", "volume_profile", "bullish_obs", "bearish_obs", "liquidity_lines", "sweeps", "fvgs"}
        row = {k: v for k, v in entry.items() if k not in heavy_keys}
        events = entry.get("big_player_events") or []
        row["big_player_count"] = len(events)
        row["latest_big_player"] = events[-1]["label"] if events else ""
        return row

    @classmethod
    def _rank_and_pick_boards(cls, compact_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Computes percentiles, Top 20 Bullish/Bearish rankings, Top 3 Picks per side
        (enforcing max 2 picks per sector and excluding event risks), Sector Baskets,
        Market Breadth counts, Market X-Ray scatter coordinates, and Volume Surge leaders.
        """
        n_total = len(compact_rows)
        if n_total == 0:
            return {
                "market_breadth": {"bullish_count": 0, "bearish_count": 0, "neutral_count": 0, "total_scanned": 0, "bias_label": "Neutral"},
                "sector_baskets": [],
                "market_xray_dots": [],
                "bullish_board": [],
                "bearish_board": [],
                "volume_surges_board": [],
            }

        bulls = [dict(r) for r in compact_rows if r.get("side") == "BULLISH" and not r.get("event_risk")]
        bears = [dict(r) for r in compact_rows if r.get("side") == "BEARISH" and not r.get("event_risk")]

        bulls.sort(
            key=lambda x: (
                x.get("strength_score", 0.0) + (0.35 if x.get("ob_volume_confirmed") else 0.0) + (0.25 if x.get("vwap_aligned") else 0.0),
                x.get("peak_rvol", 1.0),
                x.get("day_change_pct", 0.0),
            ),
            reverse=True,
        )
        bears.sort(
            key=lambda x: (
                x.get("strength_score", 0.0) + (0.35 if x.get("ob_volume_confirmed") else 0.0) + (0.25 if x.get("vwap_aligned") else 0.0),
                x.get("peak_rvol", 1.0),
                abs(float(x.get("day_change_pct", 0.0))),
            ),
            reverse=True,
        )

        # Apply RULE & RANK (Top 3 Picks with max 2 stocks per sector)
        for side_lbl, lst, is_bull in [("BULLISH", bulls, True), ("BEARISH", bears, False)]:
            sec_counts: Dict[str, int] = {}
            picks_assigned = 0
            side_len = len(lst)
            for idx, r in enumerate(lst, 1):
                pct_val = round(99.9 - ((idx - 1) / max(n_total, 1)) * 50.0, 1) if is_bull else round(((idx - 1) / max(n_total, 1)) * 50.0, 1)
                r["rank_str"] = f"p{pct_val:.1f} · #{idx}/{side_len}"
                sec = r.get("sector", "Equities")
                if r.get("strength_score", 0.0) <= 0:
                    r["rule_badge"] = "CHOPPY · Filtered"
                    r["is_pick"] = False
                elif picks_assigned < 3 and sec_counts.get(sec, 0) < 2:
                    picks_assigned += 1
                    sec_counts[sec] = sec_counts.get(sec, 0) + 1
                    r["rule_badge"] = f"PICK · {side_lbl} #{picks_assigned}"
                    r["is_pick"] = True
                elif sec_counts.get(sec, 0) >= 2:
                    r["rule_badge"] = "NOT PICKED · sector cap"
                    r["is_pick"] = False
                else:
                    r["rule_badge"] = "NOT PICKED · outside top 3"
                    r["is_pick"] = False

        # Sector Basket Breakdown
        sec_map: Dict[str, List[Dict[str, Any]]] = {}
        for r in compact_rows:
            sec_map.setdefault(r.get("sector", "Equities"), []).append(r)

        sector_baskets: List[Dict[str, Any]] = []
        for sec, items in sec_map.items():
            avg_pct = round(sum(float(i.get("day_change_pct") or 0.0) for i in items) / len(items), 2)
            green_cnt = sum(1 for i in items if float(i.get("day_change_pct") or 0.0) > 0)
            avg_rvol = round(sum(float(i.get("rvol") or 1.0) for i in items) / len(items), 2)
            sector_baskets.append({
                "sector": sec,
                "avg_move_pct": avg_pct,
                "green_count": green_cnt,
                "total_count": len(items),
                "avg_rvol": avg_rvol,
                "cells": [{"symbol": i["symbol"], "pct": i.get("day_change_pct", 0.0), "up": float(i.get("day_change_pct") or 0.0) >= 0} for i in items],
            })
        sector_baskets.sort(key=lambda s: s["avg_move_pct"], reverse=True)

        bull_cnt = sum(1 for r in compact_rows if float(r.get("day_change_pct") or 0.0) > 0.05)
        bear_cnt = sum(1 for r in compact_rows if float(r.get("day_change_pct") or 0.0) < -0.05)
        neut_cnt = n_total - bull_cnt - bear_cnt
        ratio_b = bull_cnt / max(bull_cnt + bear_cnt, 1)
        bias_label = "One-Sided Bullish" if ratio_b >= 0.65 else ("One-Sided Bearish" if ratio_b <= 0.35 else "Two-Way Selective")

        pick_syms = {r["symbol"] for r in (bulls[:20] + bears[:20]) if r.get("is_pick")}
        contender_syms = {r["symbol"] for r in (bulls[:20] + bears[:20])}
        dots = [
            {
                "symbol": r["symbol"],
                "name": r.get("name", r["symbol"]),
                "sector": r.get("sector", "Equities"),
                "pct": round(float(r.get("day_change_pct") or 0.0), 2),
                "strength": r.get("strength_score", 0.0),
                "rvol": r.get("rvol", 1.0),
                "buy_vol_pct": r.get("buy_vol_pct", 50.0),
                "is_pick": r["symbol"] in pick_syms,
                "is_contender": r["symbol"] in contender_syms,
                "event_risk": bool(r.get("event_risk")),
            }
            for r in compact_rows
        ]

        # Institutional Buying-Volume & RVOL Surge Board
        vol_surges = sorted(
            [dict(r) for r in compact_rows],
            key=lambda x: (x.get("peak_rvol", 1.0) * (1.15 if x.get("buy_vol_pct", 50.0) >= 60.0 else 0.9), x.get("buy_vol_pct", 50.0)),
            reverse=True,
        )[:15]

        return {
            "market_breadth": {
                "bullish_count": bull_cnt,
                "bearish_count": bear_cnt,
                "neutral_count": neut_cnt,
                "total_scanned": n_total,
                "bullish_pct": round(ratio_b * 100.0, 1),
                "bias_label": bias_label,
                "leading_sector": sector_baskets[0] if sector_baskets else {},
                "lagging_sector": sector_baskets[-1] if sector_baskets else {},
            },
            "sector_baskets": sector_baskets,
            "market_xray_dots": dots,
            "bullish_board": bulls[:25],
            "bearish_board": bears[:25],
            "volume_surges_board": vol_surges,
        }

    def build_market_board(self, force_refresh: bool = False, universe_limit: int = 80) -> Dict[str, Any]:
        """
        Builds or returns cached complete OrderBlock & Institutional Volume Board + Precomputed Charts.
        """
        if not force_refresh and self.CACHE_FILE.exists():
            try:
                age_sec = time.time() - self.CACHE_FILE.stat().st_mtime
                if age_sec < 900:
                    with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if isinstance(cached, dict) and (cached.get("bullish_board") or cached.get("bearish_board")):
                        return cached
            except Exception:
                pass

        universe = self._get_terminal_universe(limit=universe_limit)
        syms = [u["symbol"] for u in universe]
        quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=12)

        def _process_one(u: Dict[str, str]) -> Optional[Dict[str, Any]]:
            sym = u["symbol"]
            q = quotes_map.get(sym, {})
            try:
                cat = self.news_analyst.get_fast_catalyst_summary(sym, u.get("name", sym))
                ev_risk = bool(cat.get("has_governance_risk"))
            except Exception:
                ev_risk = False
            # Also flag unusually sharp >7% downside drops as event risk per terminal discipline
            if float(q.get("changePercent") or 0.0) <= -7.0:
                ev_risk = True
            return self.analyze_stock_order_block(
                sym,
                timeframe="5m",
                quote=q,
                has_event_risk=ev_risk,
                name=u.get("name", sym),
                sector=u.get("sector", "Equities"),
            )

        full_results: Dict[str, Dict[str, Any]] = {}
        compact_rows: List[Dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for res in ex.map(_process_one, universe):
                if res is not None:
                    full_results[res["symbol"]] = res
                    compact_rows.append(self._strip_heavy_chart(res))

        boards = self._rank_and_pick_boards(compact_rows)
        precomputed_syms = (
            [r["symbol"] for r in boards["bullish_board"][:10]]
            + [r["symbol"] for r in boards["bearish_board"][:10]]
            + [r["symbol"] for r in boards["volume_surges_board"][:6]]
        )
        precomputed_charts: Dict[str, Any] = {
            sym: full_results[sym]
            for sym in dict.fromkeys(precomputed_syms)
            if sym in full_results
        }
        # Also precompute 15m and 1d charts for Top 6 Picks so timeframe switching works even offline on GitHub Pages
        top_pick_syms = list(dict.fromkeys(
            [r["symbol"] for r in boards["bullish_board"][:3]]
            + [r["symbol"] for r in boards["bearish_board"][:3]]
        ))
        meta_by_sym = {u["symbol"]: u for u in universe}
        for sym in top_pick_syms:
            q = quotes_map.get(sym, {})
            meta = meta_by_sym.get(sym, {})
            for extra_tf in ("15m", "1d"):
                try:
                    tf_res = self.analyze_stock_order_block(
                        sym,
                        timeframe=extra_tf,
                        quote=q,
                        name=meta.get("name", sym),
                        sector=meta.get("sector", "Equities"),
                    )
                    if tf_res and tf_res.get("candles"):
                        precomputed_charts[f"{sym}_{extra_tf}"] = tf_res
                except Exception:
                    pass

        payload = {
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            **boards,
            "all_compact_rows": compact_rows,
            "precomputed_charts": precomputed_charts,
        }
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as exc:
            logger.debug("OrderBlock cache save notice: %s", exc)
        return payload

    def refresh_live_market_movements(
        self,
        board: Optional[Dict[str, Any]] = None,
        quotes_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Lightweight real-time board updater: updates live CMP, day change %, distance from OB zone,
        Market X-Ray breadth dots, Sector averages, and re-ranks Bullish/Bearish boards dynamically.
        """
        if board is None:
            board = self.build_market_board(force_refresh=False)
        rows = board.get("all_compact_rows") or (
            list(board.get("bullish_board") or []) + list(board.get("bearish_board") or [])
        )
        if not rows:
            return board

        if quotes_map is None:
            syms = list({str(r.get("symbol") or "").upper() for r in rows if r.get("symbol")})
            quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=12) if syms else {}

        updated_rows: List[Dict[str, Any]] = []
        seen = set()
        for r in rows:
            sym = str(r.get("symbol") or "").upper()
            if not sym or sym in seen:
                continue
            seen.add(sym)
            row = dict(r)
            q = quotes_map.get(sym, {})
            new_cmp = float(q.get("currentPrice") or 0.0)
            if new_cmp > 0:
                row["cmp"] = round(new_cmp, 2)
                row["day_change"] = round(float(q.get("change") or row.get("day_change") or 0.0), 2)
                row["day_change_pct"] = round(float(q.get("changePercent") or row.get("day_change_pct") or 0.0), 2)
                avg_d = max(0.4, float(row.get("avg_daily_move_pct") or 2.0))
                row["side"] = "BULLISH" if row["day_change_pct"] >= 0 else "BEARISH"
                mult = 1.15 if row.get("is_one_sided", True) else 0.75
                row["strength_score"] = round((abs(row["day_change_pct"]) / avg_d) * mult, 2)
                z_lvl = float(row.get("zone_level") or new_cmp)
                if z_lvl > 0:
                    row["dist_from_zone_pct"] = round(((new_cmp - z_lvl) / z_lvl) * 100.0, 2)
                lv = float(row.get("latest_vwap") or new_cmp)
                row["vwap_aligned"] = (new_cmp >= lv) if row["side"] == "BULLISH" else (new_cmp <= lv)
                if row["day_change_pct"] <= -7.0:
                    row["event_risk"] = True
            updated_rows.append(row)

        recomputed = self._rank_and_pick_boards(updated_rows)
        precomputed = dict(board.get("precomputed_charts") or {})
        for key, chart_obj in precomputed.items():
            sym_lookup = str(chart_obj.get("symbol") or key.split("_")[0]).upper()
            q = quotes_map.get(sym_lookup, {})
            if float(q.get("currentPrice") or 0.0) > 0:
                chart_obj["cmp"] = round(float(q["currentPrice"]), 2)
                chart_obj["day_change_pct"] = round(float(q.get("changePercent") or chart_obj.get("day_change_pct") or 0.0), 2)

        result = {
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            **recomputed,
            "all_compact_rows": updated_rows,
            "precomputed_charts": precomputed,
        }
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2)
        except Exception:
            pass
        return result
