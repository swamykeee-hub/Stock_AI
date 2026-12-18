import csv
import io
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List

import requests
import config


class UniverseManager:
    """
    Maintains an up-to-date, survivorship-clean NSE stock catalog across
    Nifty Total Market (750 Large/Mid/Smallcap) and Nifty Microcap 250,
    removing dummy corporate-action placeholders and preserving curated gems.
    """

    SOURCES = [
        ("https://www.niftyindices.com/IndexConstituent/ind_niftytotalmarket_list.csv", "Total Market 750"),
        ("https://www.niftyindices.com/IndexConstituent/ind_niftymicrocap250_list.csv", "Microcap 250"),
    ]
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.niftyindices.com/",
    }

    CURATED_GROWTH_SEEDS = [
        {"symbol": "CUPID", "name": "Cupid Ltd.", "sector": "Healthcare", "index_tier": "Smallcap Seed"},
        {"symbol": "FIEMIND", "name": "Fiem Industries Ltd.", "sector": "Automobile and Auto Components", "index_tier": "Smallcap Seed"},
        {"symbol": "SJS", "name": "SJS Enterprises Ltd.", "sector": "Automobile and Auto Components", "index_tier": "Smallcap Seed"},
        {"symbol": "STYLAMIND", "name": "Stylam Industries Ltd.", "sector": "Consumer Durables", "index_tier": "Smallcap Seed"},
        {"symbol": "SHAILY", "name": "Shaily Engineering Plastics Ltd.", "sector": "Capital Goods", "index_tier": "Smallcap Seed"},
        {"symbol": "BAJAJCON", "name": "Bajaj Consumer Care Ltd.", "sector": "Fast Moving Consumer Goods", "index_tier": "Smallcap Seed"},
        {"symbol": "MARKSANS", "name": "Marksans Pharma Ltd.", "sector": "Healthcare", "index_tier": "Smallcap Seed"},
        {"symbol": "IGIL", "name": "International Gemological Institute (India) Ltd.", "sector": "Services", "index_tier": "Smallcap Seed"},
        {"symbol": "CEMPRO", "name": "Cemindia Projects Ltd.", "sector": "Construction", "index_tier": "Smallcap Seed"},
    ]

    def __init__(self, catalog_path: Path = None):
        self.catalog_path = Path(catalog_path) if catalog_path else (config.DATA_DIR / "nse_stocks.json")
        self.catalog_path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def is_valid_nse_symbol(sym: str) -> bool:
        clean = str(sym or "").strip().upper()
        if not clean or len(clean) > 20:
            return False
        if clean.startswith("DUMMY"):
            return False
        return bool(re.match(r"^[A-Z0-9&-]+$", clean))

    def load_catalog(self) -> List[Dict[str, str]]:
        if not self.catalog_path.exists():
            return []
        try:
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return [r for r in data if isinstance(r, dict) and self.is_valid_nse_symbol(r.get("symbol", ""))]
        except Exception:
            return []

    def _fetch_csv_rows(self, url: str, tier_label: str) -> List[Dict[str, str]]:
        rows: List[Dict[str, str]] = []
        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=10)
            if resp.status_code != 200 or "," not in resp.text:
                return []
            reader = csv.DictReader(io.StringIO(resp.text))
            for rec in reader:
                sym = str(rec.get("Symbol") or "").strip().upper()
                series = str(rec.get("Series") or "EQ").strip().upper()
                if series not in ("EQ", "BE", "BZ", "") or not self.is_valid_nse_symbol(sym):
                    continue
                name = str(rec.get("Company Name") or sym).strip()
                sector = str(rec.get("Industry") or "Equities").strip() or "Equities"
                rows.append({
                    "symbol": sym,
                    "name": name,
                    "sector": sector,
                    "index_tier": tier_label,
                })
        except Exception as exc:
            print(f"[UniverseManager] Error fetching {url}: {exc}")
        return rows

    def refresh_universe(self, force: bool = False, max_age_sec: int = 86400) -> List[Dict[str, str]]:
        """Refreshes expanded ~950+ NSE catalog dynamically if stale or missing, preserving valid seeds."""
        existing = self.load_catalog()
        if not force and existing and len(existing) >= 700 and self.catalog_path.exists():
            if (time.time() - self.catalog_path.stat().st_mtime) < max_age_sec:
                return existing

        merged: Dict[str, Dict[str, str]] = {}
        fetched_any = False
        for url, tier_label in self.SOURCES:
            batch = self._fetch_csv_rows(url, tier_label)
            if batch:
                fetched_any = True
                for item in batch:
                    sym = item["symbol"]
                    if sym not in merged:
                        merged[sym] = item

        # Preserve prior valid non-dummy equities + curated seeds so tracked stocks never disappear silently
        for item in existing + self.CURATED_GROWTH_SEEDS:
            sym = str(item.get("symbol", "")).strip().upper()
            if self.is_valid_nse_symbol(sym) and sym not in merged:
                merged[sym] = {
                    "symbol": sym,
                    "name": str(item.get("name") or sym).strip(),
                    "sector": str(item.get("sector") or "Equities").strip() or "Equities",
                    "index_tier": str(item.get("index_tier") or "Curated Growth").strip(),
                }

        catalog = sorted(merged.values(), key=lambda x: x["symbol"])
        if catalog and (fetched_any or not existing or len(catalog) > len(existing)):
            try:
                with open(self.catalog_path, "w", encoding="utf-8") as f:
                    json.dump(catalog, f, indent=2, ensure_ascii=False)
            except Exception:
                pass
        return catalog or existing
