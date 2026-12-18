import logging
from typing import Any, Dict, Optional

from core.fundamental_analyst import parse_float_safe
from core.news_sentiment_analyst import NewsSentimentAnalyst

logger = logging.getLogger("STOCK_AI.ScreenerUtils")


def classify_cap_tier(mcap_cr: float) -> str:
    """Categorizes market capitalization into Small Cap, Mid Cap, or Large Cap."""
    if mcap_cr <= 0:
        return "Small / Mid Cap"
    if mcap_cr < 15000.0:
        return "Small Cap"
    if mcap_cr <= 35000.0:
        return "Mid Cap"
    return "Large Cap"


def scale_live_valuation_fields(row: Dict[str, Any], quote: Optional[Dict[str, Any]]) -> float:
    """
    Mutates `row` in-place with live quote price, day change %, 52W range,
    and proportionally scales market cap, P/E, and PEG from the baseline audit.
    Returns the active CMP after update.
    """
    q = quote or {}
    new_cmp = float(q.get("currentPrice") or 0.0)
    if new_cmp > 0:
        row["cmp"] = round(new_cmp, 2)
        if q.get("change") is not None:
            row["day_change"] = round(float(q.get("change") or 0.0), 2)
        if q.get("changePercent") is not None:
            row["day_change_pct"] = round(float(q.get("changePercent") or 0.0), 2)
        if float(q.get("fiftyTwoWeekHigh") or 0.0) > 0:
            row["h52"] = round(float(q["fiftyTwoWeekHigh"]), 2)
        if float(q.get("fiftyTwoWeekLow") or 0.0) > 0:
            row["l52"] = round(float(q["fiftyTwoWeekLow"]), 2)

        base_cmp = float(row.get("base_screener_cmp") or row["cmp"] or 1.0)
        ratio = (row["cmp"] / base_cmp) if base_cmp > 0 else 1.0
        if row.get("base_mcap_cr"):
            row["mcap_cr"] = round(float(row["base_mcap_cr"]) * ratio, 0)
            row["cap_tier"] = classify_cap_tier(row["mcap_cr"])
        if row.get("base_pe") and float(row["base_pe"]) > 0:
            row["pe"] = round(float(row["base_pe"]) * ratio, 1)
            if row.get("base_peg") is not None:
                row["peg"] = round(float(row["base_peg"]) * (row["pe"] / float(row["base_pe"])), 2)

    active_cmp = float(row.get("cmp") or 0.0)
    h52 = float(row.get("h52") or active_cmp)
    row["dist_52w"] = round(((h52 - active_cmp) / (h52 + 1e-6)) * 100.0, 2) if (h52 > 0 and active_cmp > 0) else 0.0
    return active_cmp


