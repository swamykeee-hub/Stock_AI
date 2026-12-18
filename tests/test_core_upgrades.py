import inspect
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from bs4 import BeautifulSoup
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from core.ai_performance_scorecard import AIPerformanceScorecard
from core.feed_health import collect_feed_health
from core.fund_manager_radar import FundManagerRadar
from core.hidden_gems_screener import HiddenGemsScreener
from core.html_generator import HTMLReportGenerator
from core.market_data import MarketDataManager
from core.mutual_fund_analyst import MutualFundAnalyst
from core.portfolio_health_auditor import PortfolioHealthAuditor
from core.sync_server import (
    _load_portfolio_file,
    _save_portfolio_file,
    push_to_github_pages,
    run_server,
)
from core.telegram_alert_bot import TelegramAlertBot


class TestMutualFundAnalyst(unittest.TestCase):
    def test_amfi_enrichment_cagr_and_sharpe(self):
        # Build synthetic 6-year descending NAV history (~18% CAGR)
        today = datetime(2026, 11, 23)
        rows = []
        for i in range(0, 365 * 6, 7):
            dt = today - timedelta(days=i)
            years_back = i / 365.0
            nav = 200.0 / ((1.18) ** years_back)
            rows.append({"date": dt.strftime("%d-%m-%Y"), "nav": f"{nav:.4f}"})

        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {"data": rows}

        with tempfile.TemporaryDirectory() as tmp:
            mf = MutualFundAnalyst()
            mf.CACHE_FILE = Path(tmp) / "mf_cache.json"
            with patch("core.mutual_fund_analyst.requests.get", return_value=mock_resp):
                funds = mf.get_all_funds(force_refresh=True)

            self.assertEqual(len(funds), 8)
            first = funds[0]
            self.assertTrue(first["is_live_nav"])
            self.assertAlmostEqual(first["nav"], 200.0, places=1)
            self.assertGreater(first["return_3y_cagr"], 15.0)
            self.assertGreater(first["sharpe_ratio"], 0.5)

            # Cached read does not hit network
            with patch("core.mutual_fund_analyst.requests.get", side_effect=AssertionError("Should hit cache")):
                cached = mf.get_all_funds(force_refresh=False)
            self.assertEqual(len(cached), 8)


class TestFundManagerRadar(unittest.TestCase):
    def test_sync_preserves_core_and_promotes_top_inflections(self):
        with tempfile.TemporaryDirectory() as tmp:
            radar = FundManagerRadar()
            radar.RADAR_FILE = Path(tmp) / "monitored_stocks.json"
            # Force re-init with defaults + a stale promoted entry
            base = [dict(x) for x in radar.DEFAULT_MONITORED_STOCKS[:4]]
            base.append({
                "symbol": "STALE_PROMO",
                "name": "Stale Promoted Ltd",
                "sector": "Chemicals",
                "setup_type": "Old",
                "monitoring_status": "Watch",
                "entry_trigger": 100.0,
                "target_3m": 120.0,
                "target_1y": 140.0,
                "stop_loss": 90.0,
                "cio_conviction": 9.1,
                "auto_promoted": True,
                "institutional_thesis": "Old",
                "catalysts": [],
            })
            radar.RADAR_FILE.write_text(json.dumps(base), encoding="utf-8")

            picks = [
                {
                    "symbol": "TESTINFLECT",
                    "name": "Test Inflect Ltd",
                    "sector": "Pharma",
                    "archetype_short": "Laurus-Type Inflection",
                    "conviction_score": 9.6,
                    "inflection_score": 9.5,
                    "cmp": 500.0,
                    "target_1": 580.0,
                    "target_2": 690.0,
                    "stop_loss": 455.0,
                    "ret_1y": 82.0,
                    "roce_pct": 24.5,
                    "opm_expansion_bps": 240,
                    "qtr_pat_yoy_pct": 55.0,
                    "inst_4q_delta_pct": 3.2,
                    "fundamental_strengths": ["OPM surge"],
                },
                {
                    "symbol": "LOWPICK",
                    "name": "Low Pick",
                    "sector": "IT",
                    "conviction_score": 7.5,
                    "cmp": 200.0,
                },
            ]

            merged = radar.sync_with_scanner_results(picks, max_promote=2)
            syms = [m["symbol"] for m in merged]
            self.assertIn("TESTINFLECT", syms)
            self.assertNotIn("STALE_PROMO", syms)
            self.assertNotIn("LOWPICK", syms)
            for core_s in base[:4]:
                self.assertIn(core_s["symbol"], syms)


