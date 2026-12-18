import concurrent.futures
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from core.fundamental_analyst import FundamentalAnalyst, parse_float_safe
from core.market_data import MarketDataManager
from core.momentum_screener import MomentumScreener
from core.news_sentiment_analyst import NewsSentimentAnalyst
from core.screener_utils import (
    attach_catalyst_metadata,
    classify_cap_tier,
    evaluate_dynamic_trade_setup,
    extract_live_baseline_multiples,
    scale_live_valuation_fields,
)
from core.technical_analyst import TechnicalAnalyst
from core.universe_manager import UniverseManager

IST = timezone(timedelta(hours=5, minutes=30))


class HiddenGemsScreener:
    """
    Autonomous Small & Mid-Cap Hidden Gems Screener (Market Cap ₹500 – ₹35,000 Cr).

    Combines anti-bubble quality filters (ROCE >= 16%, ROE >= 14%, D/E <= 0.60x,
    3Y CFO/PAT >= 0.65x, P/E <= 88x, PEG <= 1.65x, Qtr Sales/PAT growth) with
    live technical alignment (20/50/200 EMAs, Wilder RSI, ATR targets & stop loss).

    Automatically refreshes prices, day change %, distance from 52W high,
    setup classification, and ranking as market prices move, and rotates newly
    qualifying NSE small/mid-caps in during full universe scans.
    """

    CACHE_FILE = Path(
        config.SCHEDULE_CONFIG.get("DAILY_HIDDEN_GEMS_FILE", config.CACHE_DIR / "hidden_gems_cache.json")
    )
    NSE_CATALOG = config.DATA_DIR / "nse_stocks.json"
    SMALL_CAP_MAX_CR = 15000.0
    MID_CAP_MAX_CR = 35000.0
    MIN_MCAP_CR = 500.0

    # Curated small & mid-cap hidden-gem seed universe merged with full NSE catalog
    HIDDEN_GEMS_SEED_STOCKS: List[Dict[str, str]] = [
        {"symbol": "FIEMIND", "name": "Fiem Industries Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "SJS", "name": "SJS Enterprises Ltd.", "sector": "Automobile and Auto Components"},
        {"symbol": "BAJAJCON", "name": "Bajaj Consumer Care Ltd.", "sector": "Fast Moving Consumer Goods"},
        {"symbol": "MARKSANS", "name": "Marksans Pharma Ltd.", "sector": "Healthcare"},
        {"symbol": "IGIL", "name": "International Gemological Institute (India) Ltd.", "sector": "Services"},
        {"symbol": "KAJARIACER", "name": "Kajaria Ceramics Ltd.", "sector": "Consumer Durables"},
        {"symbol": "CEMPRO", "name": "Cemindia Projects Ltd.", "sector": "Construction"},
        {"symbol": "ACUTAAS", "name": "Acutaas Chemicals Ltd.", "sector": "Healthcare"},
        {"symbol": "STYLAMIND", "name": "Stylam Industries Ltd.", "sector": "Consumer Durables"},
        {"symbol": "SHAILY", "name": "Shaily Engineering Plastics Ltd.", "sector": "Capital Goods"},
        {"symbol": "HONASA", "name": "Honasa Consumer Ltd.", "sector": "Fast Moving Consumer Goods"},
        {"symbol": "RRKABEL", "name": "R R Kabel Ltd.", "sector": "Capital Goods"},
    ]

    def __init__(self):
        self.market_data = MarketDataManager()
        self.tech_analyst = TechnicalAnalyst()
        self.fund_analyst = FundamentalAnalyst()
        self.news_analyst = NewsSentimentAnalyst()
        self.universe_mgr = UniverseManager()
        self.momentum_screener = MomentumScreener()
        self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    def _load_catalog_map(self) -> Dict[str, Dict[str, str]]:
        """Loads clean NSE catalog (Nifty Total Market 750 + Microcap 250) merged with seed gems."""
        catalog: Dict[str, Dict[str, str]] = {}
        try:
            for item in self.universe_mgr.refresh_universe(force=False):
                sym = str(item.get("symbol", "")).strip().upper()
                if sym:
                    catalog[sym] = {
                        "symbol": sym,
                        "name": item.get("name", sym),
                        "sector": item.get("sector", "Equities"),
                        "index_tier": item.get("index_tier", ""),
                    }
        except Exception:
            pass
        for item in self.HIDDEN_GEMS_SEED_STOCKS:
            sym = item["symbol"].strip().upper()
            if sym not in catalog:
                catalog[sym] = dict(item)
        return catalog

    @classmethod
    def classify_cap_tier(cls, mcap_cr: float) -> str:
        """Categorizes market capitalization into Small Cap vs Mid Cap."""
        return classify_cap_tier(mcap_cr)

    @classmethod
    def passes_fundamental_gate(cls, fund: Dict[str, Any], is_seed: bool = False) -> bool:
        """Applies Small/Mid-Cap sector-aware quality, cash-conversion, forensic, and anti-bubble gates."""
        if not isinstance(fund, dict) or not fund.get("metrics"):
            return False

        m = fund.get("metrics", {})
        inf = fund.get("inflection", {})
        bi = fund.get("balance_inst", {})

        mcap_cr = parse_float_safe(m.get("market_cap_cr")) or 0.0
        pe = parse_float_safe(m.get("stock_pe")) or 0.0
        peg = parse_float_safe(m.get("peg_ratio"))
        roce = parse_float_safe(m.get("roce_pct")) or 0.0
        roe = parse_float_safe(m.get("roe_pct")) or 0.0
        de = bi.get("debt_to_equity")
        ic = bi.get("interest_coverage")
        other_inc_pct = bi.get("other_income_pct_pat")
        pledge = float(bi.get("promoter_pledge_pct") or 0.0)
        cfo_pat = bi.get("cfo_to_pat_3y")
        is_fin = bool(bi.get("is_financial_sector") or inf.get("is_financial_sector"))

        pat_yoy = inf.get("qtr_pat_yoy_pct")
        sales_yoy = inf.get("qtr_sales_yoy_pct")

        max_mcap = cls.MID_CAP_MAX_CR if not is_seed else 38000.0
        if not (cls.MIN_MCAP_CR <= mcap_cr <= max_mcap):
            return False
        if pledge > 5.0:
            return False
        if other_inc_pct is not None and float(other_inc_pct) > 30.0:
            return False

        if is_fin:
            if roe < 15.0:
                return False
        else:
            if roce < 16.0 or roe < 14.0:
                return False
            if de is not None and float(de) > 0.60:
                return False
            if ic is not None and float(ic) < 2.5:
                return False
            if cfo_pat is not None and float(cfo_pat) < 0.65:
                return False

        if pe <= 0 or pe > 88.0:
            return False
        if peg is not None and peg > 1.65:
            return False

        has_growth = ((pat_yoy or 0.0) >= 12.0) or ((sales_yoy or 0.0) >= 15.0 and (pat_yoy or 0.0) >= 8.0)
        if not has_growth:
            return False

        return True

    @staticmethod
    def _evaluate_dynamic_setup(
        cmp: float,
        ema20: float,
        ema50: float,
        ema200: float,
        h52: float,
        rsi: float,
        atr: float,
        fund_score: float,
        roce: float,
        pe: float,
        peg: Optional[float],
        day_change_pct: float = 0.0,
        vol_ratio: float = 1.0,
        up_down_vol: float = 1.0,
    ) -> Dict[str, Any]:
        """Recomputes live setup status, entry pocket, targets, stop loss, and gem score from current price."""
        dyn = evaluate_dynamic_trade_setup(
            cmp=cmp,
            ema20=ema20,
            ema50=ema50,
            ema200=ema200,
            h52=h52,
            rsi=rsi,
            atr=atr,
            day_change_pct=day_change_pct,
            vol_ratio=vol_ratio,
            up_down_vol=up_down_vol,
        )
        val_pts = 8.5 if ((pe > 0 and pe <= 26.0) or (peg is not None and peg <= 0.6)) else (7.0 if pe <= 40.0 else 5.2)
        roce_bonus = 0.4 if roce >= 28.0 else 0.0
        gem_score = max(
            1.0,
            min(round((fund_score * 0.55) + (dyn["tech_score"] * 0.30) + (val_pts * 0.15) + roce_bonus, 1), 10.0),
        )
        dyn["gem_score"] = gem_score
        return dyn

    def _collect_candidate_pool(self, max_new_audits: int = 24) -> List[Dict[str, Any]]:
        """
        Collects seed gems, clean v4 cached small/mid-caps, and incrementally audits
        uncached Smallcap / Microcap / Midcap RS leaders from the 755-stock universe.
        """
        catalog = self._load_catalog_map()
        seed_syms = {s["symbol"].upper() for s in self.HIDDEN_GEMS_SEED_STOCKS}
        pool: Dict[str, Dict[str, Any]] = {}

        # 1. Always audit curated seed small/mid-cap gems
        for sym in seed_syms:
            meta = catalog.get(sym, {"symbol": sym, "name": sym, "sector": "Equities"})
            fund = self.fund_analyst.analyze(sym)
            if self.passes_fundamental_gate(fund, is_seed=True):
                pool[sym] = {"meta": meta, "fund": fund, "is_seed": True}

        # 2. Scan clean v4 cached fundamental audits across the full NSE universe
        fund_dir = self.fund_analyst.CACHE_DIR
        if fund_dir.exists():
            for fp in fund_dir.glob("*.json"):
                sym = fp.stem.upper()
                if sym in pool:
                    continue
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        fund = json.load(f)
                    if int(fund.get("schema_version") or 0) < FundamentalAnalyst.SCHEMA_VERSION:
                        continue
                    if self.passes_fundamental_gate(fund, is_seed=False):
                        meta = catalog.get(sym, {"symbol": sym, "name": sym, "sector": "Equities"})
                        pool[sym] = {"meta": meta, "fund": fund, "is_seed": False}
                except Exception:
                    continue

        # 3. Expand discovery into uncached Small/Mid/Microcap NSE leaders with positive RS
        try:
            weekly = self.momentum_screener.scan_full_nse_weekly(force_refresh=False)
        except Exception:
            weekly = []
        weekly_map = {str(w.get("symbol", "")).upper(): w for w in weekly if w.get("symbol")}

        prioritized_uncached = [
            meta for sym, meta in catalog.items()
            if sym not in pool
            and (
                "Small" in str(meta.get("index_tier", ""))
                or "Micro" in str(meta.get("index_tier", ""))
                or float((weekly_map.get(sym) or {}).get("rs_rank_pct") or 0.0) >= 60.0
            )
        ]
        prioritized_uncached.sort(
            key=lambda m: float((weekly_map.get(m["symbol"]) or {}).get("rs_rank_pct") or 40.0),
            reverse=True,
        )

        audits = 0
        for meta in prioritized_uncached:
            if audits >= max_new_audits:
                break
            sym = meta["symbol"]
            cfp = fund_dir / f"{sym}.json"
            if cfp.exists():
                try:
                    with open(cfp, "r", encoding="utf-8") as f:
                        cd = json.load(f)
                    if int(cd.get("schema_version") or 0) >= FundamentalAnalyst.SCHEMA_VERSION:
                        continue
                except Exception:
                    pass
            audits += 1
            fund = self.fund_analyst.analyze(sym, force_refresh=False)
            if self.passes_fundamental_gate(fund, is_seed=False):
                pool[sym] = {"meta": meta, "fund": fund, "is_seed": False, "weekly": weekly_map.get(sym, {})}

        for sym, item in pool.items():
            if "weekly" not in item:
                item["weekly"] = weekly_map.get(sym, {})

        return list(pool.values())

    def _audit_gem_live(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Combines verified fundamental audit with live market price & technical structure."""
        meta = item["meta"]
        fund = item["fund"]
        weekly = item.get("weekly") or {}
        sym = meta["symbol"]

        try:
            catalyst = attach_catalyst_metadata(sym, meta.get("name", sym), self.news_analyst)
            if catalyst.get("has_governance_risk"):
                return None

            q = self.market_data.get_quote_and_overview(sym)
            df = self.market_data.get_historical_candles(sym, period="1y", interval="1d")
            cmp = float(q.get("currentPrice") or 0.0)
            if cmp <= 0 and not df.empty:
                cmp = float(df["Close"].iloc[-1])
            if cmp <= 0:
                return None

            h52 = float(q.get("fiftyTwoWeekHigh") or (df["High"].max() if not df.empty else cmp))
            l52 = float(q.get("fiftyTwoWeekLow") or (df["Low"].min() if not df.empty else cmp))
            day_chg = float(q.get("change") or 0.0)
            day_chg_pct = float(q.get("changePercent") or 0.0)

            tech = self.tech_analyst.analyze(df) if (not df.empty and len(df) >= 30) else {}
            ema20 = float(tech.get("ema_20") or round(cmp * 0.98, 2))
            ema50 = float(tech.get("ema_50") or round(cmp * 0.95, 2))
            ema200 = float(tech.get("ema_200") or round(cmp * 0.90, 2))
            atr = float(tech.get("atr") or round(cmp * 0.025, 2))
            vol_ratio = float(tech.get("volume_ratio") or 1.0)
            up_down_vol = float(tech.get("up_down_vol_ratio") or TechnicalAnalyst.compute_up_down_volume_ratio(df))
            rsi = TechnicalAnalyst.latest_wilder_rsi(df["Close"], 14) if not df.empty else 50.0

            ret_1m = float(weekly.get("ret_1m") or 0.0)
            ret_3m = float(weekly.get("ret_3m") or 0.0)
            ret_1y = float(weekly.get("ret_1y") or 0.0)
            if not df.empty and len(df) >= 2 and not weekly:
                closes = df["Close"]
                ret_1m = round(((cmp / float(closes.iloc[-min(22, len(closes))])) - 1.0) * 100.0, 1)
                ret_3m = round(((cmp / float(closes.iloc[-min(64, len(closes))])) - 1.0) * 100.0, 1)
                ret_1y = round(((cmp / float(closes.iloc[0])) - 1.0) * 100.0, 1)

            rs_rank_pct = float(weekly.get("rs_rank_pct") or max(40.0, min(95.0, 50.0 + (ret_1y * 0.5))))
            multiples = extract_live_baseline_multiples(fund, cmp)
            live_mcap = multiples["mcap_cr"] or 0.0
            live_pe = multiples["pe"] or 0.0
            peg = multiples["peg"]

            m = fund.get("metrics", {})
            inf = fund.get("inflection", {})
            bi = fund.get("balance_inst", {})

            roce = parse_float_safe(m.get("roce_pct")) or 0.0
            roe = parse_float_safe(m.get("roe_pct")) or 0.0
            fund_score = float(fund.get("score") or 7.0)
            cap_tier = self.classify_cap_tier(live_mcap)

            dyn = self._evaluate_dynamic_setup(
                cmp=cmp,
                ema20=ema20,
                ema50=ema50,
                ema200=ema200,
                h52=h52,
                rsi=rsi,
                atr=atr,
                fund_score=fund_score,
                roce=roce,
                pe=live_pe,
                peg=peg,
                day_change_pct=day_chg_pct,
                vol_ratio=vol_ratio,
                up_down_vol=up_down_vol,
            )

            pat_yoy = float(inf.get("qtr_pat_yoy_pct") or 0.0)
            opm_bps = float(inf.get("opm_expansion_bps") or 0.0)
            inst_delta = float(bi.get("inst_4q_delta_pct") or 0.0)
            if peg is not None and peg <= 0.85 and opm_bps >= 50:
                gem_archetype = "💎 Value + Margin Inflection"
            elif pat_yoy >= 25.0 and opm_bps >= 100:
                gem_archetype = "🌱 Operating Leverage Turnaround"
            elif inst_delta >= 0.75:
                gem_archetype = "🏛️ Small-Cap Institutional Favorite"
            else:
                gem_archetype = "🚀 Under-Radar Compounder"

            strengths = fund.get("strengths", [])[:3]
            thesis_summary = "; ".join(strengths) if strengths else f"ROCE {roce:.1f}%, Low Debt & Earnings Inflection"

            return {
                "symbol": sym,
                "name": meta.get("name", sym),
                "sector": meta.get("sector", "Equities"),
                "cap_tier": cap_tier,
                "mcap_cr": live_mcap,
                "base_screener_cmp": multiples["base_screener_cmp"],
                "base_mcap_cr": multiples["base_mcap_cr"],
                "base_pe": multiples["base_pe"],
                "base_peg": multiples["base_peg"],
                "cmp": round(cmp, 2),
                "day_change": round(day_chg, 2),
                "day_change_pct": round(day_chg_pct, 2),
                "h52": round(h52, 2),
                "l52": round(l52, 2),
                "dist_52w": dyn["dist_52w"],
                "pe": live_pe,
                "peg": peg,
                "roce": round(roce, 1),
                "roe": round(roe, 1),
                "debt_to_equity": bi.get("debt_to_equity"),
                "cfo_to_pat_3y": bi.get("cfo_to_pat_3y"),
                "qtr_sales_yoy_pct": inf.get("qtr_sales_yoy_pct"),
                "qtr_pat_yoy_pct": inf.get("qtr_pat_yoy_pct"),
                "opm_latest_pct": inf.get("opm_latest_pct"),
                "opm_expansion_bps": inf.get("opm_expansion_bps"),
                "promoter_pct": bi.get("promoter_pct"),
                "inst_4q_delta_pct": inst_delta,
                "rs_rank_pct": round(rs_rank_pct, 1),
                "up_down_vol_ratio": round(up_down_vol, 2),
                "gem_archetype": gem_archetype,
                "latest_catalyst": catalyst.get("latest_catalyst", ""),
                "filings_count": catalyst.get("filings_count", 0),
                "fund_score": fund_score,
                "tech_score": dyn["tech_score"],
                "gem_score": dyn["gem_score"],
                "rsi": rsi,
                "ema_20": round(ema20, 2),
                "ema_50": round(ema50, 2),
                "ema_200": round(ema200, 2),
                "atr": round(atr, 2),
                "volume_ratio": round(vol_ratio, 2),
                "ret_1m": ret_1m,
                "ret_3m": ret_3m,
                "ret_1y": ret_1y,
                "setup_status": dyn["setup_status"],
                "status_key": dyn["status_key"],
                "status_color": dyn["status_color"],
                "suggested_entry": dyn["suggested_entry"],
                "target_1": dyn["target_1"],
                "target_2": dyn["target_2"],
                "stop_loss": dyn["stop_loss"],
                "risk_reward": dyn["risk_reward"],
                "thesis": thesis_summary,
                "is_seed": item.get("is_seed", False),
            }
        except Exception:
            return None

    def _save_cache(self, stocks: List[Dict[str, Any]]) -> None:
        payload = {
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            "total_found": len(stocks),
            "stocks": stocks,
        }
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass

    def refresh_live_market_movements(
        self,
        gems: Optional[List[Dict[str, Any]]] = None,
        quotes_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Updates CMP, Day Change %, Market Cap, P/E, Distance from 52W High,
        Setup Status, Entry/Targets/Stop-Loss, and ranking dynamically as market moves.
        """
        if gems is None:
            gems = self.scan_hidden_gems(force_refresh=False, sync_live_prices=False)
        if not gems:
            return []

        if quotes_map is None:
            syms = [g["symbol"] for g in gems if g.get("symbol")]
            quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=10) if syms else {}

        updated: List[Dict[str, Any]] = []
        for g in gems:
            row = dict(g)
            sym = str(row.get("symbol", "")).upper()
            scale_live_valuation_fields(row, quotes_map.get(sym, {}))

            cat = attach_catalyst_metadata(sym, row.get("name", sym), self.news_analyst)
            if cat.get("has_governance_risk"):
                continue
            if cat.get("latest_catalyst"):
                row["latest_catalyst"] = cat["latest_catalyst"]
                row["filings_count"] = cat.get("filings_count", row.get("filings_count", 0))

            dyn = self._evaluate_dynamic_setup(
                cmp=float(row.get("cmp") or 0.0),
                ema20=float(row.get("ema_20") or row.get("cmp") or 0.0),
                ema50=float(row.get("ema_50") or row.get("cmp") or 0.0),
                ema200=float(row.get("ema_200") or row.get("cmp") or 0.0),
                h52=float(row.get("h52") or row.get("cmp") or 0.0),
                rsi=float(row.get("rsi") or 50.0),
                atr=float(row.get("atr") or (float(row.get("cmp") or 100.0) * 0.025)),
                fund_score=float(row.get("fund_score") or 7.0),
                roce=float(row.get("roce") or 20.0),
                pe=float(row.get("pe") or 25.0),
                peg=row.get("peg"),
                day_change_pct=float(row.get("day_change_pct") or 0.0),
                vol_ratio=float(row.get("volume_ratio") or 1.0),
                up_down_vol=float(row.get("up_down_vol_ratio") or 1.0),
            )
            row.update(dyn)
            updated.append(row)

        updated.sort(
            key=lambda x: (
                x.get("gem_score", 0.0),
                1 if x.get("status_key") in ("breakout", "pullback") else 0,
                x.get("fund_score", 0.0),
                x.get("day_change_pct", 0.0),
            ),
            reverse=True,
        )
        self._save_cache(updated)
        return updated

    def scan_hidden_gems(self, force_refresh: bool = False, sync_live_prices: bool = False) -> List[Dict[str, Any]]:
        """Returns live-updated Small & Mid-Cap Hidden Gems list from NSE universe + curated seeds."""
        if not force_refresh and self.CACHE_FILE.exists():
            try:
                age_sec = time.time() - self.CACHE_FILE.stat().st_mtime
                with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                stocks = cached.get("stocks", []) if isinstance(cached, dict) else []
                if stocks and age_sec < 1800:
                    if sync_live_prices and age_sec > 120:
                        return self.refresh_live_market_movements(stocks)
                    return stocks
            except Exception:
                pass

        pool = self._collect_candidate_pool()
        results: List[Dict[str, Any]] = []
        if pool:
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                for res in executor.map(self._audit_gem_live, pool):
                    if res is not None:
                        results.append(res)

        results.sort(
            key=lambda x: (
                x.get("gem_score", 0.0),
                1 if x.get("status_key") in ("breakout", "pullback") else 0,
                x.get("fund_score", 0.0),
                x.get("roce", 0.0),
            ),
            reverse=True,
        )
        self._save_cache(results)
        return results
