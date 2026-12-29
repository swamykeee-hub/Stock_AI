import time
import json
import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
import schedule
import config

IST = timezone(timedelta(hours=5, minutes=30))

def get_ist_now() -> datetime:
    """Returns current datetime in Indian Standard Time (IST)."""
    return datetime.now(timezone.utc).astimezone(IST)
from core.market_data import MarketDataManager
from core.bullish_scanner import BullishScanner
from core.momentum_screener import MomentumScreener
from core.fund_manager_radar import FundManagerRadar
from core.global_macro_news import GlobalMacroNewsAnalyst
from core.mutual_fund_analyst import MutualFundAnalyst
from core.ipo_analyst import IPOAnalyst
from core.html_generator import HTMLReportGenerator
from core.market_regime_analyst import MarketRegimeAnalyst
from core.institutional_flow_analyst import InstitutionalFlowAnalyst
from core.corporate_actions_calendar import CorporateActionsCalendar
from core.ai_performance_scorecard import AIPerformanceScorecard
from core.telegram_alert_bot import TelegramAlertBot
from core.market_movers_analyst import MarketMoversAnalyst
from core.news_sentiment_analyst import NewsSentimentAnalyst
from core.universe_manager import UniverseManager

class DailyAutomator:
    """Manages autonomous daily scans, IPO updates, momentum rankings, and market intelligence generation."""

    def __init__(self):
        self.market_data = MarketDataManager()
        self.scanner = BullishScanner()
        self.momentum_screener = MomentumScreener()
        self.fund_radar = FundManagerRadar()
        self.macro_news = GlobalMacroNewsAnalyst()
        self.mf_analyst = MutualFundAnalyst()
        self.ipo_analyst = IPOAnalyst()
        self.regime_analyst = MarketRegimeAnalyst()
        self.inst_analyst = InstitutionalFlowAnalyst()
        self.corp_calendar = CorporateActionsCalendar()
        self.scorecard = AIPerformanceScorecard()
        self.telegram_bot = TelegramAlertBot()
        self.movers_analyst = MarketMoversAnalyst()

    def run_daily_sync(self):
        """Executes full daily automation pipeline."""
        now_str = get_ist_now().strftime("%Y-%m-%d %H:%M:%S")
        date_stamp = get_ist_now().strftime("%Y-%m-%d")
        print(f"\n[{now_str}] Starting Autonomous Daily Stock AI Cycle...")

        # 0. Refresh clean NSE stock universe & official NSE Corporate Announcements
        try:
            u_count = len(UniverseManager().refresh_universe(force=False))
            ann_count = len(NewsSentimentAnalyst().fetch_exchange_announcements(force_refresh=True))
            print(f"  -> Universe & Filings synced: {u_count} NSE equities, {ann_count} exchange announcements.")
        except Exception as e:
            print(f"  -> Universe/Announcements notice: {e}")

        # 1. Benchmark Indices Update
        print("  -> Fetching Indian Benchmark Indices...")
        indices = self.market_data.get_benchmark_indices()

        # 2. Global Macro Snapshot
        print("  -> Fetching Global Macro & Commodities...")
        macro_snap = self.macro_news.get_global_markets_snapshot()

        # 2b. CIO Market Regime & Sector Rotation
        print("  -> Evaluating Market Regime & Sector Rotation...")
        market_regime = self.regime_analyst.evaluate_market_regime()

        # 3. Multi-Timeframe Momentum Ranking (Laurus Labs, etc.)
        print("  -> Screened Multi-Timeframe Super-Trend Stocks (3M, 6M, 1Y, 3Y)...")
        momentum_stocks = self.momentum_screener.scan_universe(force_refresh=True)

        # 4. Bullish & Multibagger Inflection Scanning (Two-Pass across Full 755+ NSE Universe)
        print("  -> Scanning NSE stocks for Laurus-Type Inflections & Stage-2 Compounders...")
        bullish_picks = self.scanner.scan_market(max_stocks=800, max_workers=6, pass2_limit=220)
        print(f"  -> Discovered {len(bullish_picks)} high-conviction multibagger / inflection candidates.")

        # 4b. Dedicated 5-Factor Value & Promoter Inflection Screener (Vol, Promoter, QoQ/YoY PAT, ROCE/ROE, Value)
        print("  -> Running Dedicated 5-Factor Value & Promoter Screener...")
        factor_stocks = []
        try:
            from core.factor_screener import SmartFactorScreener
            factor_stocks = SmartFactorScreener().scan_factors(max_candidates=280, force_refresh=True)
            print(f"  -> 5-Factor Screener surfaced {len(factor_stocks)} high-conviction candidates.")
        except Exception as e:
            print(f"  -> Factor Screener notice: {e}")

        # 4c. Small & Mid-Cap Hidden Gems Screener (Auto-updated on market movements & quality inflection)
        print("  -> Screening Small & Mid-Cap Hidden Gems...")
        hidden_gems = []
        try:
            from core.hidden_gems_screener import HiddenGemsScreener
            hidden_gems = HiddenGemsScreener().scan_hidden_gems(force_refresh=True)
            print(f"  -> Hidden Gems Screener identified {len(hidden_gems)} small/mid-cap gems.")
        except Exception as e:
            print(f"  -> Hidden Gems notice: {e}")

        # 4d. Advanced Growing Stocks & 3Q Earnings Accelerators Screener (Auto-updated on market movements)
        print("  -> Screening Advanced Growing Stocks & Earnings Accelerators...")
        advanced_growth_stocks = []
        try:
            from core.advanced_growth_screener import AdvancedGrowthScreener
            advanced_growth_stocks = AdvancedGrowthScreener().scan_advanced_growth(force_refresh=True)
            print(f"  -> Advanced Growth Screener identified {len(advanced_growth_stocks)} high-acceleration growth picks.")
        except Exception as e:
            print(f"  -> Advanced Growth notice: {e}")

        # 4e. Institutional Order Block, Liquidity Sweep & Volume Profile Terminal
        print("  -> Scanning Order Blocks, Liquidity Traps, Volume Profile & Institutional Deltas...")
        order_block_board = {}
        try:
            from core.order_block_analyst import OrderBlockAnalyst
            ob_full = OrderBlockAnalyst().build_market_board(force_refresh=True)
            order_block_board = {
                k: ob_full[k]
                for k in ("timestamp", "market_breadth", "sector_baskets", "market_xray_dots", "bullish_board", "bearish_board", "volume_surges_board")
                if k in ob_full
            }
            print(
                f"  -> OrderBlock Board: {len(order_block_board.get('bullish_board', []))} Bullish | "
                f"{len(order_block_board.get('bearish_board', []))} Bearish | "
                f"{len(order_block_board.get('volume_surges_board', []))} Volume Surges."
            )
        except Exception as e:
            print(f"  -> OrderBlock notice: {e}")

        # 5. AI Fund Manager Radar (Recalibrate CIO Conviction & Auto-Promote Top Discoveries)
        print("  -> Auto-Syncing AI Fund Manager Monitored Radar with Live Scanner Results...")
        try:
            self.fund_radar.sync_with_scanner_results(bullish_picks, max_promote=4)
        except Exception as e:
            print(f"  -> Radar auto-sync notice: {e}")
        monitored_radar = self.fund_radar.get_monitored_stocks(sync_live_prices=True)

        # 6. Mutual Fund Advisory Recommendations (Live AMFI NAVs & Real 1Y/3Y/5Y CAGR)
        print("  -> Syncing Institutional Mutual Fund Picks (Live AMFI NAVs)...")
        mutual_funds = self.mf_analyst.get_all_funds(force_refresh=True)

        # 7. Pre-compute Enriched Stock Profiles (TCS, INFY, etc. with Buy Entry Strategy)
        print("  -> Compiling Enriched Stock Profiles & Buy Entry Intelligence...")
        try:
            from core.stock_profile_manager import StockProfileManager
            profile_mgr = StockProfileManager()
            profile_mgr.build_all_benchmark_profiles()
        except Exception as e:
            print(f"  -> Profile build notice: {e}")

        # 8. Dynamic 52-Week High Breakouts & Deep Analysis (Fresh Daily Tracking)
        print("  -> Tracking & Analyzing Dynamic 52-Week High Breakout Leaders...")
        fifty_two_week_stocks = []
        try:
            from core.fifty_two_week_high_tracker import FiftyTwoWeekHighTracker
            tracker_52w = FiftyTwoWeekHighTracker()
            fifty_two_week_stocks = tracker_52w.scan_52_week_highs(force_refresh=True)
            print(f"  -> Discovered {len(fifty_two_week_stocks)} stocks at/near 52-Week High.")
        except Exception as e:
            print(f"  -> 52W High tracker note: {e}")

        # 9. IPO Updates
        print("  -> Syncing latest Indian IPOs and GMP trends...")
        ipo_data = self.ipo_analyst.fetch_live_ipos()
        print(f"  -> Tracked {len(ipo_data)} active/upcoming IPOs.")

        # 9b. Institutional Smart Money & Nifty PCR Derivatives
        print("  -> Syncing FII/DII Institutional Flows & Nifty PCR...")
        try:
            inst_flow = self.inst_analyst.get_institutional_flow(force_refresh=True)
            print(f"  -> Smart Money: PCR {inst_flow.get('derivatives', {}).get('pcr')} | {inst_flow.get('sentiment_badge')}")
        except Exception as e:
            print(f"  -> Inst Flow notice: {e}")
            inst_flow = {}

        # 9c. Corporate Actions & Earnings Calendar
        print("  -> Syncing Corporate Actions, Dividends & Earnings Calendar...")
        try:
            corp_actions = self.corp_calendar.get_calendar_events(force_refresh=True)
            print(f"  -> Found {len(corp_actions.get('dividends', []))} dividends & {len(corp_actions.get('earnings', []))} earnings dates.")
        except Exception as e:
            print(f"  -> Corp Actions notice: {e}")
            corp_actions = {}

        # 9d. AI Recommendation Performance Scorecard (Record New + Live Forward Audit)
        print("  -> Updating AI Win-Rate & Forward-Tested Scorecard...")
        try:
            nifty_val = indices.get("NIFTY 50", {}).get("value")
            added_cnt = self.scorecard.record_new_signals(
                bullish_picks,
                radar_stocks=monitored_radar,
                nifty_close=nifty_val,
                hidden_gems=hidden_gems,
                factor_stocks=factor_stocks,
                advanced_growth=advanced_growth_stocks,
            )
            scorecard_data = self.scorecard.refresh_outcomes(market_data=self.market_data, nifty_close=nifty_val)
            print(f"  -> AI Scorecard: +{added_cnt} new signals | Win-Rate: {scorecard_data.get('win_rate_pct')}% (Profit Factor: {scorecard_data.get('profit_factor')})")
        except Exception as e:
            print(f"  -> Scorecard notice: {e}")
            scorecard_data = {}

        # 9e. Market Movers: Real-Time NSE Top Gainers & Losers
        print("  -> Syncing Real-Time NSE Top Gainers & Losers...")
        try:
            movers_data = self.movers_analyst.get_market_movers(force_refresh=True)
            print(f"  -> Market Movers: {len(movers_data.get('top_gainers', []))} gainers & {len(movers_data.get('top_losers', []))} losers.")
        except Exception as e:
            print(f"  -> Movers notice: {e}")
            movers_data = {}

        # 10. Save Structured Scan Output
        scan_payload = {
            "timestamp": now_str,
            "indices": indices,
            "macro_snapshot": macro_snap,
            "market_regime": market_regime,
            "top_momentum_stocks": momentum_stocks[:100],
            "fifty_two_week_high_stocks": fifty_two_week_stocks,
            "top_bullish_stocks": bullish_picks,
            "factor_screener_stocks": factor_stocks,
            "hidden_gems": hidden_gems,
            "advanced_growth_stocks": advanced_growth_stocks,
            "order_block_board": order_block_board,
            "monitored_radar": monitored_radar,
            "mutual_funds": mutual_funds,
            "institutional_flow": inst_flow,
            "corporate_actions": corp_actions,
            "performance_scorecard": scorecard_data,
            "market_movers": movers_data,
            "total_screened": max(len(self.scanner.load_stock_universe()), len(momentum_stocks)),
            "disclaimer": config.DISCLAIMER
        }

        try:
            from core.feed_health import collect_feed_health
            scan_payload["feed_health"] = collect_feed_health(scan_payload)
        except Exception:
            pass

        with open(config.SCHEDULE_CONFIG["DAILY_SCAN_FILE"], "w", encoding="utf-8") as f:
            json.dump(scan_payload, f, indent=2)

        # 11. Generate Markdown Daily Briefing Report
        report_file = config.REPORTS_DIR / f"daily_briefing_{date_stamp}.md"
        self._generate_briefing_markdown(report_file, now_str, indices, macro_snap, momentum_stocks, bullish_picks, monitored_radar, mutual_funds, ipo_data)

        # 12. Generate Standalone Interactive HTML Dashboards
        html_destinations = [
            config.BASE_DIR / "dashboard.html",
            config.BASE_DIR / "index.html",
            config.DESKTOP_REPORT_PATH
        ]
        HTMLReportGenerator.generate(scan_payload, ipo_data, html_destinations)
        print(f"  -> Generated standalone HTML report at {html_destinations[0]} and Desktop.")

        # 13. Dispatch Automated Telegram Alerts (Pre-Market / Evening Wrap + Portfolio Catalyst Digest)
        try:
            current_hour = get_ist_now().hour
            if current_hour < 12:
                self.telegram_bot.send_pre_market_pulse(indices, macro_snap, market_regime, fifty_two_week_stocks, ipo_data, inst_flow)
            else:
                self.telegram_bot.send_evening_wrap(indices, momentum_stocks, bullish_picks)

            if self.telegram_bot.enabled:
                from core.sync_server import _load_portfolio_file
                from core.portfolio_health_auditor import PortfolioHealthAuditor
                held = _load_portfolio_file()
                port_audit = PortfolioHealthAuditor().audit_entire_portfolio(held) if held else None
                self.telegram_bot.send_portfolio_catalyst_alerts(
                    portfolio_audit=port_audit,
                    corporate_actions=corp_actions,
                    radar_stocks=monitored_radar,
                    bullish_picks=bullish_picks,
                )
        except Exception as e:
            print(f"  -> Telegram dispatch notice: {e}")

        # 14. Auto-push updated web application cleanly via serialized Pages publisher
        try:
            from core.sync_server import push_to_github_pages
            push_to_github_pages(commit_msg=f"chore(auto-update): market scan {now_str}", force=True)
        except Exception as e:
            print(f"  -> GitHub Pages auto-publish notice: {e}")

        print(f"[{get_ist_now().strftime('%H:%M:%S')}] Daily AI Cycle Completed Successfully!")
        print(f"Report saved to: {report_file}\n")
        return scan_payload

    def _generate_briefing_markdown(self, filepath: Path, timestamp: str, indices: dict, macro_snap: dict, momentum_stocks: list, bullish_picks: list, monitored_radar: list, mutual_funds: list, ipos: list):
        """Generates executive markdown summary of the daily scan."""
        lines = [
            f"# Daily Indian Market AI Intelligence Briefing",
            f"**Generated:** {timestamp} | **Powered by Stock AI Agent (CIO Intelligence)**\n",
            "---",
            "## 1. Domestic & Global Market Overview",
            "### Domestic Indices",
            "| Index | Value | Change (%) |",
            "| :--- | :--- | :--- |"
        ]
        for idx_name, data in indices.items():
            lines.append(f"| **{idx_name}** | {data['value']} | {data['percent']:+.2f}% |")

        lines.append("\n### Global Macro & Commodities")
        lines.append("| Commodity / Index | Price | Change (%) |")
        lines.append("| :--- | :--- | :--- |")
        for m_name, m_data in macro_snap.get("macro", {}).items():
            lines.append(f"| **{m_name}** | {m_data['price']} | {m_data['change_pct']:+.2f}% |")

        lines.append("\n## 2. Multi-Timeframe Super-Trend & Momentum Leaders (3M / 1Y / 3Y)")
        lines.append("| Symbol | CMP (₹) | 3M Return | 6M Return | 1Y Return | 3Y Return | Trend Status |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for s in momentum_stocks[:10]:
            lines.append(f"| **{s['symbol']}** | ₹{s['cmp']} | +{s['ret_3m']}% | +{s['ret_6m']}% | +{s['ret_1y']}% | +{s['ret_3y']}% | {s['trend_status']} |")

        lines.append("\n## 3. Agentic AI Monitored Radar (Future Setups)")
        lines.append("| Symbol | Setup Type | Status | CMP (₹) | Target (3M) | Target (1Y) | Stop Loss |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in monitored_radar:
            lines.append(f"| **{r['symbol']}** | {r['setup_type']} | {r['monitoring_status']} | ₹{r.get('cmp', r['entry_trigger'])} | ₹{r['target_3m']} | ₹{r['target_1y']} | ₹{r['stop_loss']} |")

        lines.append("\n## 4. Top Bullish Stock Picks (360° Verified)")
        if not bullish_picks:
            lines.append("*No stocks met the strict 360-degree bullish confluence criteria today. Capital preservation active.*")
        else:
            lines.append("| Symbol | CMP (₹) | Conviction | RSI | Target 1 (₹) | Stop Loss (₹) | R:R |")
            lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
            for pick in bullish_picks[:8]:
                lines.append(f"| **{pick['symbol']}** | ₹{pick['cmp']} | {pick['conviction_score']}/10 | {pick['rsi']} | ₹{pick['target_1']} | ₹{pick['stop_loss']} | {pick['risk_reward']} |")

        lines.append("\n## 5. Curated Mutual Fund Recommendations & Rationale")
        lines.append("| Fund Name | Category | 1Y Return | 3Y CAGR | 5Y CAGR | Sharpe | Key Rationale |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for f in mutual_funds[:5]:
            lines.append(f"| **{f['name']}** | {f['category']} | +{f['return_1y']}% | +{f['return_3y_cagr']}% | +{f['return_5y_cagr']}% | {f['sharpe_ratio']} | {f['cio_rationale'][:90]}... |")

        lines.append("\n## 6. Indian IPO Updates & GMP")
        lines.append("| IPO Name | Status | Price Band | GMP (%) | Verdict |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for ipo in ipos:
            lines.append(f"| **{ipo['name']}** | {ipo['status']} | {ipo['price_band']} | +{ipo.get('gmp_pct', 0)}% | {ipo['verdict']} |")

        lines.append(f"\n---\n*{config.DISCLAIMER}*")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

def main():
    parser = argparse.ArgumentParser(description="Stock AI Daily Automation Daemon")
    parser.add_argument("--run-now", action="store_true", help="Run the daily scan immediately and exit")
    parser.add_argument("--daemon", action="store_true", help="Run indefinitely and trigger at scheduled market times")
    args = parser.parse_args()

    automator = DailyAutomator()

    if args.run_now or not args.daemon:
        automator.run_daily_sync()

    if args.daemon:
        print(f"Stock AI Scheduler active. Running daily in morning at {config.SCHEDULE_CONFIG['MORNING_TIME']} and evening at {config.SCHEDULE_CONFIG['EVENING_TIME']} (6:00 PM)...")
        schedule.every().day.at(config.SCHEDULE_CONFIG["MORNING_TIME"]).do(automator.run_daily_sync)
        schedule.every().day.at(config.SCHEDULE_CONFIG["EVENING_TIME"]).do(automator.run_daily_sync)

        while True:
            schedule.run_pending()
            time.sleep(30)

if __name__ == "__main__":
    main()