class TestAIPerformanceScorecard(unittest.TestCase):
    def test_record_refresh_resolve_and_honest_empty_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist_path = Path(tmp) / "history.json"
            hist_path.write_text("[]", encoding="utf-8")
            sc = AIPerformanceScorecard(history_file=hist_path)

            # Empty metrics must be 0.0 (no fake hardcoded defaults)
            empty_m = sc.get_performance_metrics()
            self.assertEqual(empty_m["win_rate_pct"], 0.0)
            self.assertEqual(empty_m["resolved_trades_count"], 0)

            picks = [
                {
                    "symbol": "WINCO",
                    "archetype_short": "Laurus-Type Inflection",
                    "conviction_score": 9.4,
                    "cmp": 100.0,
                    "target_1": 115.0,
                    "stop_loss": 92.0,
                    "sector": "Pharma",
                },
                {
                    "symbol": "LOSSCO",
                    "archetype_short": "Stage-2 Breakout",
                    "conviction_score": 8.9,
                    "cmp": 200.0,
                    "target_1": 230.0,
                    "stop_loss": 185.0,
                    "sector": "Auto",
                },
            ]
            added = sc.record_new_signals(picks, nifty_close=25000.0)
            self.assertEqual(added, 2)
            # Duplicate call same day should add 0
            self.assertEqual(sc.record_new_signals(picks, nifty_close=25000.0), 0)

            quotes = {
                "WINCO": {"currentPrice": 118.0, "dayHigh": 119.0, "dayLow": 112.0},
                "LOSSCO": {"currentPrice": 180.0, "dayHigh": 195.0, "dayLow": 179.0},
            }
            res = sc.refresh_outcomes(quotes_map=quotes, nifty_close=25500.0)
            self.assertEqual(res["resolved_trades_count"], 2)
            self.assertEqual(res["win_rate_pct"], 50.0)
            self.assertIn("avg_alpha_vs_nifty", res)
            self.assertNotEqual(res["avg_alpha_vs_nifty"], "Tracking Live")


class TestPortfolioHealthAuditor(unittest.TestCase):
    def test_tax_status_and_concentration_guardrails(self):
        near_ltcg_date = (datetime.now().date() - timedelta(days=350)).strftime("%Y-%m-%d")
        ltcg_date = (datetime.now().date() - timedelta(days=400)).strftime("%Y-%m-%d")
        self.assertIn("Near-LTCG", PortfolioHealthAuditor._evaluate_tax_status(near_ltcg_date)["tax_status"])
        self.assertIn("LTCG Eligible", PortfolioHealthAuditor._evaluate_tax_status(ltcg_date)["tax_status"])

        auditor = PortfolioHealthAuditor()
        # Synthetic bullish candles for 2 holdings (unequal weighting > 35% + > 25%)
        dates = pd.date_range(end=datetime.now(), periods=210, freq="D")
        candles = pd.DataFrame({
            "Date": dates,
            "Open": [100.0] * 210,
            "High": [105.0] * 210,
            "Low": [98.0] * 210,
            "Close": [100.0 + i * 0.2 for i in range(210)],
            "Volume": [100000] * 210,
        })
        auditor.market_data.get_historical_candles = MagicMock(return_value=candles)
        auditor.fund_analyst.analyze = MagicMock(return_value={"score": 7.5, "metrics": {"roce_pct": 20}, "inflection": {}})
        auditor.news_analyst.analyze = MagicMock(return_value={"has_critical_bearish_event": False, "critical_alerts": [], "top_bearish_catalysts": [], "score": 6.0})

        holdings = [
            {"symbol": "TCS", "qty": 100, "buyPrice": 120.0, "cached_cmp": 140.0, "buyDate": near_ltcg_date},
            {"symbol": "INFY", "qty": 100, "buyPrice": 120.0, "cached_cmp": 140.0, "buyDate": ltcg_date},
            {"symbol": "HDFCBANK", "qty": 10, "buyPrice": 120.0, "cached_cmp": 140.0, "buyDate": ltcg_date},
        ]
        res = auditor.audit_entire_portfolio(holdings, strategy_mode="long_term")
        self.assertEqual(res["total_holdings_count"], 3)
        self.assertTrue(len(res["sector_allocation"]) >= 2)
        self.assertTrue(any("Concentration" in msg or "Overweight" in msg for msg in res["concentration_alerts"]))
        self.assertIsNotNone(res["diversification_score"])


