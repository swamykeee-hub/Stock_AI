import json
import time
import concurrent.futures
from pathlib import Path
from typing import List, Dict, Any, Optional
import config
from core.momentum_screener import MomentumScreener
from core.fundamental_analyst import FundamentalAnalyst, parse_float_safe
from core.market_data import MarketDataManager
from core.news_sentiment_analyst import NewsSentimentAnalyst
from core.screener_utils import (
    attach_catalyst_metadata,
    extract_live_baseline_multiples,
    scale_live_valuation_fields,
)
from core.universe_manager import UniverseManager


class SmartFactorScreener:
    """
    Dedicated 5-Factor Value & Growth Inflection Screener across the full 755-stock NSE universe:
    1. Volume Increasing (4W volume expansion / weekly surge)
    2. Promoter Shares Increasing (QoQ / 4Q promoter holding delta + FII/DII accumulation)
    3. QoQ & YoY High Profit Growth (Net Profit QoQ & YoY acceleration)
    4. ROCE & ROE Increased (Historical ROCE delta from #ratios + ROE expansion vs 3Y average)
    5. Trading Under Low Valuation (Low P/E, Low PEG GARP, Reasonable P/B, or Discount off 52W High)
    """

    CACHE_FILE = config.CACHE_DIR / "factor_screener_cache.json"
    SCHEMA_VERSION = 2

    def __init__(self):
        self.market_data = MarketDataManager()
        self.momentum_screener = MomentumScreener()
        self.fund_analyst = FundamentalAnalyst()
        self.news_analyst = NewsSentimentAnalyst()
        self.universe_mgr = UniverseManager()
        self.nse_catalog_path = config.DATA_DIR / "nse_stocks.json"
        self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    def _load_full_universe(self) -> List[Dict[str, str]]:
        try:
            return self.universe_mgr.refresh_universe(force=False)
        except Exception:
            if not self.nse_catalog_path.exists():
                return []
            try:
                with open(self.nse_catalog_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []

    @staticmethod
    def _evaluate_valuation_and_score(
        pe: float,
        pb: float,
        peg: Optional[float],
        roe_latest: float,
        dist_52w: float,
        de_ratio: Optional[float],
        is_fin: bool,
        vol_increasing: bool,
        promoter_increasing: bool,
        high_profit_growth: bool,
        roce_roe_increased: bool,
        pat_qoq_high: bool,
        pat_yoy_high: bool,
        roce_up: bool,
        roe_up: bool,
        smart_money_up: bool,
        inst_4q_delta: float,
        vol_trend_4w: float,
    ) -> Optional[Dict[str, Any]]:
        """Shared evaluation of Factor #5 valuation tags, match count, and composite factor score."""
        is_low_pe = bool(0 < pe <= 28.0)
        is_low_peg = bool(peg is not None and 0 < peg <= 1.35)
        is_low_pb_quality = bool(0 < pb <= 4.2 and roe_latest >= 14.0)
        is_discounted_peak = bool(dist_52w >= 12.0)
        undervalued = bool(
            is_low_peg
            or is_low_pe
            or is_low_pb_quality
            or (is_discounted_peak and (peg is None or peg <= 2.0) and (pe == 0 or pe <= 45.0))
        )

        if is_low_peg and is_low_pe:
            valuation_tag = "💎 Deep Undervalued GARP"
        elif is_low_pe or is_low_peg:
            valuation_tag = "🏷️ Undervalued / Low Multiple"
        elif is_discounted_peak and (roce_roe_increased or pat_yoy_high):
            valuation_tag = "🎯 Discounted Turnaround"
        else:
            valuation_tag = "⚖️ Premium Multiple"

        core_flags = [vol_increasing, promoter_increasing, high_profit_growth, roce_roe_increased, undervalued]
        matches_count = sum(1 for f in core_flags if f)

        if matches_count < 2 and not (smart_money_up and pat_yoy_high):
            return None

        score = 3.0 + (matches_count * 1.15)
        if pat_qoq_high and pat_yoy_high:
            score += 0.6
        if roce_up and roe_up:
            score += 0.5
        if promoter_increasing:
            score += 0.6
        elif inst_4q_delta >= 1.5:
            score += 0.4
        if vol_trend_4w >= 1.25:
            score += 0.4
        if is_low_peg and peg is not None and peg <= 1.0:
            score += 0.5
        if de_ratio is not None and de_ratio > 1.5 and not is_fin:
            score -= 0.8

        return {
            "flag_low_value": undervalued,
            "valuation_tag": valuation_tag,
            "matches_count": matches_count,
            "factor_score": max(1.0, min(round(score, 1), 10.0)),
        }

    @staticmethod
    def _build_factor_row(w: Dict[str, Any], fund: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Combines weekly volume/price metrics with consolidated Screener fundamentals into a 5-factor row."""
        sym = w.get("symbol", "")
        cmp = float(w.get("cmp", 0.0))
        if not sym or cmp <= 0:
            return None

        dist_52w = float(w.get("distance_from_52w_high", 0.0))
        vol_surge = float(w.get("volume_surge", 1.0))
        vol_trend_4w = float(w.get("vol_trend_4w", vol_surge))
        vol_increasing = bool(vol_trend_4w >= 1.10 or vol_surge >= 1.25)

        metrics = fund.get("metrics", {})
        ranges = fund.get("ranges", {})
        inf = fund.get("inflection", {})
        bi = fund.get("balance_inst", {})

        # Promoter & Institutional accumulation
        promoter_pct = bi.get("promoter_pct")
        prom_pct_val = round(float(promoter_pct), 2) if promoter_pct is not None else 0.0
        prom_qoq = float(bi.get("promoter_qoq_delta_pct") or 0.0)
        prom_4q = float(bi.get("promoter_4q_delta_pct") or 0.0)
        promoter_increasing = bool(prom_qoq > 0.01 or prom_4q > 0.05)

        inst_total = float(bi.get("inst_total_pct") or 0.0)
        inst_4q_delta = float(bi.get("inst_4q_delta_pct") or 0.0)
        smart_money_up = bool(promoter_increasing or inst_4q_delta >= 0.75)

        # QoQ & YoY Profit Growth
        qtr_pat_qoq = inf.get("qtr_pat_qoq_pct")
        qtr_pat_yoy = inf.get("qtr_pat_yoy_pct")
        qtr_sales_yoy = inf.get("qtr_sales_yoy_pct")
        opm_latest = inf.get("opm_latest_pct")
        opm_exp_bps = inf.get("opm_expansion_bps")

        pat_qoq_high = bool(qtr_pat_qoq is not None and qtr_pat_qoq >= 10.0)
        pat_yoy_high = bool(qtr_pat_yoy is not None and qtr_pat_yoy >= 20.0)
        high_profit_growth = bool(
            (pat_qoq_high and pat_yoy_high)
            or (qtr_pat_yoy is not None and qtr_pat_yoy >= 25.0 and (qtr_pat_qoq or 0) > 0.0)
        )

        # ROCE & ROE Increasing
        roce_latest = parse_float_safe(metrics.get("roce_pct")) or 0.0
        roce_prev = bi.get("roce_prev_pct")
        roce_delta = bi.get("roce_delta_pct")
        if roce_delta is None and roce_prev is not None and roce_latest > 0:
            roce_delta = round(roce_latest - roce_prev, 1)

        roe_latest = parse_float_safe(metrics.get("roe_pct")) or 0.0
        roe_3y = ranges.get("roe_3y")
        roe_delta = round(roe_latest - roe_3y, 1) if (roe_latest > 0 and roe_3y is not None) else None

        roce_up = bool(roce_delta is not None and roce_delta > 0.0)
        roe_up = bool(roe_delta is not None and roe_delta > 0.0)
        roce_roe_increased = bool(
            (roce_up and roe_up)
            or ((roce_delta or 0) >= 1.5 and roce_latest >= 14.0)
            or ((roe_delta or 0) >= 1.5 and roe_latest >= 14.0)
        )

        # Trading Under Low Value (Undervalued / Low Multiple / Discounted GARP)
        multiples = extract_live_baseline_multiples(fund, cmp)
        pe = multiples["pe"] or (parse_float_safe(metrics.get("stock_pe")) or 0.0)
        pb = parse_float_safe(metrics.get("pb_ratio")) or 0.0
        peg = multiples["peg"]
        de_ratio = parse_float_safe(metrics.get("debt_to_equity"))
        mcap_cr = multiples["mcap_cr"] or (parse_float_safe(metrics.get("market_cap_cr")) or 0.0)
        is_fin = bool(bi.get("is_financial_sector"))

        eval_res = SmartFactorScreener._evaluate_valuation_and_score(
            pe=pe,
            pb=pb,
            peg=peg,
            roe_latest=roe_latest,
            dist_52w=dist_52w,
            de_ratio=de_ratio,
            is_fin=is_fin,
            vol_increasing=vol_increasing,
            promoter_increasing=promoter_increasing,
            high_profit_growth=high_profit_growth,
            roce_roe_increased=roce_roe_increased,
            pat_qoq_high=pat_qoq_high,
            pat_yoy_high=pat_yoy_high,
            roce_up=roce_up,
            roe_up=roe_up,
            smart_money_up=smart_money_up,
            inst_4q_delta=inst_4q_delta,
            vol_trend_4w=vol_trend_4w,
        )
        if eval_res is None:
            return None

        return {
            "symbol": sym,
            "name": w.get("name", sym),
            "sector": w.get("sector", "Equities"),
            "cmp": cmp,
            "h52": w.get("fifty_two_week_high", cmp),
            "dist_52w": dist_52w,
            "day_change_pct": float(w.get("day_change_pct") or 0.0),
            "ret_3m": w.get("ret_3m", 0.0),
            "ret_1y": w.get("ret_1y", 0.0),
            "base_screener_cmp": multiples["base_screener_cmp"],
            "base_mcap_cr": multiples["base_mcap_cr"],
            "base_pe": multiples["base_pe"],
            "base_peg": multiples["base_peg"],
            "is_financial_sector": is_fin,
            "pe": pe,
            "pb": pb,
            "peg": peg,
            "mcap_cr": round(mcap_cr, 0),
            "debt_to_equity": de_ratio,
            # Factor 1: Volume
            "vol_surge": vol_surge,
            "vol_trend_4w": vol_trend_4w,
            "flag_vol": vol_increasing,
            # Factor 2: Promoter / Smart Money
            "promoter_pct": prom_pct_val,
            "promoter_qoq_delta": round(prom_qoq, 2),
            "promoter_4q_delta": round(prom_4q, 2),
            "inst_total_pct": round(inst_total, 2),
            "inst_4q_delta": round(inst_4q_delta, 2),
            "flag_promoter": promoter_increasing,
            "flag_smart_money": smart_money_up,
            # Factor 3: QoQ & YoY High Profit Growth
            "qtr_pat_qoq_pct": qtr_pat_qoq,
            "qtr_pat_yoy_pct": qtr_pat_yoy,
            "qtr_sales_yoy_pct": qtr_sales_yoy,
            "opm_latest_pct": opm_latest,
            "opm_expansion_bps": opm_exp_bps,
            "flag_pat_qoq": pat_qoq_high,
            "flag_pat_yoy": pat_yoy_high,
            "flag_profit_high": high_profit_growth,
            # Factor 4: ROCE & ROE Increased
            "roce_latest": roce_latest,
            "roce_prev": roce_prev,
            "roce_delta": roce_delta,
            "roe_latest": roe_latest,
            "roe_3y": roe_3y,
            "roe_delta": roe_delta,
            "flag_roce_up": roce_up,
            "flag_roe_up": roe_up,
            "flag_eff_up": roce_roe_increased,
            # Factor 5: Low Valuation & Score
            "flag_low_value": eval_res["flag_low_value"],
            "valuation_tag": eval_res["valuation_tag"],
            "matches_count": eval_res["matches_count"],
            "factor_score": eval_res["factor_score"],
        }

    def _save_cache(self, results: List[Dict[str, Any]]) -> None:
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "schema_version": self.SCHEMA_VERSION,
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "total_found": len(results),
                        "stocks": results,
                    },
                    f,
                    indent=2,
                )
        except Exception:
            pass

    def refresh_live_market_movements(
        self,
        stocks: Optional[List[Dict[str, Any]]] = None,
        quotes_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Dynamically updates live CMP, Day Change %, Dist from 52W High, scaled P/E/PEG/MCap,
        Factor #5 valuation tags, match count, composite factor score, catalyst badge,
        and re-ranks rows on market movement.
        """
        if stocks is None:
            stocks = self.scan_factors(force_refresh=False, sync_live_prices=False)
        if not stocks:
            return []

        if quotes_map is None:
            syms = [str(s["symbol"]).upper() for s in stocks if s.get("symbol")]
            quotes_map = self.market_data.batch_fetch_quotes(syms, max_workers=10) if syms else {}

        updated: List[Dict[str, Any]] = []
        for s in stocks:
            row = dict(s)
            sym = str(row.get("symbol", "")).upper()
            scale_live_valuation_fields(row, quotes_map.get(sym, {}))

            cat = attach_catalyst_metadata(sym, row.get("name", sym), self.news_analyst)
            if cat.get("has_governance_risk"):
                continue
            if cat.get("latest_catalyst"):
                row["latest_catalyst"] = cat["latest_catalyst"]
                row["filings_count"] = cat.get("filings_count", row.get("filings_count", 0))

            eval_res = self._evaluate_valuation_and_score(
                pe=float(row.get("pe") or 0.0),
                pb=float(row.get("pb") or 0.0),
                peg=row.get("peg"),
                roe_latest=float(row.get("roe_latest") or 0.0),
                dist_52w=float(row.get("dist_52w") or 0.0),
                de_ratio=row.get("debt_to_equity"),
                is_fin=bool(row.get("is_financial_sector")),
                vol_increasing=bool(row.get("flag_vol")),
                promoter_increasing=bool(row.get("flag_promoter")),
                high_profit_growth=bool(row.get("flag_profit_high")),
                roce_roe_increased=bool(row.get("flag_eff_up")),
                pat_qoq_high=bool(row.get("flag_pat_qoq")),
                pat_yoy_high=bool(row.get("flag_pat_yoy")),
                roce_up=bool(row.get("flag_roce_up")),
                roe_up=bool(row.get("flag_roe_up")),
                smart_money_up=bool(row.get("flag_smart_money")),
                inst_4q_delta=float(row.get("inst_4q_delta") or 0.0),
                vol_trend_4w=float(row.get("vol_trend_4w") or row.get("vol_surge") or 1.0),
            )
            if eval_res is None:
                continue
            row.update(eval_res)
            updated.append(row)

        updated.sort(
            key=lambda x: (
                x.get("matches_count", 0),
                x.get("factor_score", 0.0),
                x.get("day_change_pct", 0.0),
                x.get("qtr_pat_yoy_pct") or -999.0,
            ),
            reverse=True,
        )
        self._save_cache(updated)
        return updated

    def scan_factors(
        self,
        max_candidates: int = 280,
        force_refresh: bool = False,
        sync_live_prices: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Screens liquid NSE stocks for Volume Surge, Promoter Buying, QoQ/YoY PAT Growth,
        ROCE/ROE Expansion, and Low Valuation / Discounted Value.
        """
        if not force_refresh and self.CACHE_FILE.exists():
            try:
                age_sec = time.time() - self.CACHE_FILE.stat().st_mtime
                if age_sec < 10800:
                    with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                        if (
                            isinstance(cached, dict)
                            and cached.get("schema_version") == self.SCHEMA_VERSION
                            and cached.get("stocks")
                        ):
                            if sync_live_prices and age_sec > 120:
                                return self.refresh_live_market_movements(cached["stocks"])
                            return cached["stocks"]
            except Exception:
                pass

        universe = self._load_full_universe()
        weekly_list = self.momentum_screener.scan_full_nse_weekly(universe, force_refresh=force_refresh)

        prioritized = []
        others = []
        for w in weekly_list:
            if w.get("avg_daily_turnover_cr", 0.0) < 1.0:
                continue
            has_vol_or_val = (
                w.get("vol_trend_4w", 1.0) >= 1.05
                or w.get("volume_surge", 1.0) >= 1.10
                or w.get("distance_from_52w_high", 0.0) >= 12.0
            )
            if has_vol_or_val:
                prioritized.append(w)
            else:
                others.append(w)

        prioritized.sort(
            key=lambda x: (
                max(x.get("vol_trend_4w", 1.0), x.get("volume_surge", 1.0))
                + (0.5 if 12.0 <= x.get("distance_from_52w_high", 0.0) <= 45.0 else 0.0)
            ),
            reverse=True,
        )
        pool = (prioritized + others)[:max_candidates]

        results: List[Dict[str, Any]] = []

        def _audit_one(w_item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            sym = w_item["symbol"]
            cat = attach_catalyst_metadata(sym, w_item.get("name", sym), self.news_analyst)
            if cat.get("has_governance_risk"):
                return None
            fund = self.fund_analyst.analyze(sym)
            row = self._build_factor_row(w_item, fund)
            if row is not None:
                row["latest_catalyst"] = cat.get("latest_catalyst", "")
                row["filings_count"] = cat.get("filings_count", 0)
            return row

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            futures = [executor.submit(_audit_one, item) for item in pool]
            for fut in concurrent.futures.as_completed(futures):
                try:
                    row = fut.result()
                    if row is not None:
                        results.append(row)
                except Exception:
                    pass

        results.sort(
            key=lambda x: (x["matches_count"], x["factor_score"], x.get("qtr_pat_yoy_pct") or -999.0),
            reverse=True,
        )

        self._save_cache(results)
        return results
