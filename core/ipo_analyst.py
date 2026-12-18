import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

from core.global_macro_news import format_inr_number


class IPOAnalyst:
    """
    Live Indian Mainboard & SME IPO Tracker and Grey Market Premium (GMP) Analyst.
    Primary source: ipomarket.in (/gmp, /ipo, /subscription, /gmp-accuracy, and cached /ipo/<slug> details).
    Automatic fallbacks: ipowatch.in JSON APIs and investorgain.com live GMP table.
    """

    IPOMARKET_BASE = "https://www.ipomarket.in"
    DETAIL_TTL_SEC = 21600  # 6 hours cache per /ipo/<slug> detail page
    MAX_DETAIL_FETCHES_PER_SYNC = 14
    NON_IPO_SLUGS = {"open", "upcoming", "listed", "mainboard", "sme", "status", "subscription", "gmp", "calendar"}

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    }

    def __init__(self, cache_file: Path = None):
        if cache_file is None:
            from config import CACHE_DIR
            self.cache_file = CACHE_DIR / "ipos.json"
        else:
            self.cache_file = Path(cache_file)
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.details_cache_file = self.cache_file.parent / "ipo_details_cache.json"
        self.accuracy_cache_file = self.cache_file.parent / "ipo_accuracy.json"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def fetch_live_ipos(self) -> List[Dict[str, Any]]:
        """
        Fetches active, upcoming, and recently listed IPOs with live GMP, lot size,
        category-wise subscription (QIB/NII/Retail), financials, and AI verdicts.
        Tries ipomarket.in first, merges missing issues from ipowatch/investorgain, then caches.
        """
        ipos = self._scrape_ipomarket_live()

        if not ipos or len(ipos) < 4:
            for fallback_fn in (self._scrape_ipowatch_live, self._scrape_investorgain_fallback):
                extra = fallback_fn()
                if extra:
                    seen_names = {self._norm_name(i.get("name", "")) for i in ipos}
                    for item in extra:
                        key = self._norm_name(item.get("name", ""))
                        if key and key not in seen_names:
                            ipos.append(item)
                            seen_names.add(key)

        if not ipos:
            ipos = self._load_cache_or_defaults()

        if ipos:
            try:
                with open(self.cache_file, "w", encoding="utf-8") as f:
                    json.dump(ipos, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        return ipos

    def get_gmp_accuracy_summary(self) -> Dict[str, Any]:
        """Returns cached /gmp-accuracy stats and Kostak / Subject-to-Sauda reference metadata."""
        if self.accuracy_cache_file.exists():
            try:
                with open(self.accuracy_cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict) and data:
                        return data
            except Exception:
                pass
        return self._default_accuracy_meta()

    def get_summary(self) -> Dict[str, Any]:
        """Provides quick overview metrics and enriched IPO list for dashboard widgets."""
        ipos = self.fetch_live_ipos()
        open_ipos = [i for i in ipos if "open" in str(i.get("status", "")).lower() or "active" in str(i.get("status", "")).lower()]
        upcoming_ipos = [i for i in ipos if "upcoming" in str(i.get("status", "")).lower()]
        listed_ipos = [i for i in ipos if "listed" in str(i.get("status", "")).lower()]
        high_gmp = [i for i in ipos if float(i.get("gmp_pct") or 0.0) >= 20.0]

        return {
            "total_tracked": len(ipos),
            "upcoming_count": len(upcoming_ipos),
            "active_count": len(open_ipos),
            "listed_count": len(listed_ipos),
            "high_conviction_count": len(high_gmp),
            "accuracy": self.get_gmp_accuracy_summary(),
            "ipos": ipos,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _norm_name(name: str) -> str:
        cleaned = re.sub(r"\b(limited|ltd|ipo|sme)\b", "", str(name or "").lower())
        return re.sub(r"[^a-z0-9]", "", cleaned)

    @staticmethod
    def _parse_float(raw: Any, default: float = 0.0) -> float:
        if raw is None:
            return default
        s = re.sub(r"[₹,\s%x+]", "", str(raw).replace("−", "-"))
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else default

    @staticmethod
    def _parse_int(raw: Any) -> Optional[int]:
        if raw is None:
            return None
        m = re.search(r"\d[\d,]*", str(raw))
        if not m:
            return None
        try:
            val = int(m.group(0).replace(",", ""))
            return val if val > 0 else None
        except ValueError:
            return None

    @staticmethod
    def _format_iso_date(val: Any) -> str:
        s = str(val or "").strip()
        if not s:
            return ""
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.strftime("%d %b %Y")
        except Exception:
            return s

    @classmethod
    def _clean_text(cls, val: Any) -> str:
        return re.sub(r"\s+", " ", str(val or "").replace("\xa0", " ").replace("⏱", "")).strip()

    @classmethod
    def _slug_from_href(cls, href: str) -> str:
        if "/ipo/" not in str(href or ""):
            return ""
        slug = str(href).split("/ipo/", 1)[-1].split("?", 1)[0].strip("/")
        return "" if slug.lower() in cls.NON_IPO_SLUGS else slug

    @staticmethod
    def _compute_verdict(status: str, gmp_pct: float, actual_gain_pct: Optional[float] = None) -> str:
        st_lower = str(status or "").lower()
        if "listed" in st_lower:
            gain = actual_gain_pct if actual_gain_pct is not None else gmp_pct
            if gain >= 40.0:
                return "🎉 MULTIBAGGER DEBUT"
            if gain > 0.0:
                return "✅ POSITIVE LISTING"
            if gain < 0.0:
                return "🔴 DISCOUNT LISTING"
            return "➖ FLAT LISTING"

        if gmp_pct >= 25.0:
            return "🔥 STRONG APPLY (High Listing Gain)"
        if gmp_pct >= 12.0:
            return "✅ APPLY (Moderate Listing Gain)"
        if gmp_pct > 0.0:
            return "ℹ️ CAUTIOUS / LONG TERM ONLY"
        if gmp_pct < 0.0:
            return "⚠️ AVOID (Negative GMP)"
        return "⏸️ AVOID / WATCH SUBSCRIPTION"

    @staticmethod
    def _default_accuracy_meta() -> Dict[str, Any]:
        return {
            "year_summary": {"year": "2026", "ipos": "—", "directional_accuracy": "—", "avg_price_accuracy": "—"},
            "buckets": [],
            "terms": [
                {"term": "GMP", "meaning": "Grey market price per share above upper issue price", "note": "Unofficial demand gauge"},
                {"term": "Kostak", "meaning": "Fixed amount paid per entire IPO application regardless of allotment", "note": "Informal side deal; no exchange protection"},
                {"term": "Subject to Sauda", "meaning": "Application premium paid only if allotment is received", "note": "Informal side deal; no legal recourse"},
            ],
            "disclaimer": "GMP is unofficial, unverified & unregulated. SEBI advises investors not to treat GMP as an assured listing forecast.",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    # ------------------------------------------------------------------
    # Primary Source: ipomarket.in
    # ------------------------------------------------------------------
    def _fetch_html(self, path: str, timeout: int = 12) -> str:
        url = path if path.startswith("http") else f"{self.IPOMARKET_BASE}{path}"
        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
            return resp.text if resp.status_code == 200 else ""
        except Exception as exc:
            print(f"[IPOAnalyst] Error fetching {url}: {exc}")
            return ""

    def _scrape_ipomarket_live(self) -> List[Dict[str, Any]]:
        """Concurrently scrapes /gmp, /ipo, /subscription, and /gmp-accuracy from ipomarket.in."""
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_gmp = pool.submit(self._fetch_html, "/gmp")
            f_ipo = pool.submit(self._fetch_html, "/ipo")
            f_sub = pool.submit(self._fetch_html, "/subscription")
            f_acc = pool.submit(self._fetch_html, "/gmp-accuracy")
            gmp_html = f_gmp.result()
            ipo_html = f_ipo.result()
            sub_html = f_sub.result()
            acc_html = f_acc.result()

        if not gmp_html and not ipo_html:
            return []

        records_by_key: Dict[str, Dict[str, Any]] = {}
        ordered_keys: List[str] = []

        def _upsert(slug: str, name: str, patch: Dict[str, Any]):
            key = slug or f"name:{self._norm_name(name)}"
            if not key or key == "name:":
                return
            if key not in records_by_key:
                records_by_key[key] = {"slug": slug, "name": name}
                ordered_keys.append(key)
            for pk, pv in patch.items():
                if pv not in (None, "", "—") or pk not in records_by_key[key]:
                    records_by_key[key][pk] = pv

        # 1. Parse /gmp (RSC JSON + Tables 0/1/2/3)
        accuracy_meta = self._default_accuracy_meta()
        if gmp_html:
            gmp_items, listed_items, terms = self._parse_ipomarket_gmp(gmp_html)
            for item in gmp_items + listed_items:
                _upsert(item.get("slug", ""), item.get("name", ""), item)
            if terms:
                accuracy_meta["terms"] = terms

        # 2. Enrich & merge extra IPOs from /ipo (Lot Size, Min. Investment, Upcoming/Listed extras)
        if ipo_html:
            for item in self._parse_ipomarket_ipo_directory(ipo_html):
                _upsert(item.get("slug", ""), item.get("name", ""), item)

        # 3. Enrich live QIB / bNII / sNII / Retail subscription from /subscription
        if sub_html:
            for sub in self._parse_ipomarket_subscription(sub_html):
                slug = sub.get("slug", "")
                key = slug or f"name:{self._norm_name(sub.get('name', ''))}"
                # Match existing key by slug or fallback normalized name
                if key not in records_by_key:
                    alt = next((k for k, v in records_by_key.items() if self._norm_name(v.get("name", "")) == self._norm_name(sub.get("name", ""))), None)
                    if alt:
                        key = alt
                if key in records_by_key:
                    for pk, pv in sub.items():
                        if pv not in (None, "", "—") or pk not in records_by_key[key]:
                            records_by_key[key][pk] = pv
                else:
                    _upsert(slug, sub.get("name", ""), sub)

        # 4. Parse & persist /gmp-accuracy stats
        if acc_html:
            parsed_acc = self._parse_ipomarket_accuracy(acc_html)
            if parsed_acc.get("buckets") or parsed_acc.get("year_summary", {}).get("ipos") != "—":
                accuracy_meta.update(parsed_acc)
        try:
            with open(self.accuracy_cache_file, "w", encoding="utf-8") as f:
                json.dump(accuracy_meta, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        # Sort priority before detail enrichment so active/top-GMP issues always get priority
        items_list = sorted([records_by_key[k] for k in ordered_keys], key=self._ipo_sort_key)
        self._enrich_cached_ipo_details(items_list)

        # Normalize every item to canonical schema and re-sort with final statuses/GMPs
        normalized = [self._finalize_ipo_record(rec) for rec in items_list if rec.get("name")]
        normalized.sort(key=self._ipo_sort_key)
        return normalized

    @staticmethod
    def _ipo_sort_key(it: Dict[str, Any]) -> Tuple[int, float]:
        st = str(it.get("status", "")).lower()
        rank = 0 if "open" in st else (1 if "upcoming" in st else (2 if "closed" in st else 3))
        return (rank, -float(it.get("gmp_pct") or 0.0))

    @classmethod
    def _parse_ipomarket_gmp(cls, html: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, str]]]:
        """Parses Mainboard/SME live GMP items, Recently Listed Table 2, and Kostak/Sauda terms from /gmp."""
        main_items: List[Dict[str, Any]] = []
        seen_slugs = set()

        # A. Extract structured RSC arrays embedded in Next.js payload
        unesc = html.replace('\\"', '"').replace("\\\\", "\\")
        for arr_str in re.findall(r'\[\{"id":.*?\}\]', unesc):
            try:
                arr = json.loads(arr_str)
            except Exception:
                continue
            if not isinstance(arr, list):
                continue
            for obj in arr:
                if not isinstance(obj, dict) or not obj.get("companyName"):
                    continue
                slug = str(obj.get("slug") or "").strip("/")
                if slug in seen_slugs:
                    continue
                if slug:
                    seen_slugs.add(slug)

                p_low = obj.get("priceLow")
                p_high = obj.get("priceHigh")
                if p_low and p_high:
                    price_band = f"₹{p_low}" if p_low == p_high else f"₹{p_low} – ₹{p_high}"
                elif p_high or p_low:
                    price_band = f"₹{p_high or p_low}"
                else:
                    price_band = "TBA"

                gmp_val = obj.get("gmpPrice")
                gmp_pct = float(obj.get("gmpPercentage") or 0.0)
                est_list = obj.get("estimatedListingPrice")
                open_str = cls._format_iso_date(obj.get("openDate"))
                close_str = cls._format_iso_date(obj.get("closeDate"))
                rec_str = cls._format_iso_date(obj.get("recordedAt"))
                raw_status = str(obj.get("status") or "UPCOMING").upper()
                status_label = "Open" if raw_status == "OPEN" else ("Upcoming" if raw_status == "UPCOMING" else raw_status.title())
                cat = "SME" if str(obj.get("ipoType", "")).upper() == "SME" else "Mainboard"

                main_items.append({
                    "slug": slug,
                    "name": str(obj.get("companyName")).strip(),
                    "category": cat,
                    "status": status_label,
                    "open_date": open_str,
                    "close_date": close_str,
                    "issue_period": f"{open_str} – {close_str}" if open_str and close_str else (open_str or "TBA"),
                    "price_band": price_band,
                    "price_high": float(p_high or p_low or 0.0),
                    "gmp_inr": f"₹{gmp_val}" if gmp_val is not None else "—",
                    "gmp_num": float(gmp_val) if gmp_val is not None else 0.0,
                    "gmp_pct": round(gmp_pct, 2),
                    "est_listing": f"₹{est_list}" if est_list else "—",
                    "gmp_updated": rec_str or "Today",
                    "gmp_source": str(obj.get("gmpSource") or "ipomarket.in"),
                    "source_url": f"{cls.IPOMARKET_BASE}/ipo/{slug}" if slug else f"{cls.IPOMARKET_BASE}/gmp",
                    "data_source": "ipomarket.in",
                })

        # B. HTML Table fallback / supplement (also captures Updated hh:mm, Table 2 Recently Listed, Table 3 Terms)
        soup = BeautifulSoup(html, "html.parser")
        listed_items: List[Dict[str, Any]] = []
        terms: List[Dict[str, str]] = []

        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            if len(rows) < 2:
                continue
            headers = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
            h_join = " | ".join(headers)

            # Live GMP tables (Table 0 Mainboard & Table 1 SME)
            if "gmp" in h_join and "open date" in h_join:
                heading = table.find_previous(["h2", "h3"])
                is_sme = bool(heading and "sme" in heading.get_text(" ", strip=True).lower())
                col_map = {cls._hdr_key(h): i for i, h in enumerate(headers)}
                for tr in rows[1:]:
                    tds = tr.find_all("td")
                    if len(tds) < 6:
                        continue
                    a_tag = tr.select_one('a[href*="/ipo/"]')
                    name = a_tag.get_text(" ", strip=True) if a_tag else tds[0].get_text(" ", strip=True)
                    slug = cls._slug_from_href(a_tag.get("href", "")) if a_tag else ""
                    if not name:
                        continue

                    open_d = cls._cell(tds, col_map, "open date")
                    close_d = cls._cell(tds, col_map, "close date")
                    p_band = cls._cell(tds, col_map, "price band") or "TBA"
                    gmp_inr = cls._cell(tds, col_map, "gmp (") or "—"
                    gmp_pct_raw = cls._cell(tds, col_map, "gmp %")
                    est_l = cls._cell(tds, col_map, "est. listing") or "—"
                    st_raw = cls._cell(tds, col_map, "status").upper()
                    upd = cls._cell(tds, col_map, "updated")

                    if slug and slug in seen_slugs:
                        # Update exact formatted 'Updated' time (e.g. '18 Dec, 09:15') on matched RSC item
                        for ex in main_items:
                            if ex.get("slug") == slug and upd and upd != "—":
                                ex["gmp_updated"] = upd
                        continue

                    if slug:
                        seen_slugs.add(slug)
                    gmp_pct = cls._parse_float(gmp_pct_raw, 0.0)
                    status_label = "Open" if "OPEN" in st_raw else ("Upcoming" if "UPCOMING" in st_raw else st_raw.title() or "Upcoming")
                    main_items.append({
                        "slug": slug,
                        "name": name,
                        "category": "SME" if is_sme or "sme-ipo" in slug else "Mainboard",
                        "status": status_label,
                        "open_date": open_d,
                        "close_date": close_d,
                        "issue_period": f"{open_d} – {close_d}" if open_d and close_d else (open_d or "TBA"),
                        "price_band": p_band,
                        "price_high": cls._extract_upper_price(p_band),
                        "gmp_inr": gmp_inr,
                        "gmp_num": cls._parse_float(gmp_inr, 0.0),
                        "gmp_pct": round(gmp_pct, 2),
                        "est_listing": est_l,
                        "gmp_updated": upd or "Today",
                        "source_url": f"{cls.IPOMARKET_BASE}/ipo/{slug}" if slug else f"{cls.IPOMARKET_BASE}/gmp",
                        "data_source": "ipomarket.in",
                    })

            # Recently Listed — Final GMP vs Actual Listing (Table 2)
            elif "final gmp" in h_join and "actual gain" in h_join:
                col_map = {cls._hdr_key(h): i for i, h in enumerate(headers)}
                for tr in rows[1:]:
                    tds = tr.find_all("td")
                    if len(tds) < 6:
                        continue
                    a_tag = tr.select_one('a[href*="/ipo/"]')
                    name = a_tag.get_text(" ", strip=True) if a_tag else tds[0].get_text(" ", strip=True)
                    slug = cls._slug_from_href(a_tag.get("href", "")) if a_tag else ""
                    listed_dt = cls._cell(tds, col_map, "listed")
                    issue_p = cls._cell(tds, col_map, "issue price")
                    final_gmp_raw = cls._cell(tds, col_map, "final gmp")
                    list_p = cls._cell(tds, col_map, "listing price")
                    act_gain_raw = cls._cell(tds, col_map, "actual gain")

                    final_gmp_pct = cls._parse_float(final_gmp_raw, 0.0)
                    act_gain_pct = cls._parse_float(act_gain_raw, 0.0)
                    listed_items.append({
                        "slug": slug,
                        "name": name,
                        "category": "SME" if "sme-ipo" in slug else "Mainboard",
                        "status": "Recently Listed",
                        "issue_period": f"Listed {listed_dt}" if listed_dt else "Recently Listed",
                        "price_band": issue_p or "—",
                        "price_high": cls._parse_float(issue_p, 0.0),
                        "gmp_inr": final_gmp_raw,
                        "gmp_num": 0.0,
                        "gmp_pct": round(act_gain_pct, 2),
                        "final_gmp_pct": round(final_gmp_pct, 2),
                        "listing_price": list_p or "—",
                        "actual_gain_pct": round(act_gain_pct, 2),
                        "est_listing": list_p or "—",
                        "subscription_total": f"Listed @ {list_p} ({act_gain_pct:+.2f}%)" if list_p else "Listed",
                        "source_url": f"{cls.IPOMARKET_BASE}/ipo/{slug}" if slug else f"{cls.IPOMARKET_BASE}/gmp",
                        "data_source": "ipomarket.in",
                    })

            # GMP vs Kostak vs Subject to Sauda Explainer (Table 3)
            elif "kostak" in h_join or "what it means" in h_join:
                for tr in rows[1:]:
                    tds = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
                    if len(tds) >= 3:
                        terms.append({"term": tds[0], "meaning": tds[1], "note": tds[2]})

        return main_items, listed_items, terms

    @classmethod
    def _parse_ipomarket_ipo_directory(cls, html: str) -> List[Dict[str, Any]]:
        """Parses /ipo tables for Lot Size, Min. Investment, and additional Upcoming/Listed IPOs."""
        soup = BeautifulSoup(html, "html.parser")
        items: List[Dict[str, Any]] = []
        seen = set()

        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            if len(rows) < 2:
                continue
            headers = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
            col_map = {cls._hdr_key(h): i for i, h in enumerate(headers)}
            heading = table.find_previous(["h2", "h3"])
            h_txt = heading.get_text(" ", strip=True).lower() if heading else ""
            is_sme = "sme" in h_txt

            for tr in rows[1:]:
                tds = tr.find_all("td")
                if len(tds) < 4:
                    continue
                a_tag = tr.select_one('a[href*="/ipo/"]')
                if a_tag:
                    # Remove nested initials badge span if inside <a>
                    name_parts = [t for t in a_tag.stripped_strings]
                    name = name_parts[-1] if name_parts else a_tag.get_text(" ", strip=True)
                    slug = cls._slug_from_href(a_tag.get("href", ""))
                else:
                    name = tds[0].get_text(" ", strip=True)
                    slug = ""
                key = slug or cls._norm_name(name)
                if not name or key in seen:
                    continue
                seen.add(key)

                lot_raw = cls._cell(tds, col_map, "lot size")
                lot_num = cls._parse_int(lot_raw)
                min_inv = cls._cell(tds, col_map, "min. investment")
                p_band = cls._cell(tds, col_map, "price band") or cls._cell(tds, col_map, "issue price") or "TBA"
                open_d = cls._cell(tds, col_map, "open")
                close_d = cls._cell(tds, col_map, "close")
                list_d = cls._cell(tds, col_map, "listing date")
                st_cell = cls._cell(tds, col_map, "status").upper()
                list_gain = cls._cell(tds, col_map, "listing gain")
                gmp_raw = cls._cell(tds, col_map, "gmp")

                if st_cell:
                    status = "Open" if "OPEN" in st_cell else ("Upcoming" if "UPCOMING" in st_cell else st_cell.title())
                elif list_d:
                    status = "Recently Listed"
                else:
                    status = "Upcoming"

                rec: Dict[str, Any] = {
                    "slug": slug,
                    "name": name,
                    "category": "SME" if is_sme or "sme-ipo" in slug else "Mainboard",
                    "status": status,
                    "lot_size": str(lot_num) if lot_num else (lot_raw or "TBA"),
                    "min_investment": min_inv if min_inv and min_inv != "—" else "",
                    "price_band": p_band,
                    "price_high": cls._extract_upper_price(p_band),
                    "source_url": f"{cls.IPOMARKET_BASE}/ipo/{slug}" if slug else f"{cls.IPOMARKET_BASE}/ipo",
                    "data_source": "ipomarket.in",
                }
                if open_d and close_d:
                    rec["open_date"] = open_d
                    rec["close_date"] = close_d
                    rec["issue_period"] = f"{open_d} – {close_d}"
                elif list_d:
                    rec["issue_period"] = f"Listed {list_d}"

                if list_gain and list_gain != "—":
                    gain_val = cls._parse_float(list_gain, 0.0)
                    rec["actual_gain_pct"] = round(gain_val, 2)
                    rec["gmp_pct"] = round(gain_val, 2)
                    rec["subscription_total"] = f"Listed ({gain_val:+.2f}%)"
                elif gmp_raw and gmp_raw not in ("—", ""):
                    pct_m = re.search(r'([+\-]?\d+(?:\.\d+)?)\s*%', gmp_raw)
                    inr_m = re.search(r'₹\s*-?\d+(?:\.\d+)?', gmp_raw)
                    if inr_m:
                        rec["gmp_inr"] = inr_m.group(0).replace(" ", "")
                        rec["gmp_num"] = cls._parse_float(rec["gmp_inr"], 0.0)
                    if pct_m:
                        rec["gmp_pct"] = round(float(pct_m.group(1)), 2)

                items.append(rec)

        return items

    @classmethod
    def _parse_ipomarket_subscription(cls, html: str) -> List[Dict[str, Any]]:
        """Parses live BSE/NSE QIB, sNII, bNII, Retail, and Total multiples from /subscription."""
        soup = BeautifulSoup(html, "html.parser")
        out: List[Dict[str, Any]] = []
        seen = set()

        for a_tag in soup.select('a[href^="/ipo/"]'):
            slug = cls._slug_from_href(a_tag.get("href", ""))
            if not slug or slug in seen:
                continue
            card = a_tag.parent
            for _ in range(6):
                txt_chk = card.get_text(" ", strip=True) if card else ""
                if card and "QIB" in txt_chk and "Total" in txt_chk:
                    break
                card = card.parent if card else None
            if not card:
                continue
            seen.add(slug)
            tokens = [t.strip() for t in card.get_text(" | ", strip=True).split("|") if t.strip()]
            tok_upper = {t.upper() for t in tokens[:10]}
            if "OPEN" in tok_upper:
                sub_status = "Open"
            elif "CLOSED" in tok_upper:
                sub_status = "Closed"
            elif "UPCOMING" in tok_upper:
                sub_status = "Upcoming"
            else:
                sub_status = ""

            price_band_card = next((cls._clean_text(t) for t in tokens[:8] if "₹" in t and ("–" in t or "-" in t)), "")

            def _val_after(label_prefix: str) -> str:
                lp = label_prefix.lower()
                for idx, tok in enumerate(tokens[:-1]):
                    if tok.lower().startswith(lp):
                        nxt = tokens[idx + 1]
                        if re.search(r"\d+(?:\.\d+)?x|—", nxt):
                            return nxt
                return "—"

            qib = _val_after("QIB")
            bnii = _val_after("bNII")
            snii = _val_after("sNII")
            retail = _val_after("Retail")
            total = _val_after("Total")
            lot_sz = None
            for idx, tok in enumerate(tokens[:-1]):
                if "Lot" in tok:
                    lot_sz = cls._parse_int(tokens[idx + 1])
                    if lot_sz:
                        break
            upd = ""
            for idx, tok in enumerate(tokens[:-1]):
                if tok.lower().startswith("last updated"):
                    upd = tokens[idx + 1]
                    break

            nii_str = f"{bnii}/{snii}" if bnii != "—" or snii != "—" else "—"
            nii_display = bnii if (bnii != "—" and snii == "—") else (snii if (snii != "—" and bnii == "—") else nii_str)
            rec_sub: Dict[str, Any] = {
                "slug": slug,
                "name": cls._clean_text(a_tag.get_text(" ", strip=True)),
                "lot_size": str(lot_sz) if lot_sz else "",
                "sub_qib": qib,
                "sub_nii": nii_display,
                "sub_retail": retail,
                "sub_updated": upd,
            }
            if sub_status:
                rec_sub["status"] = sub_status
            if price_band_card:
                rec_sub["price_band"] = price_band_card
            if total != "—":
                rec_sub["subscription_total"] = total
            out.append(rec_sub)
        return out

    @classmethod
    def _parse_ipomarket_accuracy(cls, html: str) -> Dict[str, Any]:
        """Parses historical GMP accuracy buckets and annual stats from /gmp-accuracy."""
        soup = BeautifulSoup(html, "html.parser")
        result: Dict[str, Any] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M")}
        buckets = []
        for table in soup.find_all("table"):
            rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
            if len(rows) < 2:
                continue
            hdr = " ".join(rows[0]).lower()
            if "gmp size" in hdr:
                for r in rows[1:]:
                    if len(r) >= 4:
                        buckets.append({"range": r[0], "ipos": r[1], "directional": r[2], "price_accuracy": r[3]})
            elif "listing year" in hdr and len(rows) > 1 and len(rows[1]) >= 4:
                r = rows[1]
                result["year_summary"] = {
                    "year": r[0],
                    "ipos": r[1],
                    "directional_accuracy": r[2],
                    "avg_price_accuracy": r[3],
                }
        if buckets:
            result["buckets"] = buckets
        return result

    @classmethod
    def _parse_ipomarket_detail_page(cls, html: str) -> Dict[str, Any]:
        """Extracts Issue Size, Fresh Issue, Exchange, About snippet, and latest FY financials from /ipo/<slug>."""
        soup = BeautifulSoup(html, "html.parser")
        detail: Dict[str, Any] = {}

        for table in soup.find_all("table"):
            rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
            if not rows:
                continue
            # Key-value table (Registrar, Exchange, Issue Size, Fresh Issue)
            if len(rows[0]) == 2:
                for k, v in rows:
                    kl = k.lower()
                    if kl == "issue size" and v != "—":
                        detail["issue_size_cr"] = f"{cls._parse_float(v, 0.0):.2f}" if cls._parse_float(v, 0.0) > 0 else v
                    elif kl == "fresh issue" and v != "—":
                        detail["fresh_issue_cr"] = v
                    elif kl == "exchange" and v != "—":
                        detail["exchange"] = v
                    elif kl == "face value" and v != "—":
                        detail["face_value"] = v
            # Financials table (Fiscal Year | Revenue | PAT | EPS | P/E | ROE)
            elif "fiscal year" in " ".join(rows[0]).lower() and len(rows) > 1:
                hdrs = [h.lower() for h in rows[0]]
                fy_row = rows[1]
                fin_parts = [f"<b>{fy_row[0]}</b>"]
                for label, match_key in [("Rev", "revenue"), ("PAT", "pat"), ("EPS", "eps"), ("P/E", "p/e")]:
                    idx = next((i for i, h in enumerate(hdrs) if match_key in h), None)
                    if idx is not None and idx < len(fy_row) and fy_row[idx] not in ("—", ""):
                        suffix = " Cr" if label in ("Rev", "PAT") else ("x" if label == "P/E" else "")
                        prefix = "₹" if label in ("Rev", "PAT") else ""
                        fin_parts.append(f"{label}: {prefix}{fy_row[idx]}{suffix}")
                if len(fin_parts) > 1:
                    detail["financials_summary"] = " · ".join(fin_parts)

        # Extract concise About summary
        for h in soup.find_all(["h2", "h3"]):
            if h.get_text(" ", strip=True).lower().startswith("about "):
                p = h.find_next("p")
                if p:
                    about_txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True))
                    detail["about"] = (about_txt[:190] + "...") if len(about_txt) > 190 else about_txt
                    break

        return detail

    def _enrich_cached_ipo_details(self, items: List[Dict[str, Any]]) -> None:
        """Populates issue_size_cr, exchange, fresh_issue_cr & financials via TTL disk cache."""
        cache: Dict[str, Any] = {}
        if self.details_cache_file.exists():
            try:
                with open(self.details_cache_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        cache = loaded
            except Exception:
                cache = {}

        now_ts = time.time()
        to_fetch: List[str] = []
        for it in items:
            slug = it.get("slug", "")
            if not slug:
                continue
            cached_entry = cache.get(slug)
            is_fresh = isinstance(cached_entry, dict) and (now_ts - float(cached_entry.get("_ts", 0))) < self.DETAIL_TTL_SEC
            if is_fresh:
                for k, v in cached_entry.items():
                    if k != "_ts" and v and k not in it:
                        it[k] = v
            elif len(to_fetch) < self.MAX_DETAIL_FETCHES_PER_SYNC and (
                "open" in str(it.get("status", "")).lower() or "upcoming" in str(it.get("status", "")).lower()
            ):
                to_fetch.append(slug)

        if not to_fetch:
            return

        def _fetch_one(sl: str) -> Tuple[str, Dict[str, Any]]:
            html = self._fetch_html(f"/ipo/{sl}", timeout=6)
            return sl, (self._parse_ipomarket_detail_page(html) if html else {})

        with ThreadPoolExecutor(max_workers=4) as pool:
            for sl, det in pool.map(_fetch_one, to_fetch):
                if det:
                    cache[sl] = {**det, "_ts": now_ts}
                    for it in items:
                        if it.get("slug") == sl:
                            for k, v in det.items():
                                if v and k not in it:
                                    it[k] = v

        try:
            with open(self.details_cache_file, "w", encoding="utf-8") as f:
                json.dump(cache, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def _finalize_ipo_record(cls, raw: Dict[str, Any]) -> Dict[str, Any]:
        """Normalizes merged ipomarket fields into canonical schema expected across backend & UI."""
        status = str(raw.get("status") or "Upcoming")
        gmp_pct = round(float(raw.get("gmp_pct") or 0.0), 2)
        actual_gain_pct = raw.get("actual_gain_pct")
        lot_num = cls._parse_int(raw.get("lot_size"))
        gmp_num = float(raw.get("gmp_num") or 0.0)
        price_high = float(raw.get("price_high") or cls._extract_upper_price(raw.get("price_band", "")) or 0.0)

        min_inv = str(raw.get("min_investment") or "").strip()
        if not min_inv and lot_num and price_high > 0:
            min_inv = f"₹{format_inr_number(round(lot_num * price_high), decimals=0)}"

        est_profit_lot = ""
        if lot_num and gmp_num != 0 and "listed" not in status.lower():
            sign = "+" if gmp_num > 0 else "-"
            est_profit_lot = f"{sign}₹{format_inr_number(abs(round(lot_num * gmp_num)), decimals=0)}"

        sub_total = str(raw.get("subscription_total") or "").strip()
        if not sub_total:
            sub_total = "Yet to Open" if "upcoming" in status.lower() else ("Active" if "open" in status.lower() else "Listed")

        issue_size = str(raw.get("issue_size_cr") or "TBA").strip()
        exchange = str(raw.get("exchange") or "").strip()
        sector = str(raw.get("sector") or (f"{exchange} Listing" if exchange else ("SME Equities" if raw.get("category") == "SME" else "Mainboard Equities")))

        est_listing = str(raw.get("est_listing") or "—")
        gmp_upd = str(raw.get("gmp_updated") or "Live")
        analysis_parts = []
        if raw.get("about"):
            analysis_parts.append(re.sub(r"<[^>]+>", "", str(raw["about"])))
        elif "listed" in status.lower() and raw.get("listing_price"):
            analysis_parts.append(
                f"Issued at {raw.get('price_band', '—')} • Listed @ {raw.get('listing_price')} "
                f"(Actual: {actual_gain_pct:+.2f}% vs Final GMP: {raw.get('final_gmp_pct', 0.0):+.2f}%)."
                if actual_gain_pct is not None else f"Listed issue ({raw.get('issue_period', '')})."
            )
        else:
            analysis_parts.append(
                f"Dates: {raw.get('issue_period', 'TBA')} • Est. Listing: {est_listing} ({gmp_pct:+.2f}%)"
                + (f" • Est. Lot Profit: {est_profit_lot}" if est_profit_lot else "")
                + (f" • Updated: {gmp_upd}" if gmp_upd else "")
            )
        if raw.get("financials_summary"):
            clean_fin = re.sub(r"<[^>]+>", "", str(raw["financials_summary"]))
            analysis_parts.append(clean_fin)

        clean_name = cls._clean_text(raw["name"])
        clean_period = cls._clean_text(raw.get("issue_period") or "TBA")
        open_d = cls._clean_text(raw.get("open_date", ""))
        close_d = cls._clean_text(raw.get("close_date", ""))
        return {
            "slug": raw.get("slug", ""),
            "source_url": raw.get("source_url", f"{cls.IPOMARKET_BASE}/gmp"),
            "name": clean_name,
            "category": raw.get("category") or "Mainboard",
            "sector": sector,
            "exchange": exchange or ("NSE/BSE SME" if raw.get("category") == "SME" else "NSE/BSE"),
            "status": status,
            "open_date": open_d,
            "close_date": close_d,
            "issue_period": clean_period,
            "price_band": raw.get("price_band") or "TBA",
            "lot_size": str(lot_num) if lot_num else (raw.get("lot_size") or "TBA"),
            "min_investment": min_inv or "—",
            "issue_size_cr": issue_size,
            "fresh_issue_cr": raw.get("fresh_issue_cr", ""),
            "gmp_inr": raw.get("gmp_inr") or "—",
            "gmp_pct": gmp_pct,
            "est_listing": est_listing,
            "est_profit_lot": est_profit_lot,
            "gmp_updated": gmp_upd,
            "subscription_total": sub_total,
            "sub_qib": raw.get("sub_qib", "—"),
            "sub_nii": raw.get("sub_nii", "—"),
            "sub_retail": raw.get("sub_retail", "—"),
            "final_gmp_pct": raw.get("final_gmp_pct"),
            "listing_price": raw.get("listing_price", ""),
            "actual_gain_pct": actual_gain_pct,
            "financials_summary": raw.get("financials_summary", ""),
            "verdict": cls._compute_verdict(status, gmp_pct, actual_gain_pct),
            "analysis": " | ".join(analysis_parts),
            "data_source": raw.get("data_source", "ipomarket.in"),
        }

    @staticmethod
    def _hdr_key(h: str) -> str:
        return re.sub(r"[↕▲▼\s]+$", "", str(h or "").strip().lower())

    @staticmethod
    def _cell(tds: list, col_map: Dict[str, int], prefix: str) -> str:
        idx = next((v for k, v in col_map.items() if k.startswith(prefix)), None)
        if idx is None or idx >= len(tds):
            return ""
        return tds[idx].get_text(" ", strip=True)

    @classmethod
    def _extract_upper_price(cls, price_band: str) -> float:
        nums = re.findall(r"\d+(?:\.\d+)?", str(price_band or "").replace(",", ""))
        if not nums:
            return 0.0
        try:
            return max(float(x) for x in nums)
        except ValueError:
            return 0.0

    # ------------------------------------------------------------------
    # Legacy Fallbacks: ipowatch.in & investorgain.com
    # ------------------------------------------------------------------
    def _scrape_ipowatch_live(self) -> List[Dict[str, Any]]:
        """Fallback scraper using ipowatch.in backend API endpoints."""
        ipos = []
        seen = set()
        iw_headers = {**self.HEADERS, "Referer": "https://ipowatch.in/", "Origin": "https://ipowatch.in"}

        try:
            resp = requests.get("https://ipowatch.in/server/api/ipo/GetIpoListing", headers=iw_headers, timeout=8)
            if resp.status_code == 200:
                data = resp.json()
                for it in (data.get("data") or data.get("result") or []):
                    name = str(it.get("name") or "").strip()
                    if not name or name.lower() in seen:
                        continue
                    seen.add(name.lower())
                    premium_pct = self._parse_float(it.get("premiumPct"), 0.0)
                    gmp_val = it.get("gmp") or 0.0
                    gmp_display = it.get("gmpDisplay") or (f"₹{gmp_val}" if float(gmp_val or 0) > 0 else "—")
                    raw_sz = str(it.get("issueSize") or "TBA").replace("Cr", "").replace("₹", "").strip()
                    try:
                        sz_float = float(raw_sz)
                        size_cr = f"{round(sz_float / 1e7, 2)}" if sz_float > 1e6 else f"{sz_float:.2f}"
                    except Exception:
                        size_cr = raw_sz if raw_sz and raw_sz not in ["0.00", "0"] else "TBA"

                    status = str(it.get("issueStatus") or "Upcoming").strip()
                    sub_display = str(it.get("subDisplay") or "—").strip()
                    if sub_display in ("—", ""):
                        sub_display = "Yet to Open" if status == "Upcoming" else "Active"

                    ipos.append(self._finalize_ipo_record({
                        "name": name,
                        "category": it.get("type") or "Mainboard",
                        "sector": it.get("sector") or "Equities / Industry",
                        "status": status,
                        "issue_period": it.get("dates") or "TBA",
                        "price_band": it.get("priceBand") or "TBA",
                        "lot_size": str(it.get("lotSize") or "TBA").replace("shares", "").strip(),
                        "issue_size_cr": size_cr,
                        "gmp_inr": gmp_display,
                        "gmp_num": self._parse_float(gmp_display, 0.0),
                        "gmp_pct": round(premium_pct, 1),
                        "est_listing": f"₹{it.get('estPrice')}" if it.get("estPrice") else "—",
                        "subscription_total": sub_display,
                        "data_source": "ipowatch.in",
                    }))
        except Exception as e:
            print(f"[IPOAnalyst] Error querying ipowatch GetIpoListing: {e}")

        return ipos

    def _scrape_investorgain_fallback(self) -> List[Dict[str, Any]]:
        """Fallback scraper using investorgain live GMP table."""
        url = "https://www.investorgain.com/report/live-ipo-gmp/331/"
        ipos = []
        try:
            r = requests.get(url, headers=self.HEADERS, timeout=8)
            if r.status_code == 200:
                soup = BeautifulSoup(r.content, "html.parser")
                table = soup.find("table")
                if table:
                    for row in table.find_all("tr")[1:13]:
                        cols = [c.get_text(" ", strip=True) for c in row.find_all(["td"])]
                        if len(cols) >= 9:
                            name_raw = cols[0].split("IPO")[0].split("SME")[0].strip()
                            pct_m = re.search(r"\(([\d\.]+)%\)", cols[1])
                            pct = float(pct_m.group(1)) if pct_m else 0.0
                            inr_m = re.search(r"₹\s*([\d\.]+)", cols[1])
                            gmp_inr = f"₹{inr_m.group(1)}" if inr_m else "—"
                            ipos.append(self._finalize_ipo_record({
                                "name": name_raw,
                                "category": "SME" if "SME" in cols[0] else "Mainboard",
                                "sector": "Indian Equities",
                                "status": "Upcoming",
                                "issue_period": f"{cols[7]} - {cols[8]}",
                                "price_band": f"₹{cols[4]}",
                                "lot_size": cols[6],
                                "issue_size_cr": cols[5].replace("₹", "").replace("Cr", "").strip(),
                                "gmp_inr": gmp_inr,
                                "gmp_num": self._parse_float(gmp_inr, 0.0),
                                "gmp_pct": round(pct, 1),
                                "subscription_total": cols[3] if cols[3] != "-" else "Yet to Open",
                                "data_source": "investorgain.com",
                            }))
        except Exception as e:
            print(f"[IPOAnalyst] Error scraping investorgain: {e}")
        return ipos

    def _load_cache_or_defaults(self) -> List[Dict[str, Any]]:
        """Loads locally cached IPO data if network feeds momentarily fail."""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                    if cached and isinstance(cached, list) and len(cached) > 0:
                        return cached
            except Exception:
                pass

        return [
            self._finalize_ipo_record({
                "name": "Anjali Labtech",
                "category": "Mainboard",
                "sector": "NSE/BSE Listing",
                "status": "Open",
                "issue_period": "18 Dec 2026 – 22 Dec 2026",
                "price_band": "₹512 – ₹539",
                "lot_size": "27",
                "issue_size_cr": "1100.00",
                "gmp_inr": "₹303",
                "gmp_num": 303.0,
                "gmp_pct": 56.22,
                "est_listing": "₹842",
                "subscription_total": "Active",
                "data_source": "offline-default",
            })
        ]