class TestFeedHealthSyncAndAlerts(unittest.TestCase):
    def test_localhost_default_cooldown_portfolio_io_and_telegram(self):
        sig = inspect.signature(run_server)
        self.assertEqual(sig.parameters["host"].default, "127.0.0.1")

        fh = collect_feed_health()
        self.assertIn("feeds", fh)
        self.assertEqual(fh["total_feeds"], 6)
        self.assertTrue(any(f["feed"] == "IPO & GMP Feed" for f in fh["feeds"]))

        # Cooldown skips redundant push
        import core.sync_server as ss
        old_ts = ss._last_git_push_ts
        try:
            ss._last_git_push_ts = time.time()
            self.assertTrue(push_to_github_pages("test", force=False))
        finally:
            ss._last_git_push_ts = old_ts

        # Portfolio persistence helper test using temp path
        with tempfile.TemporaryDirectory() as tmp:
            orig_pf = ss.PORTFOLIO_FILE
            try:
                ss.PORTFOLIO_FILE = Path(tmp) / "port.json"
                saved = _save_portfolio_file([
                    {"symbol": "lauruslabs.ns", "qty": 10, "buyPrice": 500.5, "buyDate": "2026-01-10"},
                    {"symbol": "", "qty": 0, "buyPrice": 10},
                ])
                self.assertEqual(len(saved), 1)
                self.assertEqual(saved[0]["symbol"], "LAURUSLABS")
                loaded = _load_portfolio_file()
                self.assertEqual(loaded[0]["buyDate"], "2026-01-10")
            finally:
                ss.PORTFOLIO_FILE = orig_pf

        # Telegram catalyst alert digest builder
        bot = TelegramAlertBot()
        with patch.object(bot, "send_raw_message", return_value=True) as mock_send:
            sent = bot.send_portfolio_catalyst_alerts(
                portfolio_audit={"holdings": [{"symbol": "TCS"}], "urgent_alerts": [], "concentration_alerts": ["Overweight"]},
                corporate_actions={"dividends": [{"symbol": "TCS", "dividend_amount": "₹25", "ex_date": "01-Dec"}], "earnings": []},
                bullish_picks=[{"symbol": "ACUTAAS", "conviction_score": 9.6, "archetype_short": "Laurus-Type Inflection", "cmp": 1950}],
            )
            self.assertTrue(sent)
            msg = mock_send.call_args[0][0]
            self.assertIn("TCS", msg)
            self.assertIn("ACUTAAS", msg)


class TestHTMLReportGeneratorModular(unittest.TestCase):
    def test_external_vs_standalone_outputs_and_dom_invariants(self):
        scan_file = Path(config.SCHEDULE_CONFIG["DAILY_SCAN_FILE"])
        with open(scan_file, "r", encoding="utf-8") as f:
            scan_data = json.load(f)

        with tempfile.TemporaryDirectory() as tmp:
            ext_repo_test = config.BASE_DIR / "_test_ext_dashboard.html"
            standalone_test = Path(tmp) / "standalone_report.html"
            try:
                HTMLReportGenerator.generate(scan_data, [], [ext_repo_test, standalone_test])
                ext_html = ext_repo_test.read_text(encoding="utf-8")
                std_html = standalone_test.read_text(encoding="utf-8")

                # Repo HTML references external cache-busted assets and is substantially smaller
                self.assertIn('href="web/styles.css?v=', ext_html)
                self.assertIn('src="web/stock_data.js?v=', ext_html)
                self.assertIn('src="web/dashboard.js?v=', ext_html)
                self.assertLess(len(ext_html), len(std_html) - 250000)

                # Standalone HTML embeds inline style & script
                self.assertIn("<style>", std_html)
                self.assertIn("const NSE_DATABASE =", std_html)

                # DOM & SVG invariants on generated HTML
                soup = BeautifulSoup(ext_html, "html.parser")
                self.assertGreaterEqual(len(soup.select(".index-card")), 19)
                self.assertIsNotNone(soup.select_one("#feedHealthRibbon"))
                self.assertIsNotNone(soup.select_one("#portBuyDateInput"))
                self.assertIsNotNone(soup.select_one("#portConcentrationBanner"))
                self.assertIn("iv-met-sheet", ext_html)
                self.assertIn("iv-met-rod", ext_html)
                self.assertIn("Swamy Chouhan - 9000632912", ext_html)
                self.assertIn("Alpha vs NIFTY 50", ext_html)
                self.assertIn("switchView('hidden_gems', this)", ext_html)
                self.assertIsNotNone(soup.select_one("#view-hidden_gems"))
                self.assertIsNotNone(soup.select_one("#hiddenGemsTable"))
                css_txt = (config.BASE_DIR / "web" / "styles.css").read_text(encoding="utf-8")
                self.assertIn("grid-auto-rows: 112px;", css_txt)
                self.assertIn("height: 112px;", css_txt)
                self.assertIn("minmax(225px, 1fr)", css_txt)
                self.assertIn("font-size: 14px;", css_txt)
                self.assertIn("font-weight: 800;", css_txt)
                self.assertIn("color: #7dd3fc;", css_txt)
                self.assertIn("color: #1e40af;", css_txt)
            finally:
                if ext_repo_test.exists():
                    ext_repo_test.unlink()


