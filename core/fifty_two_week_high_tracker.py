import json
import time
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import requests
import pandas as pd
from core.market_data import MarketDataManager
from core.news_sentiment_analyst import NewsSentimentAnalyst
from core.screener_utils import (
    attach_catalyst_metadata,
    extract_live_baseline_multiples,
    scale_live_valuation_fields,
)
from core.technical_analyst import TechnicalAnalyst
from core.fundamental_analyst import FundamentalAnalyst, parse_float_safe
from core.universe_manager import UniverseManager

class FiftyTwoWeekHighTracker:
    """
    Tracks and deeply analyzes stocks trading at or near 52-Week Highs on NSE India.
    Provides Stage-2 breakout verification, institutional volume expansion checks,
    and actionable senior fund manager buy entry setups with targets and stop losses.
    """

    from config import CACHE_DIR, DATA_DIR
    CACHE_FILE = CACHE_DIR / "fifty_two_week_high_cache.json"
    NSE_CATALOG = DATA_DIR / "nse_stocks.json"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    def __init__(self):
        self.market_data = MarketDataManager()
        self.tech_analyst = TechnicalAnalyst()
        self.fund_analyst = FundamentalAnalyst()
        self.news_analyst = NewsSentimentAnalyst()
        self.universe_mgr = UniverseManager()
        self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    def load_universe(self) -> List[Dict[str, str]]:
        """Loads clean NSE catalog prioritized with breakout liquidity benchmarks."""
        priority_symbols = [
            "LAURUSLABS", "DIVISLAB", "AUROPHARMA", "ANANDRATHI", "ADANIPORTS",
            "ATHERENERG", "ASAHIINDIA", "ANTHEM", "TRENT", "DIXON", "PERSISTENT",
            "POLYCAB", "BSE", "CDSL", "HAL", "BEL", "ZOMATO", "SOLARINDS",
            "MAZDOCK", "COCHINSHIP", "AMBER", "KPITTECH", "APARINDS", "PRESTIGE",
            "BHARTIARTL", "TATAMOTORS", "SUNPHARMA", "CIPLA", "CUMMINSIND", "BHEL",
            "HCLTECH", "ICICIBANK", "SBIN", "HDFCBANK", "WIPRO", "RELIANCE", "INFY",
            "KOTAKBANK", "LT", "ITC", "SUZLON", "KAYNES"
        ]

        all_stocks = []
        try:
            all_stocks = self.universe_mgr.refresh_universe(force=False)
        except Exception:
            if self.NSE_CATALOG.exists():
                try:
                    with open(self.NSE_CATALOG, "r", encoding="utf-8") as f:
                        all_stocks = json.load(f)
                except Exception:
                    pass

        stock_map = {s["symbol"]: s for s in all_stocks if s.get("symbol")}
        curated_list = []

        for sym in priority_symbols:
            if sym in stock_map:
                curated_list.append(stock_map[sym])
            else:
                curated_list.append({"symbol": sym, "name": sym, "sector": "Equities"})

        seen = set(priority_symbols)
        for s in all_stocks:
            sym = s.get("symbol", "")
            if sym and sym not in seen:
                seen.add(sym)
                curated_list.append(s)

        return curated_list

    @staticmethod
    def _build_setup_fields(
        sym: str,
        cmp: float,
        h52: float,
        dist: float,
        ema20: float,
        ema50: float,
        rsi: float,
        vol_surge: float,
        ret_1y: float,
    ) -> Dict[str, Any]:
        """Computes live breakout quality classification, entry pocket, Fibonacci targets, and stop-loss."""
        if dist <= 0.5:
            quality = "🔥 Fresh 52W / All-Time High Breakout"
            quality_badge = "#059669"
            conviction = "High (Stage-2 Mark-up Expansion)"
        elif dist <= 2.0 and vol_surge >= 1.2:
            quality = "⚡ High-Momentum Base Breakout"
            quality_badge = "#2563eb"
            conviction = "Very High (Institutional Accumulation)"
        elif dist <= 3.5 and rsi <= 68.0:
            quality = "🎯 Buy-on-Dip Pullback Setup"
            quality_badge = "#7c3aed"
            conviction = "Optimal Risk-Reward Entry"
        else:
            quality = "⚠️ Extended Momentum - Watch For Retest"
            quality_badge = "#d97706"
            conviction = "Moderate (Wait for 20-EMA Cushion)"

        lower_entry = round(max(cmp * 0.97, ema20), 2)
        upper_entry = round(cmp * 1.005, 2)
        suggested_entry = f"₹{lower_entry:,.2f} — ₹{upper_entry:,.2f}"

        target_1 = round(max(h52 * 1.09, cmp * 1.10), 2)
        target_2 = round(max(h52 * 1.21, cmp * 1.24), 2)
        stop_loss = round(min(lower_entry * 0.94, ema50 if ema50 > 0 else cmp * 0.92), 2)
        if stop_loss >= cmp:
            stop_loss = round(cmp * 0.92, 2)

        risk = cmp - stop_loss
        reward = target_1 - cmp
        rr_ratio = f"1 : {round(reward / (risk + 1e-6), 1)}" if risk > 0 else "1 : 2.5"

        strategy = (
            f"<b>{sym}</b> is exhibiting stellar institutional sponsorship, currently trading within "
            f"<b>{dist}% of its 52-week peak (₹{h52:,.2f})</b> with a 1-year return of <b>+{ret_1y}%</b>. "
            f"Price action is trending decisively above the 20-Day EMA (₹{ema20:,.2f}) and 50-Day EMA (₹{ema50:,.2f}) "
            f"supported by an RSI of <b>{rsi}</b> and volume surge factor of <b>{vol_surge}x</b>. "
            f"<b>Fund Manager Action:</b> Accumulate within the <b>{suggested_entry}</b> pocket. "
            f"Ride the Stage-2 markup targeting <b>₹{target_1:,.2f}</b> (Target 1) and <b>₹{target_2:,.2f}</b> (Target 2), "
            f"maintaining a protective stop loss at <b>₹{stop_loss:,.2f}</b>."
        )

        return {
            "quality": quality,
            "quality_badge": quality_badge,
            "conviction": conviction,
            "suggested_entry": suggested_entry,
            "target_1": target_1,
            "target_2": target_2,
            "stop_loss": stop_loss,
            "risk_reward": rr_ratio,
            "buy_strategy": strategy,
        }

    def _save_cache(self, qualifying_stocks: List[Dict[str, Any]]) -> None:
        payload = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_found": len(qualifying_stocks),
            "stocks": qualifying_stocks,
        }
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass

    def refresh_live_market_movements(
        self,
        stocks: Optional[List[Dict[str, Any]]] = None,
        quotes_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Dynamically updates live CMP, Day Change %, 52W peak proximity, breakout quality,
        targets, stop-loss, catalyst badges, and re-sorts closest-to-52W-high leaders first.
        """
        if stocks is None:
            stocks = self.scan_52_week_highs(force_refresh=False)
        if not stocks:
            return []

        if quotes_map is None:
            syms = [str(s["symbol"]).upper() for s in stocks if s.get("symbol")]
            quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=12) if syms else {}

        updated: List[Dict[str, Any]] = []
        for s in stocks:
            row = dict(s)
            sym = str(row.get("symbol", "")).upper()
            active_cmp = scale_live_valuation_fields(row, quotes_map.get(sym, {}))

            cat = attach_catalyst_metadata(sym, row.get("name", sym), self.news_analyst)
            if cat.get("has_governance_risk"):
                continue
            if cat.get("latest_catalyst"):
                row["latest_catalyst"] = cat["latest_catalyst"]
                row["filings_count"] = cat.get("filings_count", row.get("filings_count", 0))

            setup = self._build_setup_fields(
                sym=sym,
                cmp=active_cmp,
                h52=float(row.get("h52") or active_cmp),
                dist=float(row.get("dist_52w") or 0.0),
                ema20=float(row.get("ema20") or active_cmp),
                ema50=float(row.get("ema50") or active_cmp),
                rsi=float(row.get("rsi") or 60.0),
                vol_surge=float(row.get("vol_surge") or 1.0),
                ret_1y=float(row.get("ret_1y") or 0.0),
            )
            row.update(setup)
            updated.append(row)

        updated.sort(key=lambda x: (x.get("dist_52w", 99.0), -float(x.get("day_change_pct") or 0.0)))
        self._save_cache(updated)
        return updated

    def scan_52_week_highs(self, max_distance_pct: float = 3.5, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        Scans universe for stocks within max_distance_pct (default 3.5%) of their 52-week high,
        then performs deep 360-degree technical and fundamental audits.
        """
        if not force_refresh and self.CACHE_FILE.exists():
            try:
                with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                    cached_time = cached.get("timestamp", "")
                    # 1-hour cache validity
                    if cached_time:
                        dt = datetime.strptime(cached_time, "%Y-%m-%d %H:%M:%S")
                        if (datetime.now() - dt).total_seconds() < 3600:
                            return cached.get("stocks", [])
            except Exception:
                pass

        universe = self.load_universe()
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Scanning {len(universe)} NSE stocks for 52-Week High Breakouts...")

        qualifying_stocks = []
        
        def _check_stock(s):
            sym = s["symbol"]
            q = self.market_data.get_quote_and_overview(sym)
            cmp = q.get("currentPrice", 0.0)
            h52 = q.get("fiftyTwoWeekHigh", 0.0)
            l52 = q.get("fiftyTwoWeekLow", 0.0)
            
            if h52 > 0 and cmp > 0:
                dist = round(((h52 - cmp) / h52) * 100, 2)
                if dist <= max_distance_pct:
                    return {
                        "symbol": sym,
                        "name": s.get("name", sym),
                        "sector": s.get("sector", "Equities"),
                        "cmp": cmp,
                        "h52": h52,
                        "l52": l52,
                        "dist_52w": dist,
                        "day_change": q.get("change", 0.0),
                        "day_change_pct": q.get("changePercent", 0.0),
                        "volume": q.get("volume", 0)
                    }
            return None

        with ThreadPoolExecutor(max_workers=14) as executor:
            raw_hits = [item for item in executor.map(_check_stock, universe) if item]

        print(f"  -> Found {len(raw_hits)} stocks at/near 52W High. Performing Deep 360° Audits...")

        # Deep audit for qualifying 52W high stocks (concurrent to prevent slow sequential bottleneck)
        with ThreadPoolExecutor(max_workers=6) as deep_exec:
            qualifying_stocks = [res for res in deep_exec.map(self._deep_analyze_stock, raw_hits) if res]

        # Sort by proximity to 52W high (closest to high first)
        qualifying_stocks.sort(key=lambda x: x["dist_52w"])

        # Cache results
        payload = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_found": len(qualifying_stocks),
            "stocks": qualifying_stocks
        }
        with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        return qualifying_stocks

    def _deep_analyze_stock(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Performs deep technical, momentum, fundamental and buy setup calculation."""
        sym = item["symbol"]
        cmp = item["cmp"]
        h52 = item["h52"]
        l52 = item["l52"]
        dist = item["dist_52w"]

        catalyst = attach_catalyst_metadata(sym, item.get("name", sym), self.news_analyst)
        if catalyst.get("has_governance_risk"):
            return None

        # 1. Fetch Historical Candles for Moving Averages & Returns
        df = self.market_data.get_historical_candles(sym, period="1y", interval="1d")
        rsi = 60.0
        ema20 = round(cmp * 0.96, 2)
        ema50 = round(cmp * 0.91, 2)
        ema200 = round(cmp * 0.82, 2)
        vol_surge = 1.2
        up_down_vol = 1.0
        ret_1m = 5.0
        ret_3m = 18.0
        ret_6m = 35.0
        ret_1y = 75.0

        if not df.empty and len(df) >= 30:
            tech = self.tech_analyst.analyze(df)
            rsi = tech.get("rsi", 60.0)
            ema20 = tech.get("ema_20", ema20)
            ema50 = tech.get("ema_50", ema50)
            ema200 = tech.get("ema_200", ema200)
            vol_surge = tech.get("volume_ratio", vol_surge)
            up_down_vol = tech.get("up_down_vol_ratio", 1.0)

            closes = df["Close"].dropna().tolist()
            if len(closes) >= 20:
                ret_1m = round(((cmp - closes[-20]) / closes[-20]) * 100, 1)
            if len(closes) >= 60:
                ret_3m = round(((cmp - closes[-60]) / closes[-60]) * 100, 1)
            if len(closes) >= 120:
                ret_6m = round(((cmp - closes[-120]) / closes[-120]) * 100, 1)
            if len(closes) >= 200:
                ret_1y = round(((cmp - closes[0]) / closes[0]) * 100, 1)

        # 2. Fundamentals (reads normalized Screener metrics cleanly)
        fund = self.fund_analyst.analyze(sym)
        metrics = fund.get("metrics", {})
        inflection = fund.get("inflection", {})
        balance_inst = fund.get("balance_inst", {})
        multiples = extract_live_baseline_multiples(fund, cmp)

        pe = multiples["pe"] or (parse_float_safe(metrics.get("stock_pe")) or 0.0)
        roce = parse_float_safe(metrics.get("roce_pct")) or 0.0
        roe = parse_float_safe(metrics.get("roe_pct")) or 0.0
        mcap_cr = multiples["mcap_cr"] or (parse_float_safe(metrics.get("market_cap_cr")) or 0.0)
        de_ratio = parse_float_safe(metrics.get("debt_to_equity"))
        opm_exp_bps = inflection.get("opm_expansion_bps")
        qtr_pat_yoy = inflection.get("qtr_pat_yoy_pct")
        fii_dii_delta = balance_inst.get("inst_4q_delta_pct", 0.0)
        fund_score = fund.get("score", 5.0)
        inflection_score = fund.get("inflection_score", 5.0)

        setup = self._build_setup_fields(sym, cmp, h52, dist, ema20, ema50, rsi, vol_surge, ret_1y)

        return {
            "symbol": sym,
            "name": item["name"],
            "sector": item["sector"],
            "cmp": cmp,
            "h52": h52,
            "l52": l52,
            "dist_52w": dist,
            "day_change": item["day_change"],
            "day_change_pct": item["day_change_pct"],
            "base_screener_cmp": multiples["base_screener_cmp"],
            "base_mcap_cr": multiples["base_mcap_cr"],
            "base_pe": multiples["base_pe"],
            "base_peg": multiples["base_peg"],
            "rsi": rsi,
            "ema20": ema20,
            "ema50": ema50,
            "ema200": ema200,
            "vol_surge": vol_surge,
            "up_down_vol_ratio": up_down_vol,
            "ret_1m": ret_1m,
            "ret_3m": ret_3m,
            "ret_6m": ret_6m,
            "ret_1y": ret_1y,
            "pe": pe,
            "peg": multiples["peg"],
            "roce": roce,
            "roe": roe,
            "mcap_cr": mcap_cr,
            "debt_to_equity": de_ratio,
            "opm_expansion_bps": opm_exp_bps,
            "qtr_pat_yoy_pct": qtr_pat_yoy,
            "fii_dii_delta_pct": fii_dii_delta,
            "fund_score": fund_score,
            "inflection_score": inflection_score,
            "latest_catalyst": catalyst.get("latest_catalyst", ""),
            "filings_count": catalyst.get("filings_count", 0),
            **setup,
        }

if __name__ == "__main__":
    tracker = FiftyTwoWeekHighTracker()
    stocks = tracker.scan_52_week_highs(force_refresh=True)
    print(f"\nDiscovered {len(stocks)} 52-Week High Leaders:")
    for s in stocks[:8]:
        print(f"  -> {s['symbol']:12} | CMP: ₹{s['cmp']:<8} | 52W: ₹{s['h52']:<8} | Dist: {s['dist_52w']}% | 1Y: +{s['ret_1y']}% | Setup: {s['quality']}")