def evaluate_dynamic_trade_setup(
    cmp: float,
    ema20: float,
    ema50: float,
    ema200: float,
    h52: float,
    rsi: float,
    atr: float,
    day_change_pct: float = 0.0,
    vol_ratio: float = 1.0,
    up_down_vol: float = 1.0,
) -> Dict[str, Any]:
    """
    Computes live technical setup status, entry pocket, ATR targets/stop-loss,
    risk-reward ratio, and dynamic tech score (1..10) from live price vs EMAs.
    """
    if cmp <= 0:
        return {
            "dist_52w": 0.0,
            "setup_status": "🌱 Base Reclaim / Turnaround Watch",
            "status_key": "turnaround",
            "status_color": "#a78bfa",
            "tech_score": 5.0,
            "suggested_entry": "N/A",
            "target_1": 0.0,
            "target_2": 0.0,
            "stop_loss": 0.0,
            "risk_reward": "1:1.5",
        }

    dist_52w = round(((h52 - cmp) / (h52 + 1e-6)) * 100.0, 2) if h52 > 0 else 0.0
    safe_atr = atr if atr > 0 else round(cmp * 0.025, 2)
    accum_bonus = 0.3 if up_down_vol >= 1.25 else (-0.4 if up_down_vol <= 0.70 else 0.0)

    if rsi > 72.0 or (ema20 > 0 and cmp > ema20 * 1.12):
        setup_status = "⚠️ Extended — Wait for Dip"
        status_key = "extended"
        status_color = "#f59e0b"
        tech_pts = 6.2 + accum_bonus
        entry_low = round(max(ema20 * 0.99, cmp * 0.94), 2)
        entry_high = round(max(ema20 * 1.015, cmp * 0.97), 2)
    elif cmp >= ema20 and ema20 >= ema50 * 0.995 and cmp >= ema200 and dist_52w <= 10.0:
        setup_status = "🔥 Stage-2 Breakout"
        status_key = "breakout"
        status_color = "#10b981"
        tech_pts = 8.4 + (0.6 if vol_ratio >= 1.25 else 0.0) + (0.4 if day_change_pct > 1.0 else 0.0) + accum_bonus
        entry_low = round(max(ema20 * 0.99, cmp * 0.97), 2)
        entry_high = round(cmp * 1.005, 2)
    elif cmp >= ema200 * 0.98 and (cmp >= ema50 * 0.97 or (ema20 > 0 and abs(cmp - ema20) / ema20 <= 0.045)):
        setup_status = "🎯 Pullback Buy (EMA Support)"
        status_key = "pullback"
        status_color = "#38bdf8"
        tech_pts = 7.5 + (0.5 if 45.0 <= rsi <= 62.0 else 0.0) + accum_bonus
        entry_low = round(min(cmp * 0.985, ema20 if ema20 > 0 else cmp * 0.97), 2)
        entry_high = round(cmp * 1.005, 2)
    else:
        setup_status = "🌱 Base Reclaim / Turnaround Watch"
        status_key = "turnaround"
        status_color = "#a78bfa"
        tech_pts = 5.4 + (0.8 if day_change_pct >= 1.5 and vol_ratio >= 1.2 else 0.0) + accum_bonus
        reclaim_lvl = round(max(ema20, cmp * 1.01), 2)
        entry_low = round(cmp * 0.98, 2)
        entry_high = reclaim_lvl

    target_1 = round(max(cmp + (2.4 * safe_atr), cmp * 1.12), 2)
    target_2 = round(max(cmp + (4.5 * safe_atr), cmp * 1.28), 2)
    stop_loss = round(min(cmp - (1.8 * safe_atr), (ema50 * 0.97 if (ema50 > 0 and cmp >= ema50) else cmp * 0.91)), 2)
    if stop_loss >= cmp:
        stop_loss = round(cmp * 0.92, 2)

    risk = max(0.01, cmp - stop_loss)
    reward = max(0.01, target_1 - cmp)
    tech_clamped = max(1.0, min(round(tech_pts, 1), 10.0))

    return {
        "dist_52w": dist_52w,
        "setup_status": setup_status,
        "status_key": status_key,
        "status_color": status_color,
        "tech_score": tech_clamped,
        "suggested_entry": f"₹{entry_low:,.2f} — ₹{entry_high:,.2f}",
        "target_1": target_1,
        "target_2": target_2,
        "stop_loss": stop_loss,
        "risk_reward": f"1:{round(reward / risk, 2)}",
    }


def extract_live_baseline_multiples(fund: Dict[str, Any], cmp: float) -> Dict[str, Optional[float]]:
    """Computes live MCap/PE/PEG scaled from baseline Screener price to live CMP."""
    m = fund.get("metrics", {}) if isinstance(fund, dict) else {}
    base_cmp = parse_float_safe(m.get("current_price")) or cmp
    base_mcap = parse_float_safe(m.get("market_cap_cr")) or 0.0
    base_pe = parse_float_safe(m.get("stock_pe")) or 0.0
    base_peg = parse_float_safe(m.get("peg_ratio"))

    price_ratio = (cmp / base_cmp) if base_cmp > 0 else 1.0
    live_mcap = round(base_mcap * price_ratio, 0) if base_mcap > 0 else 0.0
    live_pe = round(base_pe * price_ratio, 1) if base_pe > 0 else 0.0
    live_peg = round(base_peg * (live_pe / base_pe), 2) if (base_peg is not None and base_pe > 0 and live_pe > 0) else base_peg

    return {
        "base_screener_cmp": base_cmp,
        "base_mcap_cr": base_mcap,
        "base_pe": base_pe,
        "base_peg": base_peg,
        "mcap_cr": live_mcap,
        "pe": live_pe,
        "peg": live_peg,
    }


def attach_catalyst_metadata(
    symbol: str,
    company_name: str = "",
    news_analyst: Optional[NewsSentimentAnalyst] = None,
) -> Dict[str, Any]:
    """Fetches fast NSE corporate-announcement & governance risk metadata safely."""
    na = news_analyst or NewsSentimentAnalyst()
    try:
        cat = na.get_fast_catalyst_summary(symbol, company_name=company_name)
        if isinstance(cat, dict):
            return {
                "has_governance_risk": bool(cat.get("has_governance_risk", False)),
                "latest_catalyst": str(cat.get("latest_catalyst") or ""),
                "filings_count": int(cat.get("filings_count") or 0),
            }
    except Exception as exc:
        logger.debug("Catalyst fetch error for %s: %s", symbol, exc)
    return {"has_governance_risk": False, "latest_catalyst": "", "filings_count": 0}