class TestCandleRangeNormalization(unittest.TestCase):
    def test_period_aliases_map_to_yahoo_months(self):
        md = MarketDataManager()
        called_urls = []

        def _fake_get(url, headers=None, timeout=10):
            called_urls.append(url)
            resp = MagicMock(status_code=200)
            resp.json.return_value = {
                "chart": {
                    "result": [{
                        "timestamp": [1760000000, 1760086400],
                        "indicators": {"quote": [{"open": [100, 101], "high": [102, 103], "low": [99, 100], "close": [101, 102], "volume": [1000, 1200]}]},
                    }]
                }
            }
            return resp

        with patch("core.market_data.requests.get", side_effect=_fake_get):
            for p in ["1m", "3m", "6m", "1y"]:
                df = md.get_historical_candles("RUBICON", period=p, interval="1d")
                self.assertEqual(len(df), 2)

        self.assertIn("range=1mo&", called_urls[0])
        self.assertIn("range=3mo&", called_urls[1])
        self.assertIn("range=6mo&", called_urls[2])
        self.assertIn("range=1y&", called_urls[3])


class TestHiddenGemsScreener(unittest.TestCase):
    def test_gate_filtering_and_live_market_movement_updates(self):
        # Anti-bubble gate rejects extreme valuation & weak cash-conversion stocks (like 297x P/E)
        bubble_fund = {
            "score": 8.7,
            "metrics": {"market_cap_cr": "49342", "stock_pe": "291", "roce_pct": "33.9", "roe_pct": "27.6"},
            "inflection": {"qtr_pat_yoy_pct": 133.3, "qtr_sales_yoy_pct": 122.0},
            "balance_inst": {"debt_to_equity": 0.2, "cfo_to_pat_3y": 0.23, "promoter_pledge_pct": 0.0},
        }
        self.assertFalse(HiddenGemsScreener.passes_fundamental_gate(bubble_fund, is_seed=False))

        # Quality small-cap gate accepts high-ROCE, low-debt, cash-rich, reasonably valued stocks
        gem_fund = {
            "score": 9.6,
            "metrics": {"market_cap_cr": "5311", "stock_pe": "18.7", "peg_ratio": "0.60", "roce_pct": "29.3", "roe_pct": "22.6"},
            "inflection": {"qtr_pat_yoy_pct": 31.2, "qtr_sales_yoy_pct": 31.0},
            "balance_inst": {"debt_to_equity": 0.05, "cfo_to_pat_3y": 0.84, "promoter_pledge_pct": 0.0},
        }
        self.assertTrue(HiddenGemsScreener.passes_fundamental_gate(gem_fund, is_seed=True))
        self.assertEqual(HiddenGemsScreener.classify_cap_tier(5311), "Small Cap")
        self.assertEqual(HiddenGemsScreener.classify_cap_tier(18922), "Mid Cap")

        with tempfile.TemporaryDirectory() as tmp:
            scr = HiddenGemsScreener()
            scr.CACHE_FILE = Path(tmp) / "hidden_gems.json"

            sample_gems = [
                {
                    "symbol": "FIEMIND",
                    "name": "Fiem Industries Ltd.",
                    "sector": "Automobile and Auto Components",
                    "cap_tier": "Small Cap",
                    "mcap_cr": 5311.0,
                    "base_screener_cmp": 2000.0,
                    "base_mcap_cr": 5300.0,
                    "base_pe": 18.7,
                    "base_peg": 0.60,
                    "cmp": 2000.0,
                    "h52": 2200.0,
                    "l52": 1500.0,
                    "ema_20": 2010.0,
                    "ema_50": 1980.0,
                    "ema_200": 1950.0,
                    "atr": 45.0,
                    "rsi": 52.0,
                    "fund_score": 9.6,
                    "roce": 29.3,
                    "pe": 18.7,
                    "peg": 0.60,
                    "volume_ratio": 1.4,
                }
            ]
            # Simulate market rally moving CMP from 2000 -> 2150 (+7.5% toward 52W high)
            quotes_map = {
                "FIEMIND": {"currentPrice": 2150.0, "change": 150.0, "changePercent": 7.5, "fiftyTwoWeekHigh": 2200.0, "fiftyTwoWeekLow": 1500.0}
            }
            updated = scr.refresh_live_market_movements(sample_gems, quotes_map=quotes_map)
            self.assertEqual(len(updated), 1)
            g = updated[0]
            self.assertEqual(g["cmp"], 2150.0)
            self.assertEqual(g["day_change_pct"], 7.5)
            self.assertEqual(g["status_key"], "breakout")
            self.assertGreater(g["target_1"], 2150.0)
            self.assertLess(g["stop_loss"], 2150.0)
            self.assertTrue(scr.CACHE_FILE.exists())


