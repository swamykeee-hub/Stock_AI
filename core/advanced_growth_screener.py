import concurrent.futures
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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

logger = logging.getLogger("STOCK_AI.AdvancedGrowthScreener")
IST = timezone(timedelta(hours=5, minutes=30))


class AdvancedGrowthScreener:
    """
    Autonomous Advanced Growing Stocks & Earnings Accelerators Screener.

    Identifies scalable Indian equities delivering:
      - Multi-quarter YoY / Sequential Revenue & PAT/EPS acceleration
      - Operating Margin (OPM) expansion & Capex (CWIP) reinvestment runway
      - High capital efficiency (ROCE/ROE) & healthy CFO-to-PAT cash conversion
      - Institutional (FII/DII) accumulation + Relative Strength (RS Percentile >= 55)
      - Clean forensic & NSE corporate-announcement governance hygiene

    Dynamically recalculates live prices, day change %, distance from 52W High,
    MCap/PE/PEG multiples, breakout vs pullback setups, ATR targets/stop-loss,
    and re-sorts rankings as market movements unfold.
    """

    CACHE_FILE = Path(config.CACHE_DIR / "advanced_growth_cache.json")

    def __init__(self):
        self.market_data = MarketDataManager()
        self.tech_analyst = TechnicalAnalyst()
        self.fund_analyst = FundamentalAnalyst()
        self.news_analyst = NewsSentimentAnalyst()
        self.universe_mgr = UniverseManager()
        self.momentum_screener = MomentumScreener()
        self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def passes_growth_gate(fund: Dict[str, Any]) -> bool:
        """
        Strict multi-quarter earnings acceleration, margin expansion, capital quality,
        and forensic hygiene gate.
        """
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
        is_fin = bool(bi.get("is_financial_sector") or inf.get("is_financial_sector"))

        if mcap_cr < 1000.0:
            return False
        if pe <= 0 or pe > 125.0:
            return False
        if peg is not None and peg > 2.2:
            return False

        pledge = float(bi.get("promoter_pledge_pct") or 0.0)
        if pledge > 8.0:
            return False

        other_inc_pct = bi.get("other_income_pct_pat")
        if other_inc_pct is not None and float(other_inc_pct) > 25.0:
            return False

        if is_fin:
            if roe < 14.0:
                return False
        else:
            if roce < 15.0 or roe < 12.0:
                return False
            de = bi.get("debt_to_equity")
            if de is not None and float(de) > 0.85:
                return False
            ic = bi.get("interest_coverage")
            if ic is not None and float(ic) < 3.0:
                return False
            cfo_pat = bi.get("cfo_to_pat_3y")
            if cfo_pat is not None and float(cfo_pat) < 0.55:
                return False

        pat_yoy = float(inf.get("qtr_pat_yoy_pct") or 0.0)
        sales_yoy = float(inf.get("qtr_sales_yoy_pct") or 0.0)
        opm_bps = float(inf.get("opm_expansion_bps") or 0.0)
        seq_accel = bool(inf.get("is_sequential_pat_accel") or inf.get("is_yoy_growth_accel"))

        strong_combo = pat_yoy >= 18.0 and sales_yoy >= 12.0
        accel_combo = seq_accel and pat_yoy >= 14.0 and sales_yoy >= 8.0
        margin_combo = opm_bps >= 100.0 and pat_yoy >= 15.0 and sales_yoy >= 10.0

        return strong_combo or accel_combo or margin_combo

    @staticmethod
    def _classify_growth_archetype(
        pat_yoy: float,
        sales_yoy: float,
        opm_bps: float,
        seq_accel: bool,
        cwip_to_fa: float,
        inst_delta: float,
        rs_rank_pct: float,
    ) -> Tuple[str, str]:
        """Assigns an institutional growth archetype label and machine filter key."""
        if (seq_accel or (pat_yoy >= 25.0 and sales_yoy >= 18.0)) and opm_bps >= 75:
            return "🚀 3Q Earnings Accelerator", "accelerator"
        if opm_bps >= 100 or cwip_to_fa >= 10.0:
            return "⚡ OPM + Capex Inflection", "inflection"
        if inst_delta >= 0.75 and rs_rank_pct >= 72.0:
            return "🏛️ Institutional Growth Leader", "institutional"
        if seq_accel or pat_yoy >= 22.0:
            return "🚀 3Q Earnings Accelerator", "accelerator"
        return "📈 Quality Sustainable Compounder", "compounder"

    @staticmethod
    def _compute_growth_score(
        sales_yoy: float,
        pat_yoy: float,
        opm_bps: float,
        seq_accel: bool,
        roce: float,
        roe: float,
        cfo_pat: Optional[float],
        cwip_to_fa: float,
        inst_delta: float,
        prom_delta: float,
        rs_rank_pct: float,
        tech_score: float,
        up_down_vol: float,
        peg: Optional[float],
        other_inc_pct: Optional[float],
        volume_price_score: Optional[float] = None,
        buying_vol_increase_pct: float = 0.0,
        pocket_pivot: bool = False,
    ) -> float:
        """
        Computes composite 1–10 Future Growth Conviction Score blending:
          - Earnings & Reinvestment Acceleration
          - Capital Efficiency & Institutional Accumulation
          - Live Buying Volume Increase & Price-Action Structure
        """
        # 1. Earnings & Revenue Acceleration (max 3.4)
        accel_pts = 1.2
        accel_pts += min(0.95, max(0.0, pat_yoy) / 45.0)
        accel_pts += min(0.65, max(0.0, sales_yoy) / 35.0)
        if seq_accel:
            accel_pts += 0.35
        if opm_bps >= 100:
            accel_pts += 0.25

        # 2. Capital Efficiency & Reinvestment Runway (max 2.3)
        eff_pts = 0.85
        eff_pts += min(0.7, max(0.0, (roce - 12.0)) / 30.0)
        eff_pts += min(0.35, max(0.0, (roe - 10.0)) / 25.0)
        if cfo_pat is not None and cfo_pat >= 0.85:
            eff_pts += 0.2
        if cwip_to_fa >= 8.0:
            eff_pts += 0.2
        eff_pts = min(eff_pts, 2.3)

        # 3. Institutional Flow & GARP (max 1.5)
        inst_pts = 0.55
        if inst_delta > 0.5:
            inst_pts += min(0.4, inst_delta / 4.0)
        if prom_delta > 0.1:
            inst_pts += 0.15
        if up_down_vol >= 1.25:
            inst_pts += 0.25
        if peg is not None and peg <= 1.2:
            inst_pts += 0.2
        inst_pts = min(inst_pts, 1.5)

        # 4. Volume Increase, Buying Pressure & Price-Action Structure (max 2.8)
        vpa_val = float(volume_price_score) if volume_price_score is not None else min(10.0, max(1.0, (tech_score * 0.75) + (up_down_vol * 1.4)))
        vpa_pts = (max(1.0, min(10.0, vpa_val)) / 10.0) * 1.8
        vpa_pts += min(0.6, (max(0.0, rs_rank_pct - 35.0) / 65.0) * 0.6)
        if buying_vol_increase_pct >= 20.0:
            vpa_pts += 0.25
        if pocket_pivot:
            vpa_pts += 0.15
        vpa_pts = min(vpa_pts, 2.8)

        penalty = 0.0
        if other_inc_pct is not None and other_inc_pct > 15.0:
            penalty += 0.4
        if up_down_vol <= 0.65:
            penalty += 0.45
        if buying_vol_increase_pct <= -25.0 and up_down_vol < 0.9:
            penalty += 0.3

        total = accel_pts + eff_pts + inst_pts + vpa_pts - penalty
        return max(1.0, min(round(total, 1), 10.0))

    @staticmethod
    def _evaluate_future_growth_verdict(
        growth_score: float,
        volume_price_score: float,
        buying_vol_increase_pct: float,
        pocket_pivot: bool,
        status_key: str,
        up_down_vol: float,
    ) -> Tuple[str, str]:
        """Classifies actionable live future growth suggestion from growth + buying volume + price action."""
        if growth_score >= 7.6 and volume_price_score >= 6.8 and status_key != "extended" and (buying_vol_increase_pct >= 10.0 or up_down_vol >= 1.25 or pocket_pivot):
            return "🚀 STRONG BUY · Vol + Growth", "strong_buy"
        if growth_score >= 6.5 and (buying_vol_increase_pct >= 8.0 or pocket_pivot or status_key in ("breakout", "pullback") or up_down_vol >= 1.2):
            return "⚡ ACCUMULATE · Buying Vol ↑", "accumulate"
        if status_key == "extended" and (volume_price_score >= 6.0 or growth_score >= 7.2):
            return "👀 WAIT PULLBACK · Extended", "wait_pullback"
        return "⏳ WATCHLIST · Base Forming", "watch"

    @staticmethod
    def _load_ob_snapshot_map() -> Dict[str, Dict[str, Any]]:
        """Reads cached Order Block & Intraday Buying Flow rows if available (zero extra network calls)."""
        ob_map: Dict[str, Dict[str, Any]] = {}
        try:
            ob_path = Path(config.SCHEDULE_CONFIG.get("ORDER_BLOCK_CACHE_FILE", config.CACHE_DIR / "order_block_cache.json"))
            if ob_path.exists():
                with open(ob_path, "r", encoding="utf-8") as f:
                    ob_data = json.load(f)
                rows = (ob_data or {}).get("all_compact_rows") or (
                    list((ob_data or {}).get("bullish_board") or []) + list((ob_data or {}).get("bearish_board") or [])
                )
                for r in rows:
                    s = str(r.get("symbol") or "").upper()
                    if s:
                        ob_map[s] = r
        except Exception:
            pass
        return ob_map

    def _collect_candidate_pool(self, max_new_audits: int = 28) -> List[Dict[str, Any]]:
        """
        Gathers growth candidates from:
          1) Clean v4 cached fundamentals across the NSE catalog
          2) High Relative Strength & 3M/1Y weekly momentum leaders (incrementally auditing top uncached stocks)
        """
        universe_rows = self.universe_mgr.refresh_universe(force=False)
        catalog = {str(r.get("symbol", "")).upper(): r for r in universe_rows if r.get("symbol")}

        weekly_rows: List[Dict[str, Any]] = []
        try:
            weekly_rows = self.momentum_screener.scan_full_nse_weekly(force_refresh=False)
        except Exception as exc:
            logger.debug("Weekly scan read error in AdvancedGrowthScreener: %s", exc)

        weekly_map = {str(r.get("symbol", "")).upper(): r for r in weekly_rows if r.get("symbol")}
        pool: Dict[str, Dict[str, Any]] = {}

        # 1. Inspect already cached Screener v4 files across all NSE tickers
        fund_dir = self.fund_analyst.CACHE_DIR
        if fund_dir.exists():
            for fp in fund_dir.glob("*.json"):
                sym = fp.stem.upper()
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        fund = json.load(f)
                    if int(fund.get("schema_version") or 0) < FundamentalAnalyst.SCHEMA_VERSION:
                        continue
                    if self.passes_growth_gate(fund):
                        meta = catalog.get(sym, {"symbol": sym, "name": sym, "sector": "Equities"})
                        pool[sym] = {"meta": meta, "fund": fund, "weekly": weekly_map.get(sym, {})}
                except Exception:
                    continue

        # 2. Incrementally expand v4 coverage to high-RS NSE stocks not yet cached
        uncached_rs = [
            r for r in sorted(weekly_rows, key=lambda x: float(x.get("rs_rank_pct") or 50.0), reverse=True)
            if str(r.get("symbol", "")).upper() not in pool
            and float(r.get("rs_rank_pct") or 50.0) >= 58.0
        ]
        audits_done = 0
        for wr in uncached_rs:
            if audits_done >= max_new_audits:
                break
            sym = str(wr.get("symbol", "")).upper()
            cache_fp = fund_dir / f"{sym}.json"
            if cache_fp.exists():
                try:
                    with open(cache_fp, "r", encoding="utf-8") as f:
                        cd = json.load(f)
                    if int(cd.get("schema_version") or 0) >= FundamentalAnalyst.SCHEMA_VERSION:
                        continue  # Already audited in v4 and didn't pass gate
                except Exception:
                    pass
            audits_done += 1
            fund = self.fund_analyst.analyze(sym, force_refresh=False)
            if self.passes_growth_gate(fund):
                meta = catalog.get(sym, {"symbol": sym, "name": wr.get("name", sym), "sector": wr.get("sector", "Equities")})
                pool[sym] = {"meta": meta, "fund": fund, "weekly": wr}

        return list(pool.values())

    def _audit_growth_stock(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Combines multi-quarter growth audit, live technicals, RS rank, and NSE catalyst filters."""
        meta = item["meta"]
        fund = item["fund"]
        weekly = item.get("weekly") or {}
        sym = str(meta["symbol"]).upper()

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
            vpa = TechnicalAnalyst.compute_volume_price_action(df) if (not df.empty and len(df) >= 12) else {}
            ema20 = float(tech.get("ema_20") or round(cmp * 0.98, 2))
            ema50 = float(tech.get("ema_50") or round(cmp * 0.95, 2))
            ema200 = float(tech.get("ema_200") or round(cmp * 0.90, 2))
            atr = float(tech.get("atr") or round(cmp * 0.025, 2))
            vol_ratio = float(tech.get("volume_ratio") or vpa.get("rvol_today") or 1.0)
            up_down_vol = float(tech.get("up_down_vol_ratio") or vpa.get("up_down_vol_ratio") or TechnicalAnalyst.compute_up_down_volume_ratio(df))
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

            dyn = evaluate_dynamic_trade_setup(
                cmp=cmp,
                ema20=ema20,
                ema50=ema50,
                ema200=ema200,
                h52=h52,
                rsi=rsi,
                atr=atr,
                day_change_pct=day_chg_pct,
                vol_ratio=vol_ratio,
                up_down_vol=up_down_vol,
            )

            multiples = extract_live_baseline_multiples(fund, cmp)
            m = fund.get("metrics", {})
            inf = fund.get("inflection", {})
            bi = fund.get("balance_inst", {})

            roce = parse_float_safe(m.get("roce_pct")) or 0.0
            roe = parse_float_safe(m.get("roe_pct")) or 0.0
            pat_yoy = float(inf.get("qtr_pat_yoy_pct") or 0.0)
            pat_prev_yoy = inf.get("qtr_pat_prev_yoy_pct")
            sales_yoy = float(inf.get("qtr_sales_yoy_pct") or 0.0)
            opm_bps = float(inf.get("opm_expansion_bps") or 0.0)
            seq_accel = bool(inf.get("is_sequential_pat_accel") or inf.get("is_yoy_growth_accel"))
            cwip_to_fa = float(bi.get("cwip_to_fixed_assets_pct") or 0.0)
            inst_delta = float(bi.get("inst_4q_delta_pct") or 0.0)
            prom_delta = float(bi.get("promoter_4q_delta_pct") or 0.0)
            cfo_pat = bi.get("cfo_to_pat_3y")
            other_inc_pct = bi.get("other_income_pct_pat")

            buy_inc_pct = float(vpa.get("buying_vol_increase_pct") or 0.0)
            vpa_score = float(vpa.get("volume_price_score") or 5.5)
            pocket_pivot = bool(vpa.get("pocket_pivot", False))

            growth_score = self._compute_growth_score(
                sales_yoy=sales_yoy,
                pat_yoy=pat_yoy,
                opm_bps=opm_bps,
                seq_accel=seq_accel,
                roce=roce,
                roe=roe,
                cfo_pat=cfo_pat,
                cwip_to_fa=cwip_to_fa,
                inst_delta=inst_delta,
                prom_delta=prom_delta,
                rs_rank_pct=rs_rank_pct,
                tech_score=dyn["tech_score"],
                up_down_vol=up_down_vol,
                peg=multiples["peg"],
                other_inc_pct=other_inc_pct,
                volume_price_score=vpa_score,
                buying_vol_increase_pct=buy_inc_pct,
                pocket_pivot=pocket_pivot,
            )

            verdict, verdict_key = self._evaluate_future_growth_verdict(
                growth_score=growth_score,
                volume_price_score=vpa_score,
                buying_vol_increase_pct=buy_inc_pct,
                pocket_pivot=pocket_pivot,
                status_key=dyn["status_key"],
                up_down_vol=up_down_vol,
            )

            archetype, archetype_key = self._classify_growth_archetype(
                pat_yoy=pat_yoy,
                sales_yoy=sales_yoy,
                opm_bps=opm_bps,
                seq_accel=seq_accel,
                cwip_to_fa=cwip_to_fa,
                inst_delta=inst_delta,
                rs_rank_pct=rs_rank_pct,
            )

            strengths = fund.get("strengths", [])[:3]
            thesis = "; ".join(strengths) if strengths else f"PAT +{pat_yoy:.1f}% YoY, Sales +{sales_yoy:.1f}% YoY, ROCE {roce:.1f}%"

            return {
                "symbol": sym,
                "name": meta.get("name", sym),
                "sector": meta.get("sector", "Equities"),
                "cap_tier": classify_cap_tier(multiples["mcap_cr"] or 0.0),
                "mcap_cr": multiples["mcap_cr"],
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
                "pe": multiples["pe"],
                "peg": multiples["peg"],
                "roce": round(roce, 1),
                "roe": round(roe, 1),
                "debt_to_equity": bi.get("debt_to_equity"),
                "cfo_to_pat_3y": cfo_pat,
                "cwip_to_fixed_assets_pct": cwip_to_fa,
                "other_income_pct_pat": other_inc_pct,
                "qtr_sales_yoy_pct": round(sales_yoy, 1),
                "qtr_pat_yoy_pct": round(pat_yoy, 1),
                "qtr_pat_prev_yoy_pct": pat_prev_yoy,
                "is_sequential_pat_accel": seq_accel,
                "opm_latest_pct": inf.get("opm_latest_pct"),
                "opm_expansion_bps": int(opm_bps),
                "promoter_pct": bi.get("promoter_pct"),
                "promoter_4q_delta_pct": prom_delta,
                "inst_4q_delta_pct": inst_delta,
                "rs_rank_pct": round(rs_rank_pct, 1),
                "up_down_vol_ratio": round(up_down_vol, 2),
                "avg_vol_20d": int(vpa.get("avg_vol_20d") or 0),
                "rvol_today": float(vpa.get("rvol_today") or vol_ratio or 1.0),
                "vol_surge_5d": float(vpa.get("vol_surge_5d") or vol_ratio or 1.0),
                "buy_share_5d_pct": float(vpa.get("buy_share_5d_pct") or 50.0),
                "buy_share_20d_pct": float(vpa.get("buy_share_20d_pct") or 50.0),
                "buy_share_delta_pct": float(vpa.get("buy_share_delta_pct") or 0.0),
                "buying_vol_increase_pct": buy_inc_pct,
                "pocket_pivot": pocket_pivot,
                "closing_strength_pct": float(vpa.get("closing_strength_pct") or 50.0),
                "vcp_tight_ratio": float(vpa.get("vcp_tight_ratio") or 1.0),
                "price_action_pattern": vpa.get("price_action_pattern", "📈 Stage-2 Uptrend"),
                "volume_price_score": vpa_score,
                "accumulation_signal": vpa.get("accumulation_signal", "⚪ Neutral / Base"),
                "future_growth_verdict": verdict,
                "verdict_key": verdict_key,
                "vpa_bars": vpa.get("vpa_bars", []),
                "fund_score": float(fund.get("score") or 7.0),
                "tech_score": dyn["tech_score"],
                "growth_score": growth_score,
                "growth_archetype": archetype,
                "archetype_key": archetype_key,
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
                "latest_catalyst": catalyst.get("latest_catalyst", ""),
                "filings_count": catalyst.get("filings_count", 0),
                "thesis": thesis,
            }
        except Exception as exc:
            logger.debug("Growth audit error for %s: %s", sym, exc)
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
        stocks: Optional[List[Dict[str, Any]]] = None,
        quotes_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Dynamically updates live CMP, Day Change %, Market Cap, P/E, PEG, 52W Distance,
        breakout/pullback setup status, ATR targets/stop-loss, catalyst tag, growth score,
        and re-sorts the list on market movements.
        """
        if stocks is None:
            stocks = self.scan_advanced_growth(force_refresh=False, sync_live_prices=False)
        if not stocks:
            return []

        if quotes_map is None:
            syms = [str(s["symbol"]).upper() for s in stocks if s.get("symbol")]
            quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=10) if syms else {}

        ob_snap_map = self._load_ob_snapshot_map()
        updated: List[Dict[str, Any]] = []
        for s in stocks:
            row = dict(s)
            sym = str(row.get("symbol", "")).upper()
            q = quotes_map.get(sym, {})
            active_cmp = scale_live_valuation_fields(row, q)

            # Live intraday RVOL & buying-pressure adjustment from quote volume and range
            avg_vol_20d = float(row.get("avg_vol_20d") or 0.0)
            live_vol = float(q.get("volume") or 0.0)
            if live_vol > 0 and avg_vol_20d > 0:
                live_rvol = round(live_vol / avg_vol_20d, 2)
                row["rvol_today"] = live_rvol
                row["volume_ratio"] = live_rvol
                row["vol_surge_5d"] = round(max(float(row.get("vol_surge_5d") or 1.0), live_rvol), 2)

            day_lo = float(q.get("dayLow") or 0.0)
            day_hi = float(q.get("dayHigh") or 0.0)
            day_chg = float(row.get("day_change") or 0.0)
            if day_hi > day_lo > 0 and active_cmp > 0:
                est_open = active_cmp - day_chg
                live_bs = round(TechnicalAnalyst.compute_buy_sell_share(est_open, day_hi, day_lo, active_cmp) * 100.0, 1)
                row["closing_strength_pct"] = round(max(0.0, min(100.0, ((active_cmp - day_lo) / (day_hi - day_lo)) * 100.0)), 1)
                base_20 = float(row.get("buy_share_20d_pct") or 50.0)
                if live_vol > 0 and avg_vol_20d > 0:
                    blended_5d = round(0.75 * float(row.get("buy_share_5d_pct") or live_bs) + 0.25 * live_bs, 1)
                    row["buy_share_5d_pct"] = blended_5d
                    row["buy_share_delta_pct"] = round(blended_5d - base_20, 1)
                    if live_bs >= 60.0 and float(row.get("rvol_today") or 1.0) >= 1.3:
                        row["buying_vol_increase_pct"] = round(max(float(row.get("buying_vol_increase_pct") or 0.0), ((live_bs / max(base_20, 1.0)) * 100.0 - 100.0) + 18.0), 1)
                        row["pocket_pivot"] = True

            # Merge OrderBlock institutional POC / Buy Vol / OB Zone metadata when matched
            ob_row = ob_snap_map.get(sym)
            if ob_row:
                row["ob_poc_price"] = ob_row.get("poc_price")
                row["ob_zone_level"] = ob_row.get("zone_level")
                row["ob_buy_vol_pct"] = ob_row.get("buy_vol_pct")
                row["ob_peak_rvol"] = ob_row.get("peak_rvol")
                row["ob_status"] = ob_row.get("ob_status")

            dyn = evaluate_dynamic_trade_setup(
                cmp=active_cmp,
                ema20=float(row.get("ema_20") or active_cmp),
                ema50=float(row.get("ema_50") or active_cmp),
                ema200=float(row.get("ema_200") or active_cmp),
                h52=float(row.get("h52") or active_cmp),
                rsi=float(row.get("rsi") or 50.0),
                atr=float(row.get("atr") or (active_cmp * 0.025 if active_cmp > 0 else 10.0)),
                day_change_pct=float(row.get("day_change_pct") or 0.0),
                vol_ratio=float(row.get("volume_ratio") or 1.0),
                up_down_vol=float(row.get("up_down_vol_ratio") or 1.0),
            )
            row.update(dyn)

            # Ensure baseline VPA fields exist even on compact/older cache payloads
            row.setdefault("price_action_pattern", "🔥 Stage-2 Uptrend" if dyn["status_key"] == "breakout" else ("🎯 Pullback Accumulation" if dyn["status_key"] == "pullback" else "⏳ Base Building"))
            buy_inc = float(row.get("buying_vol_increase_pct") or 0.0)
            p_pivot = bool(row.get("pocket_pivot", False))
            ud_v = float(row.get("up_down_vol_ratio") or 1.0)
            vpa_s = float(row.get("volume_price_score") or min(10.0, max(1.0, dyn["tech_score"] * 0.8 + ud_v * 1.2)))
            if live_vol > 0 and avg_vol_20d > 0 and float(row.get("rvol_today") or 1.0) >= 1.4 and float(row.get("day_change_pct") or 0.0) > 1.0:
                vpa_s = min(10.0, round(vpa_s + 0.5, 1))
                row["accumulation_signal"] = "🟢 Strong Buying Surge"
            row["volume_price_score"] = vpa_s
            row.setdefault("accumulation_signal", "🟢 Strong Buying Surge" if vpa_s >= 7.2 else ("🟡 Rising Buy Volume" if buy_inc >= 5.0 or ud_v >= 1.2 else "⚪ Neutral / Base"))

            # Refresh catalyst metadata from local exchange/news cache (zero extra HTTP per tick)
            cat = attach_catalyst_metadata(sym, row.get("name", sym), self.news_analyst)
            if cat.get("has_governance_risk"):
                continue
            if cat.get("latest_catalyst"):
                row["latest_catalyst"] = cat["latest_catalyst"]
                row["filings_count"] = cat.get("filings_count", row.get("filings_count", 0))

            row["growth_score"] = self._compute_growth_score(
                sales_yoy=float(row.get("qtr_sales_yoy_pct") or 0.0),
                pat_yoy=float(row.get("qtr_pat_yoy_pct") or 0.0),
                opm_bps=float(row.get("opm_expansion_bps") or 0.0),
                seq_accel=bool(row.get("is_sequential_pat_accel")),
                roce=float(row.get("roce") or 15.0),
                roe=float(row.get("roe") or 12.0),
                cfo_pat=row.get("cfo_to_pat_3y"),
                cwip_to_fa=float(row.get("cwip_to_fixed_assets_pct") or 0.0),
                inst_delta=float(row.get("inst_4q_delta_pct") or 0.0),
                prom_delta=float(row.get("promoter_4q_delta_pct") or 0.0),
                rs_rank_pct=float(row.get("rs_rank_pct") or 60.0),
                tech_score=float(row.get("tech_score") or 5.0),
                up_down_vol=ud_v,
                peg=row.get("peg"),
                other_inc_pct=row.get("other_income_pct_pat"),
                volume_price_score=vpa_s,
                buying_vol_increase_pct=buy_inc,
                pocket_pivot=p_pivot,
            )
            v_str, v_key = self._evaluate_future_growth_verdict(
                growth_score=row["growth_score"],
                volume_price_score=vpa_s,
                buying_vol_increase_pct=buy_inc,
                pocket_pivot=p_pivot,
                status_key=dyn["status_key"],
                up_down_vol=ud_v,
            )
            row["future_growth_verdict"] = v_str
            row["verdict_key"] = v_key
            updated.append(row)

        verdict_rank = {"strong_buy": 3, "accumulate": 2, "wait_pullback": 1, "watch": 0}
        updated.sort(
            key=lambda x: (
                verdict_rank.get(x.get("verdict_key", "watch"), 0),
                x.get("growth_score", 0.0),
                1 if x.get("status_key") in ("breakout", "pullback") else 0,
                x.get("buying_vol_increase_pct", 0.0),
                x.get("day_change_pct", 0.0),
            ),
            reverse=True,
        )
        self._save_cache(updated)
        return updated

    def scan_advanced_growth(
        self,
        force_refresh: bool = False,
        sync_live_prices: bool = False,
        max_new_audits: int = 28,
        limit: int = 60,
    ) -> List[Dict[str, Any]]:
        """Returns dynamic list of high-growth earnings accelerators across the NSE universe."""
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

        pool = self._collect_candidate_pool(max_new_audits=max_new_audits)
        results: List[Dict[str, Any]] = []
        if pool:
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                for res in executor.map(self._audit_growth_stock, pool):
                    if res is not None:
                        results.append(res)

        ob_snap_map = self._load_ob_snapshot_map()
        for r in results:
            ob_row = ob_snap_map.get(r["symbol"])
            if ob_row:
                r["ob_poc_price"] = ob_row.get("poc_price")
                r["ob_zone_level"] = ob_row.get("zone_level")
                r["ob_buy_vol_pct"] = ob_row.get("buy_vol_pct")
                r["ob_peak_rvol"] = ob_row.get("peak_rvol")
                r["ob_status"] = ob_row.get("ob_status")

        verdict_rank = {"strong_buy": 3, "accumulate": 2, "wait_pullback": 1, "watch": 0}
        results.sort(
            key=lambda x: (
                verdict_rank.get(x.get("verdict_key", "watch"), 0),
                x.get("growth_score", 0.0),
                1 if x.get("status_key") in ("breakout", "pullback") else 0,
                x.get("buying_vol_increase_pct", 0.0),
                x.get("roce", 0.0),
            ),
            reverse=True,
        )
        trimmed = results[:limit]
        self._save_cache(trimmed)
        return trimmed
