import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import config


class NewsSentimentAnalyst:
    """
    Institutional news, official NSE exchange filings & governance risk analyst.
    - Fetches live NSE Corporate Announcements keyed by exact NSE symbol.
    - Queries Google News RSS with resolved company brand name + exchange attribution.
    - Enforces company attribution on BOTH bullish and bearish rules, applies pubDate recency decay,
      deduplicates syndicated headlines, and caches cleanly on disk.
    """

    STRICT_GOVERNANCE_KEYWORDS = [
        "sebi probe", "sebi notice", "cbi probe", "ed probe", "fraud", "auditor resigns",
        "forensic audit", "debt default", "insolvency", "nclt", "us fda warning", "import alert",
        "oai status", "tax evasion", "cfo resigns", "ceo resigns abruptly", "governance lapse",
        "fined by sebi", "delisting", "resignation of auditor",
    ]

    CONTEXTUAL_NEGATIVE_KEYWORDS = [
        "q1 net loss", "q2 net loss", "q3 net loss", "q4 net loss", "profit sinks",
        "pledge increased", "strike", "crash", "fire at plant", "plant shutdown",
    ]

    GENERIC_MARKET_NOISE_PHRASES = [
        "stock market crash", "sensex falls", "nifty falls", "top losers today",
        "why sensex", "market crash", "rebounds", "recovers after", "bounces back",
        "stocks to watch", "stocks in news",
    ]

    BEARISH_KEYWORDS = [
        "slump", "fall", "plunge", "loss", "profit drops", "profit falls", "downgrade",
        "selloff", "sell rating", "probe", "penalty", "margin pressure", "margin contracts",
        "weak guidance", "cut target", "fii sell", "underperform", "subdued", "cautious",
        "tax notice", "curbs", "headwinds", "slowdown", "weak demand", "inventory pileup",
    ]

    CRITICAL_BULLISH_KEYWORDS = [
        "record profit", "profit surges", "order win", "bags order", "awarded contract",
        "us fda approval", "eir received", "expansion", "acquisition", "upgrade", "buy rating",
        "target raised", "debt free", "multibagger", "fii buy", "q1 profit surges",
        "q2 profit surges", "q3 profit surges", "q4 profit surges", "margin expands", "pli approval",
    ]

    BULLISH_KEYWORDS = [
        "surge", "jump", "rally", "high growth", "dividend", "outperform", "breakout",
        "green light", "turnaround", "capacity expansion", "capex", "market share gain",
        "block deal", "bulk deal", "promoter buying", "insider buy", "joint venture",
    ]

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    _COMPANY_NAME_MAP: Dict[str, str] = {}
    _NSE_ANN_CACHE_BY_PATH: Dict[str, Tuple[float, Dict[str, List[Dict[str, Any]]]]] = {}

    def __init__(self, cache_dir: Path = None):
        base = Path(cache_dir) if cache_dir else config.CACHE_DIR
        self.news_cache_dir = base / "news_cache"
        self.nse_ann_file = base / "nse_announcements.json"
        self.news_cache_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def _resolve_company_name(cls, clean_sym: str, company_name: str = "") -> str:
        """Resolves official company name from nse_stocks.json to eliminate short-ticker ambiguity."""
        if company_name and company_name.strip().upper() != clean_sym:
            return company_name.strip()
        if not cls._COMPANY_NAME_MAP:
            try:
                catalog_path = config.DATA_DIR / "nse_stocks.json"
                if catalog_path.exists():
                    with open(catalog_path, "r", encoding="utf-8") as f:
                        for item in json.load(f):
                            s = item.get("symbol", "").strip().upper()
                            n = item.get("name", "").strip()
                            if s and n:
                                cls._COMPANY_NAME_MAP[s] = n
            except Exception:
                pass
        return cls._COMPANY_NAME_MAP.get(clean_sym, clean_sym)

    @staticmethod
    def _recency_multiplier(pub_date: str) -> Tuple[float, Optional[int]]:
        """Decays weight by headline age: <=7d=1.0x, 8-30d=0.6x, 31-90d=0.25x, >90d=0.1x."""
        if not pub_date:
            return 0.7, None
        dt = None
        for parser in (parsedate_to_datetime, lambda s: datetime.strptime(s[:11].strip(), "%d-%b-%Y")):
            try:
                dt = parser(pub_date)
                break
            except Exception:
                continue
        if dt is None:
            return 0.7, None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = max(0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).days)
        if age_days <= 7:
            return 1.0, age_days
        if age_days <= 30:
            return 0.6, age_days
        if age_days <= 90:
            return 0.25, age_days
        return 0.1, age_days

    @classmethod
    def _classify_filing_catalyst(cls, desc: str, text: str) -> Tuple[str, str, float, bool]:
        """Classifies official NSE corporate announcement subject + attachment summary."""
        joined = f"{desc} {text}".lower()
        if any(k in joined for k in ("resignation of auditor", "forensic", "sebi", "default", "nclt", "insolvency", "fraud")):
            return "Governance / Regulatory", "Critical Bearish", -4.0, True
        if any(k in joined for k in ("order", "contract", "award", "loa", "work order", "pli")):
            return "Order Win / Contract", "Strong Bullish", +3.0, False
        if any(k in joined for k in ("capacity", "capex", "expansion", "commissioning", "plant", "acquisition", "joint venture")):
            return "Capex / Expansion / M&A", "Strong Bullish", +2.5, False
        if any(k in joined for k in ("financial result", "outcome of board meeting", "dividend", "bonus", "split")):
            return "Results / Corporate Action", "Bullish", +1.2, False
        return "Exchange Filing", "Neutral", 0.0, False

    def fetch_exchange_announcements(self, force_refresh: bool = False, max_age_sec: int = 1800) -> Dict[str, List[Dict[str, Any]]]:
        """Fetches official NSE Corporate Announcements keyed by exact NSE symbol with disk/RAM cache."""
        ann_key = str(self.nse_ann_file)
        inst_override = self.__dict__.get("_NSE_ANN_CACHE_MEM")
        if not force_refresh and isinstance(inst_override, tuple) and len(inst_override) == 2:
            mem_ts, mem_data = inst_override
            if mem_data and (time.time() - mem_ts) < max_age_sec:
                return mem_data

        mem_ts, mem_data = self.__class__._NSE_ANN_CACHE_BY_PATH.get(ann_key, (0.0, {}))
        if not force_refresh and mem_data and (time.time() - mem_ts) < max_age_sec:
            return mem_data

        if not force_refresh and self.nse_ann_file.exists():
            try:
                if (time.time() - self.nse_ann_file.stat().st_mtime) < max_age_sec:
                    with open(self.nse_ann_file, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if isinstance(cached, dict) and cached:
                        self.__class__._NSE_ANN_CACHE_BY_PATH[ann_key] = (time.time(), cached)
                        return cached
            except Exception:
                pass

        by_symbol: Dict[str, List[Dict[str, Any]]] = {}
        try:
            sess = requests.Session()
            nse_headers = {
                **self.HEADERS,
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.nseindia.com/",
            }
            sess.get("https://www.nseindia.com/", headers=nse_headers, timeout=6)
            resp = sess.get("https://www.nseindia.com/api/corporate-announcements?index=equities", headers=nse_headers, timeout=8)
            if resp.status_code == 200:
                rows = resp.json()
                if isinstance(rows, list):
                    for row in rows:
                        sym = str(row.get("symbol") or "").strip().upper()
                        if not sym:
                            continue
                        desc = str(row.get("desc") or "").strip()
                        details = str(row.get("attchmntText") or "").strip()
                        an_dt = str(row.get("an_dt") or "").strip()
                        att = str(row.get("attchmntFile") or "").strip()
                        cat_label, sentiment, weight, is_gov = self._classify_filing_catalyst(desc, details)
                        rec_mult, age_days = self._recency_multiplier(an_dt)
                        headline = f"[NSE Filing: {desc}] {details[:140]}".strip() if details else f"[NSE Filing] {desc}"
                        by_symbol.setdefault(sym, []).append({
                            "title": headline,
                            "source": f"NSE Exchange Filing ({cat_label})",
                            "pubDate": an_dt,
                            "link": att or f"https://www.nseindia.com/get-quotes/equity?symbol={sym}",
                            "sentiment": sentiment,
                            "weight": round(weight * rec_mult, 2),
                            "recency_mult": rec_mult,
                            "age_days": age_days,
                            "catalyst_type": cat_label,
                            "is_strict_governance": is_gov,
                            "is_critical": is_gov,
                            "is_exchange_filing": True,
                        })
        except Exception as exc:
            print(f"[NewsSentimentAnalyst] NSE announcements notice: {exc}")

        if by_symbol:
            try:
                with open(self.nse_ann_file, "w", encoding="utf-8") as f:
                    json.dump(by_symbol, f, indent=2, ensure_ascii=False)
                self.__class__._NSE_ANN_CACHE_BY_PATH[ann_key] = (time.time(), by_symbol)
            except Exception:
                pass
        elif self.nse_ann_file.exists():
            try:
                with open(self.nse_ann_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if isinstance(cached, dict):
                    return cached
            except Exception:
                pass

        return by_symbol

    def fetch_stock_news(self, symbol: str, company_name: str = "", limit: int = 12, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Queries Google News RSS + official NSE filings using resolved company attribution and recency weighting."""
        clean_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
        cache_path = self.news_cache_dir / f"{clean_sym}.json"
        if use_cache and cache_path.exists():
            try:
                if (time.time() - cache_path.stat().st_mtime) < 7200:
                    with open(cache_path, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if isinstance(cached, list) and cached:
                        return cached[:limit]
            except Exception:
                pass

        resolved_name = self._resolve_company_name(clean_sym, company_name)
        short_brand = re.sub(r"(?i)\b(ltd\.?|limited)\b", "", resolved_name).strip()

        # Prepend verified official NSE exchange filings for this ticker
        filings_map = self.fetch_exchange_announcements(force_refresh=False)
        articles: List[Dict[str, Any]] = list(filings_map.get(clean_sym, [])[:4])
        seen_prefixes = {" ".join(a["title"].lower().split()[:6]) for a in articles}

        query_term = (
            f'"{short_brand}" OR "{clean_sym}" NSE share'
            if short_brand and short_brand.upper() != clean_sym
            else f"{clean_sym} share price NSE"
        )
        encoded_query = urllib.parse.quote(query_term)
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-IN&gl=IN&ceid=IN:en"

        try:
            resp = requests.get(rss_url, headers=self.HEADERS, timeout=10)
            if resp.status_code == 200:
                root = ET.fromstring(resp.content)
                for item in root.findall(".//item")[: limit * 2]:
                    title = item.find("title").text if item.find("title") is not None else ""
                    link = item.find("link").text if item.find("link") is not None else ""
                    pub_date = item.find("pubDate").text if item.find("pubDate") is not None else ""
                    source = item.find("source").text if item.find("source") is not None else "Financial News"

                    prefix = " ".join(re.sub(r"[^a-z0-9\s]", "", title.lower()).split()[:6])
                    if prefix and prefix in seen_prefixes:
                        continue
                    if prefix:
                        seen_prefixes.add(prefix)

                    sentiment, base_weight, is_strict_gov, is_ctx_neg = self._evaluate_headline_event(
                        title, clean_sym, short_brand
                    )
                    rec_mult, age_days = self._recency_multiplier(pub_date)
                    articles.append({
                        "title": title,
                        "source": source,
                        "pubDate": pub_date,
                        "link": link,
                        "sentiment": sentiment,
                        "weight": round(base_weight * rec_mult, 2),
                        "recency_mult": rec_mult,
                        "age_days": age_days,
                        "is_strict_governance": is_strict_gov,
                        "is_critical": is_strict_gov or is_ctx_neg,
                        "is_exchange_filing": False,
                    })
                    if len(articles) >= limit:
                        break
        except Exception as e:
            if not articles:
                articles.append({
                    "title": f"Live market news feed momentarily offline ({str(e)})",
                    "source": "Market Feed",
                    "pubDate": str(datetime.now()),
                    "link": "#",
                    "sentiment": "Neutral",
                    "weight": 0.0,
                    "recency_mult": 1.0,
                    "age_days": 0,
                    "is_strict_governance": False,
                    "is_critical": False,
                    "is_exchange_filing": False,
                })

        if articles and not all(a.get("link") == "#" for a in articles):
            try:
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump(articles, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        return articles[:limit]

    @staticmethod
    def _mentions_company(lower_text: str, clean_sym: str, brand_name: str) -> bool:
        if not clean_sym and not brand_name:
            return True
        sym_l = clean_sym.lower().strip()
        if sym_l and re.search(rf"(?<![a-z0-9]){re.escape(sym_l)}(?![a-z0-9])", lower_text):
            return True
        words = [w.lower() for w in re.split(r"\s+", brand_name or "") if len(w) >= 4 and w.lower() not in ("india", "limited", "enterprises", "industries", "projects", "services")]
        if not words and brand_name:
            words = [w.lower() for w in brand_name.split() if len(w) >= 3]
        return any(w in lower_text for w in words[:2])

    def _evaluate_headline_event(
        self, text: str, clean_sym: str = "", brand_name: str = ""
    ) -> Tuple[str, float, bool, bool]:
        """Classifies headline sentiment with explicit company attribution on BOTH bullish and bearish rules."""
        lower = text.lower()
        is_generic_roundup = any(p in lower for p in self.GENERIC_MARKET_NOISE_PHRASES)
        mentions_co = self._mentions_company(lower, clean_sym, brand_name)

        # Require company attribution across material bullish AND bearish events
        if not mentions_co:
            return "Neutral", 0.0, False, False

        if any(kw in lower for kw in self.STRICT_GOVERNANCE_KEYWORDS):
            return "Critical Bearish", -4.0, True, False

        if not is_generic_roundup and any(kw in lower for kw in self.CONTEXTUAL_NEGATIVE_KEYWORDS):
            return "Critical Bearish", -3.0, False, True

        if not is_generic_roundup and any(kw in lower for kw in self.CRITICAL_BULLISH_KEYWORDS):
            return "Strong Bullish", +3.0, False, False

        bear_matches = sum(1 for kw in self.BEARISH_KEYWORDS if kw in lower)
        bull_matches = sum(1 for kw in self.BULLISH_KEYWORDS if kw in lower)

        if bear_matches > bull_matches:
            return "Bearish", -1.8 if not is_generic_roundup else -0.5, False, False
        if bull_matches > bear_matches:
            return "Bullish", +1.5 if not is_generic_roundup else +0.4, False, False

        return "Neutral", 0.0, False, False

    def get_fast_catalyst_summary(self, symbol: str, company_name: str = "") -> Dict[str, Any]:
        """Non-blocking catalyst lookup checking NSE exchange filings + cached news summary for screeners."""
        clean_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
        filings = self.fetch_exchange_announcements(force_refresh=False).get(clean_sym, [])
        cached_articles: List[Dict[str, Any]] = []
        cache_path = self.news_cache_dir / f"{clean_sym}.json"
        if cache_path.exists():
            try:
                if (time.time() - cache_path.stat().st_mtime) < 14400:
                    with open(cache_path, "r", encoding="utf-8") as f:
                        cached_articles = json.load(f) or []
            except Exception:
                pass

        combined = filings + [a for a in cached_articles if not a.get("is_exchange_filing")]
        has_gov_risk = any(a.get("is_strict_governance") and float(a.get("recency_mult", 1.0)) >= 0.5 for a in combined)
        top_cat = next(
            (a["title"] for a in combined if a.get("sentiment") in ("Strong Bullish", "Critical Bearish", "Bullish")),
            "",
        )
        return {
            "has_governance_risk": has_gov_risk,
            "latest_catalyst": top_cat[:140] if top_cat else "",
            "filings_count": len(filings),
        }

    def analyze(self, symbol: str, company_name: str = "") -> Dict[str, Any]:
        """Generates recency-weighted news sentiment & exchange filing audit."""
        clean_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
        resolved_name = self._resolve_company_name(clean_sym, company_name)
        articles = self.fetch_stock_news(clean_sym, resolved_name)

        if not articles:
            return {
                "score": 5.0,
                "sentiment_label": "Balanced / Neutral News Flow",
                "articles": [],
                "bullish_count": 0,
                "bearish_count": 0,
                "neutral_count": 0,
                "catalysts": [],
                "has_critical_bearish_event": False,
                "critical_alerts": [],
                "sell_risk_score": 2.5,
                "top_bearish_catalysts": [],
                "top_bullish_catalysts": [],
            }

        # Ignore stale (>90d, mult <= 0.1) articles for active critical hazard triggering
        strict_gov_alerts = [
            a["title"] for a in articles if a.get("is_strict_governance") and float(a.get("recency_mult", 1.0)) >= 0.5
        ]
        all_crit_alerts = [
            a["title"] for a in articles if a.get("is_critical") and float(a.get("recency_mult", 1.0)) >= 0.5
        ]
        has_critical = (len(strict_gov_alerts) >= 1) or (len(all_crit_alerts) >= 2)

        crit_bear_count = sum(1 for a in articles if a["sentiment"] == "Critical Bearish")
        reg_bear_count = sum(1 for a in articles if a["sentiment"] == "Bearish")
        crit_bull_count = sum(1 for a in articles if a["sentiment"] == "Strong Bullish")
        reg_bull_count = sum(1 for a in articles if a["sentiment"] == "Bullish")

        total_bull = crit_bull_count + reg_bull_count
        total_bear = crit_bear_count + reg_bear_count
        neutral_count = len(articles) - total_bull - total_bear

        weighted_delta = sum(float(a.get("weight") or 0.0) for a in articles) * 0.65
        final_score = max(1.0, min(round(5.0 + weighted_delta, 1), 10.0))

        raw_sell_risk = 2.0 + (len(strict_gov_alerts) * 4.5) + (crit_bear_count * 1.6) + (reg_bear_count * 0.8) - (total_bull * 0.6)
        sell_risk = max(1.0, min(round(raw_sell_risk, 1), 10.0))

        if has_critical:
            sentiment_label = "⚠️ HIGH-RISK BEARISH NEWS ALERT (Governance/Regulatory)"
        elif final_score >= 7.0:
            sentiment_label = "🔥 Strong Bullish News Catalyst"
        elif final_score >= 6.0:
            sentiment_label = "Positive / Bullish News Flow"
        elif final_score <= 3.5:
            sentiment_label = "Bearish News Flow / Headwinds"
        else:
            sentiment_label = "Balanced / Neutral News Flow"

        catalysts = [a["title"] for a in articles if a["sentiment"] in ["Strong Bullish", "Bullish", "Critical Bearish", "Bearish"]][:5]
        top_bear = [a["title"] for a in articles if a["sentiment"] in ["Critical Bearish", "Bearish"]][:3]
        top_bull = [a["title"] for a in articles if a["sentiment"] in ["Strong Bullish", "Bullish"]][:3]

        return {
            "score": final_score,
            "sentiment_label": sentiment_label,
            "articles": articles,
            "bullish_count": total_bull,
            "bearish_count": total_bear,
            "neutral_count": neutral_count,
            "catalysts": catalysts,
            "has_critical_bearish_event": has_critical,
            "critical_alerts": all_crit_alerts if has_critical else [],
            "sell_risk_score": sell_risk,
            "top_bearish_catalysts": top_bear,
            "top_bullish_catalysts": top_bull,
        }