class TestBullionRatesAndMetals(unittest.TestCase):
    def test_bullion_parsing_fallback_and_macro_order(self):
        from core.global_macro_news import GlobalMacroNewsAnalyst, format_inr_number
        from core.index_visuals import get_index_visual_backdrop

        self.assertEqual(format_inr_number(124800), "1,24,800")
        self.assertEqual(format_inr_number(165000), "1,65,000")
        self.assertEqual(format_inr_number(1520), "1,520")

        sample_gold_html = """
        <table>
            <tr><th>Gram</th><th>24K</th><th>22K</th><th>18K</th></tr>
            <tr><td>10</td><td>₹1,24,800 (+1,520)</td><td>₹1,14,400 (+1,400)</td><td>₹93,600 (+1,140)</td></tr>
        </table>
        """
        sample_silver_html = """
        <table>
            <tr><th>Gram</th><th>Today</th><th>Yesterday</th><th>Change</th></tr>
            <tr><td>1000</td><td>₹1,65,000</td><td>₹1,63,000</td><td>+2,000</td></tr>
        </table>
        """
        gold_parsed = GlobalMacroNewsAnalyst._parse_goodreturns_gold_html(sample_gold_html)
        silver_parsed = GlobalMacroNewsAnalyst._parse_goodreturns_silver_html(sample_silver_html)

        self.assertEqual(gold_parsed["Gold 24K (₹/10g)"]["price"], 124800.0)
        self.assertEqual(gold_parsed["Gold 24K (₹/10g)"]["change"], 1520.0)
        self.assertEqual(gold_parsed["Gold 22K (₹/10g)"]["price"], 114400.0)
        self.assertEqual(silver_parsed["Silver (₹/kg)"]["price"], 165000.0)
        self.assertEqual(silver_parsed["Silver (₹/kg)"]["change"], 2000.0)

        # Fallback computation from COMEX+FX when HTML requests fail
        analyst = GlobalMacroNewsAnalyst()
        with patch("requests.get", side_effect=RuntimeError("network offline")):
            fb = analyst.fetch_indian_bullion_rates(
                gold_usd={"price": 3594.0, "change_pct": 1.5},
                silver_usd={"price": 41.76, "change_pct": 2.0},
                usd_inr={"price": 92.54, "change_pct": -0.5},
            )
        self.assertIn("Gold 24K (₹/10g)", fb)
        self.assertIn("Gold 22K (₹/10g)", fb)
        self.assertIn("Silver (₹/kg)", fb)
        self.assertGreater(fb["Gold 24K (₹/10g)"]["price"], fb["Gold 22K (₹/10g)"]["price"])
        self.assertGreater(fb["Silver (₹/kg)"]["price"], 50000.0)

        # Verify card visual themes for Gold & Silver
        _, gold_theme = get_index_visual_backdrop("Gold 24K (₹/10g)")
        _, silver_theme = get_index_visual_backdrop("Silver (₹/kg)")
        self.assertEqual(gold_theme, "idx-theme-amber")
        self.assertEqual(silver_theme, "idx-theme-cyan")

    def test_html_renders_gold_and_silver_after_dxy(self):
        from core.html_generator import HTMLReportGenerator
        from bs4 import BeautifulSoup

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_file = tmp_path / "test_dashboard.html"
            scan_data = {
                "timestamp": "2026-11-26 17:15:00",
                "indices": {
                    "NIFTY 50": {"value": 25884.50, "change": 65.25, "percent": 0.25},
                },
                "macro_snapshot": {
                    "macro": {
                        "Brent Crude ($/bbl)": {"price": 90.24, "change": -0.40, "change_pct": -0.44},
                        "US 10-Yr Yield (%)": {"price": 4.85, "change": -0.05, "change_pct": -1.14},
                        "US Dollar Index (DXY)": {"price": 103.74, "change": 0.07, "change_pct": 0.07},
                        "Gold 24K (₹/10g)": {"price": 124800.0, "change": 1520.0, "change_pct": 1.23},
                        "Gold 22K (₹/10g)": {"price": 114400.0, "change": 1400.0, "change_pct": 1.24},
                        "Silver (₹/kg)": {"price": 165000.0, "change": 0.0, "change_pct": 0.0},
                    }
                },
                "market_regime": {"regime": "Bull", "regime_color": "green", "health_score": 75, "leading_sector": "IT"},
                "institutional_flow": {"fii_net_cr": 100.0, "dii_net_cr": 200.0, "nifty_pcr": 1.03, "max_pain": 25800},
                "momentum_leaders": [],
                "hidden_gems": [],
                "factor_stocks": [],
                "fifty_two_week_stocks": [],
                "bullish_picks": [],
                "monitored_radar": [],
                "mutual_funds": [],
                "ipos": [],
                "earnings_dividends": {},
                "win_rate_scorecard": {},
                "feed_health": {},
            }
            with patch("core.fifty_two_week_high_tracker.FiftyTwoWeekHighTracker.scan_52_week_highs", return_value=[]), \
                 patch("core.factor_screener.SmartFactorScreener.scan_factors", return_value=[]), \
                 patch("core.hidden_gems_screener.HiddenGemsScreener.scan_hidden_gems", return_value=[]):
                HTMLReportGenerator.generate(scan_data, [], [out_file])
            soup = BeautifulSoup(out_file.read_text(encoding="utf-8"), "html.parser")
            names = [el.get_text(strip=True) for el in soup.select(".indices-grid .index-name")]
            dxy_idx = names.index("US Dollar Index (DXY)")
            self.assertEqual(
                names[dxy_idx + 1:dxy_idx + 4],
                ["Gold 24K (₹/10g)", "Gold 22K (₹/10g)", "Silver (₹/kg)"],
            )
            vals = {
                card.select_one(".index-name").get_text(strip=True): card.select_one(".index-val").get_text(strip=True)
                for card in soup.select(".indices-grid .index-card")
                if card.select_one(".index-name") and card.select_one(".index-val")
            }
            self.assertEqual(vals["Gold 24K (₹/10g)"], "₹1,24,800")
            self.assertEqual(vals["Gold 22K (₹/10g)"], "₹1,14,400")
            self.assertEqual(vals["Silver (₹/kg)"], "₹1,65,000")


class TestIPOMarketIntegration(unittest.TestCase):
    def test_ipomarket_parsing_enrichment_fallback_and_html(self):
        from core.ipo_analyst import IPOAnalyst
        from core.html_generator import HTMLReportGenerator
        from bs4 import BeautifulSoup

        sample_gmp_html = """
        <script>self.__next_f.push([1,"[{\\"id\\":\\"1\\",\\"slug\\":\\"anjali-labtech-ipo\\",\\"companyName\\":\\"Anjali Labtech\\",\\"ipoType\\":\\"MAINBOARD\\",\\"status\\":\\"OPEN\\",\\"priceLow\\":512,\\"priceHigh\\":539,\\"openDate\\":\\"2026-12-18T00:00:00.000Z\\",\\"closeDate\\":\\"2026-12-22T00:00:00.000Z\\",\\"gmpPrice\\":303,\\"gmpPercentage\\":56.22,\\"subjectToSauda\\":null,\\"estimatedListingPrice\\":842,\\"recordedAt\\":\\"2026-12-18T03:45:00.834Z\\",\\"gmpSource\\":\\"ipoguru\\"}]"])</script>
        <table>
            <tr><th>Company</th><th>Open Date</th><th>Price Band</th><th>GMP (₹)</th><th>GMP %</th><th>Est. Listing</th><th>Trend</th><th>Status</th><th>Close Date</th><th>Updated</th></tr>
            <tr><td><a href="/ipo/anjali-labtech-ipo">Anjali Labtech</a></td><td>18 Dec</td><td>₹512 – ₹539</td><td>₹303</td><td>+56.22%</td><td>₹842</td><td></td><td>OPEN</td><td>22 Dec 2026</td><td>18 Dec, 09:15</td></tr>
        </table>
        <table>
            <tr><th>Company</th><th>Listed</th><th>Issue Price</th><th>Final GMP %</th><th>Listing Price</th><th>Actual Gain</th></tr>
            <tr><td><a href="/ipo/lalbaba-engineering-ipo">Lalbaba Engineering</a></td><td>17 Dec 2026</td><td>₹422</td><td>+27.01%</td><td>₹530</td><td>+25.60%</td></tr>
        </table>
        <table>
            <tr><th>Term</th><th>What it means</th><th>What to know</th></tr>
            <tr><td>Kostak</td><td>Fixed price for entire IPO application</td><td>Informal side deal</td></tr>
        </table>
        """
        sample_ipo_html = """
        <h2>Mainboard IPOs</h2>
        <table>
            <tr><th>Company</th><th>Status</th><th>Open</th><th>Close</th><th>Price Band</th><th>Lot Size</th><th>Min. Investment</th><th>GMP</th><th>Action</th></tr>
            <tr><td><a href="/ipo/anjali-labtech-ipo"><span>AL</span> Anjali Labtech</a></td><td>OPEN</td><td>18 Dec 2026</td><td>22 Dec 2026</td><td>₹512 – ₹539</td><td>27</td><td>₹14,553</td><td>₹303 (+56.22%)</td><td>Apply</td></tr>
        </table>
        """
        sample_sub_html = """
        <div>
            <span>MAINBOARD</span>
            <a href="/ipo/anjali-labtech-ipo">Anjali Labtech</a>
            <span>OPEN</span>
            <span>₹512–₹539</span>
            <span>Lot</span><span>27</span>
            <span>QIB</span><span>2.50x</span>
            <span>bNII</span><span>4.10x</span>
            <span>sNII</span><span>1.80x</span>
            <span>Retail</span><span>3.20x</span>
            <span>Total</span><span>2.95x</span>
            <span>Last updated:</span><span>18 Dec 2026 09:45</span>
        </div>
        """
        sample_acc_html = """
        <table>
            <tr><th>GMP size</th><th>IPOs</th><th>Right on gain or loss</th><th>Avg price accuracy</th></tr>
            <tr><td>20-30%</td><td>22</td><td>22 of 22 (100%)</td><td>85%</td></tr>
        </table>
        <table>
            <tr><th>Listing year</th><th>IPOs</th><th>Right on gain or loss</th><th>Avg price accuracy</th></tr>
            <tr><td>2026</td><td>224</td><td>176 of 224 (79%)</td><td>89%</td></tr>
        </table>
        """
        sample_detail_html = """
        <h2>About Anjali Labtech</h2>
        <p>India's largest MPCVD diamond machine manufacturer.</p>
        <table>
            <tr><td>Exchange</td><td>BSE</td></tr>
            <tr><td>Issue Size</td><td>₹1100.00 Cr</td></tr>
            <tr><td>Fresh Issue</td><td>₹925.00 Cr</td></tr>
        </table>
        <table>
            <tr><th>Fiscal Year</th><th>Revenue (₹Cr)</th><th>PAT (₹Cr)</th><th>EPS</th><th>P/E</th></tr>
            <tr><td>FY26</td><td>615.51</td><td>200.92</td><td>13.39</td><td>40.24</td></tr>
        </table>
        """

        with tempfile.TemporaryDirectory() as tmp:
            analyst = IPOAnalyst(cache_file=Path(tmp) / "ipos.json")

            def _mock_fetch(path: str, timeout: int = 12) -> str:
                if path == "/gmp":
                    return sample_gmp_html
                if path == "/ipo":
                    return sample_ipo_html
                if path == "/subscription":
                    return sample_sub_html
                if path == "/gmp-accuracy":
                    return sample_acc_html
                if path.startswith("/ipo/anjali-labtech-ipo"):
                    return sample_detail_html
                return ""

            with patch.object(analyst, "_fetch_html", side_effect=_mock_fetch), \
                 patch.object(analyst, "_scrape_ipowatch_live", return_value=[]), \
                 patch.object(analyst, "_scrape_investorgain_fallback", return_value=[]):
                ipos = analyst.fetch_live_ipos()

            self.assertEqual(len(ipos), 2)
            open_ipo = next(x for x in ipos if x["name"] == "Anjali Labtech")
            listed_ipo = next(x for x in ipos if x["name"] == "Lalbaba Engineering")

            self.assertEqual(open_ipo["status"], "Open")
            self.assertEqual(open_ipo["lot_size"], "27")
            self.assertEqual(open_ipo["min_investment"], "₹14,553")
            self.assertEqual(open_ipo["est_listing"], "₹842")
            self.assertEqual(open_ipo["est_profit_lot"], "+₹8,181")
            self.assertEqual(open_ipo["issue_size_cr"], "1100.00")
            self.assertEqual(open_ipo["subscription_total"], "2.95x")
            self.assertEqual(open_ipo["sub_qib"], "2.50x")
            self.assertEqual(open_ipo["sub_retail"], "3.20x")
            self.assertIn("FY26", open_ipo["financials_summary"])

            self.assertEqual(listed_ipo["status"], "Recently Listed")
            self.assertEqual(listed_ipo["actual_gain_pct"], 25.6)
            self.assertEqual(listed_ipo["final_gmp_pct"], 27.01)

            acc = analyst.get_gmp_accuracy_summary()
            self.assertEqual(acc["year_summary"]["avg_price_accuracy"], "89%")
            self.assertEqual(len(acc["buckets"]), 1)

            # Fallback works cleanly if ipomarket.in returns empty
            fallback_item = [{
                "name": "Fallback IPO", "category": "Mainboard", "sector": "IT",
                "status": "Upcoming", "issue_period": "TBA", "price_band": "₹100",
                "lot_size": "10", "issue_size_cr": "500", "gmp_inr": "₹20",
                "gmp_pct": 20.0, "subscription_total": "Yet to Open",
                "verdict": "✅ APPLY", "analysis": "Fallback ok",
            }]
            with patch.object(analyst, "_scrape_ipomarket_live", return_value=[]), \
                 patch.object(analyst, "_scrape_ipowatch_live", return_value=fallback_item):
                fb_res = analyst.fetch_live_ipos()
            self.assertEqual(fb_res[0]["name"], "Fallback IPO")

            # HTML Generator renders enriched #view-ipos table & accuracy cards
            out_file = Path(tmp) / "ipo_view_test.html"
            scan_data = {
                "timestamp": "2026-12-18 09:55:00",
                "indices": {"NIFTY 50": {"value": 25884.50, "change": 65.25, "percent": 0.25}},
                "macro_snapshot": {"macro": {}},
                "market_regime": {},
                "institutional_flow": {},
                "momentum_leaders": [],
                "hidden_gems": [],
                "factor_stocks": [],
                "fifty_two_week_stocks": [],
                "bullish_picks": [],
                "monitored_radar": [],
                "mutual_funds": [],
                "earnings_dividends": {},
                "win_rate_scorecard": {},
                "feed_health": {},
            }
            with patch("core.fifty_two_week_high_tracker.FiftyTwoWeekHighTracker.scan_52_week_highs", return_value=[]), \
                 patch("core.factor_screener.SmartFactorScreener.scan_factors", return_value=[]), \
                 patch("core.hidden_gems_screener.HiddenGemsScreener.scan_hidden_gems", return_value=[]):
                HTMLReportGenerator.generate(scan_data, ipos, [out_file])
            soup = BeautifulSoup(out_file.read_text(encoding="utf-8"), "html.parser")
            self.assertIsNotNone(soup.select_one("#iposTable"))
            self.assertIsNotNone(soup.select_one("#ipoAccuracyCard"))
            self.assertIsNotNone(soup.select_one("#ipoTermsCard"))
            hdr_texts = [th.get_text(" ", strip=True) for th in soup.select("#iposTable thead th")]
            self.assertEqual(len(hdr_texts), 8)
            for req in ["IPO Name & Sector", "Status", "Price Band", "Lot Size", "Issue Size", "Subscription", "GMP (%)", "AI Verdict"]:
                self.assertTrue(any(req in h for h in hdr_texts), f"Missing column {req} in {hdr_texts}")
            ipo_html_txt = soup.select_one("#view-ipos").get_text(" ", strip=True)
            self.assertIn("Anjali Labtech", ipo_html_txt)
            self.assertIn("₹14,553", ipo_html_txt)
            self.assertIn("+₹8,181", ipo_html_txt)
            self.assertIn("QIB: 2.50x", ipo_html_txt)


class TestGitSyncedPortfolio(unittest.TestCase):
    def test_portfolio_embeds_in_stock_data_and_publishes_to_git(self):
        from core.html_generator import HTMLReportGenerator
        import core.sync_server as ss
        from bs4 import BeautifulSoup

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pf_file = tmp_path / "portfolio_holdings.json"
            pf_holdings = [{"symbol": "CUPID", "qty": 25, "buyPrice": 410.0, "buyDate": "2026-11-10"}]
            pf_file.write_text(json.dumps(pf_holdings), encoding="utf-8")

            scan_file = tmp_path / "scan.json"
            scan_file.write_text(json.dumps({
                "timestamp": "2026-12-18 10:15:00",
                "indices": {"NIFTY 50": {"value": 25884.50, "change": 65.25, "percent": 0.25}},
                "macro_snapshot": {"macro": {}},
                "market_regime": {},
                "institutional_flow": {},
                "top_momentum_stocks": [],
                "fifty_two_week_high_stocks": [],
                "factor_screener_stocks": [],
                "hidden_gems": [],
                "monitored_radar": [],
                "mutual_funds": [],
                "top_bullish_stocks": [],
            }), encoding="utf-8")
            ipo_file = tmp_path / "ipos.json"
            ipo_file.write_text("[]", encoding="utf-8")

            out_standalone = tmp_path / "standalone_port.html"
            orig_pf = ss.PORTFOLIO_FILE
            orig_sched = dict(config.SCHEDULE_CONFIG)
            try:
                ss.PORTFOLIO_FILE = pf_file
                config.SCHEDULE_CONFIG["DAILY_SCAN_FILE"] = str(scan_file)
                with patch.object(ss, "_html_destinations", return_value=[out_standalone]), \
                     patch.object(ss, "push_to_github_pages", return_value=True) as mock_push, \
                     patch("core.fifty_two_week_high_tracker.FiftyTwoWeekHighTracker.scan_52_week_highs", return_value=[]), \
                     patch("core.factor_screener.SmartFactorScreener.scan_factors", return_value=[]), \
                     patch("core.hidden_gems_screener.HiddenGemsScreener.scan_hidden_gems", return_value=[]):
                    ok = ss.publish_portfolio_snapshot(push_now=True, wait=True)

                self.assertTrue(ok)
                mock_push.assert_called_once()
                self.assertTrue(mock_push.call_args.kwargs.get("force"))

                html_txt = out_standalone.read_text(encoding="utf-8")
                self.assertIn("const SYNCED_PORTFOLIO =", html_txt)
                self.assertIn('"symbol": "CUPID"', html_txt)
                self.assertIn("const SYNCED_PORTFOLIO_UPDATED =", html_txt)

                soup = BeautifulSoup(html_txt, "html.parser")
                self.assertIsNotNone(soup.select_one("#pushGitPortBtn"))
                self.assertIsNotNone(soup.select_one("#portGitSyncBadge"))
            finally:
                ss.PORTFOLIO_FILE = orig_pf
                config.SCHEDULE_CONFIG.clear()
                config.SCHEDULE_CONFIG.update(orig_sched)

        js_txt = (config.BASE_DIR / "web" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("SYNCED_PORTFOLIO", js_txt)
        self.assertIn("stock_ai_synced_portfolio_ver", js_txt)
        self.assertIn("pushPortfolioToGit", js_txt)
        self.assertIn("syncAllPortfolioQuotes(silent = false)", js_txt)
        self.assertIn("_autoPortfolioQuoteSyncedOnce", js_txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
