        function switchView(viewName, btn) {
            document.querySelectorAll('.view-panel').forEach(el => el.style.display = 'none');
            document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
            const target = document.getElementById('view-' + viewName);
            if (target) target.style.display = 'block';
            if (btn) btn.classList.add('active');
            const obPanel = document.getElementById('view-order_block');
            if (obPanel) obPanel.classList.toggle('ob-paused', viewName !== 'order_block');
            if (viewName === 'order_block' && typeof initOrderBlockTerminal === 'function') {
                initOrderBlockTerminal();
            }
            if (viewName === 'advanced_growth' && typeof initAdvancedGrowthPanel === 'function') {
                initAdvancedGrowthPanel();
            }
            if (viewName === 'portfolio') {
                renderPortfolio();
                if (isDaemonOnline) {
                    syncAllPortfolioQuotes(true);
                }
            }
        }

        function selectMover(sym) {
            const input = document.getElementById('searchInput');
            if (input) input.value = '';
            const unlistedBox = document.getElementById('unlistedStockBox');
            if (unlistedBox) unlistedBox.style.display = 'none';
            document.querySelectorAll('.stock-row').forEach(function(r) {
                r.style.display = '';
            });
            const btn = document.getElementById('tabBtnMovers');
            switchView('movers', btn);
            const target = document.getElementById('view-movers');
            if (target) {
                target.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
            setTimeout(function() {
                document.querySelectorAll('.mover-row').forEach(function(r) {
                    if (r.getAttribute('data-symbol') === sym) {
                        r.scrollIntoView({ behavior: 'smooth', block: 'center' });
                        r.style.transition = 'all 0.3s ease';
                        r.style.background = 'rgba(56, 189, 248, 0.35)';
                        r.style.outline = '3px solid #38bdf8';
                        r.style.borderRadius = '4px';
                        setTimeout(function() {
                            r.style.transition = 'all 1.5s ease-out';
                            r.style.background = '';
                            r.style.outline = '';
                        }, 4000);
                    }
                });
            }, 150);
        }

        function quickSearch(sym) {
            const input = document.getElementById('searchInput');
            if (input) input.value = sym;
            filterStocks();
        }

        function populateSectorFilter() {
            const select = document.getElementById('sectorFilter');
            if (!select) return;
            const sectors = new Set();
            document.querySelectorAll('.stock-row').forEach(r => {
                const s = r.getAttribute('data-sector');
                if (s && s.trim()) sectors.add(s.trim());
            });
            const current = select.value;
            const sorted = Array.from(sectors).sort();
            let opts = '<option value="">All Sectors (' + sorted.length + ')</option>';
            sorted.forEach(sec => {
                opts += `<option value="${sec}">${sec}</option>`;
            });
            select.innerHTML = opts;
            if (current) select.value = current;
        }

        let activeFactorMinMatches = 0;

        function applyFactorPreset(preset) {
            const ids = ['fltVolUp', 'fltPromUp', 'fltSmartMoneyUp', 'fltPatHigh', 'fltEffUp', 'fltLowVal'];
            ids.forEach(id => {
                const el = document.getElementById(id);
                if (el) el.checked = false;
            });
            activeFactorMinMatches = 0;

            if (preset === 'multi3') {
                activeFactorMinMatches = 3;
            } else if (preset === 'prom_pat') {
                const e1 = document.getElementById('fltPromUp');
                const e2 = document.getElementById('fltPatHigh');
                if (e1) e1.checked = true;
                if (e2) e2.checked = true;
            } else if (preset === 'val_eff') {
                const e1 = document.getElementById('fltLowVal');
                const e2 = document.getElementById('fltEffUp');
                if (e1) e1.checked = true;
                if (e2) e2.checked = true;
            } else if (preset === 'vol_pat') {
                const e1 = document.getElementById('fltVolUp');
                const e2 = document.getElementById('fltPatHigh');
                if (e1) e1.checked = true;
                if (e2) e2.checked = true;
            }
            filterFactorScreener();
        }

        function filterFactorScreener() {
            const query = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
            const sectorVal = (document.getElementById('sectorFilter')?.value || '').toLowerCase().trim();
            const reqVol = !!document.getElementById('fltVolUp')?.checked;
            const reqProm = !!document.getElementById('fltPromUp')?.checked;
            const reqSm = !!document.getElementById('fltSmartMoneyUp')?.checked;
            const reqPat = !!document.getElementById('fltPatHigh')?.checked;
            const reqEff = !!document.getElementById('fltEffUp')?.checked;
            const reqVal = !!document.getElementById('fltLowVal')?.checked;

            let shown = 0;
            document.querySelectorAll('.factor-row').forEach(row => {
                const sym = (row.getAttribute('data-symbol') || '').toLowerCase();
                const name = (row.getAttribute('data-name') || '').toLowerCase();
                const sector = (row.getAttribute('data-sector') || '').toLowerCase();
                const matchQuery = !query || sym.includes(query) || name.includes(query) || sector.includes(query);
                const matchSector = !sectorVal || sector === sectorVal || sector.includes(sectorVal);

                const okVol = !reqVol || row.getAttribute('data-vol') === '1';
                const okProm = !reqProm || row.getAttribute('data-prom') === '1';
                const okSm = !reqSm || row.getAttribute('data-sm') === '1';
                const okPat = !reqPat || row.getAttribute('data-pat') === '1';
                const okEff = !reqEff || row.getAttribute('data-eff') === '1';
                const okVal = !reqVal || row.getAttribute('data-val') === '1';
                const matches = parseInt(row.getAttribute('data-matches') || '0', 10);
                const okMin = matches >= activeFactorMinMatches;

                if (matchQuery && matchSector && okVol && okProm && okSm && okPat && okEff && okVal && okMin) {
                    row.style.display = '';
                    shown++;
                } else {
                    row.style.display = 'none';
                }
            });
            const badge = document.getElementById('factorMatchCountBadge');
            if (badge) badge.innerText = 'Showing ' + shown + ' Stocks';
        }

        let activeHiddenGemFilter = 'all';

        function applyHiddenGemFilter(preset) {
            activeHiddenGemFilter = preset || 'all';
            filterHiddenGems();
        }

        function filterHiddenGems() {
            const query = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
            const sectorVal = (document.getElementById('sectorFilter')?.value || '').toLowerCase().trim();

            let shown = 0;
            document.querySelectorAll('.gem-row').forEach(row => {
                const sym = (row.getAttribute('data-symbol') || '').toLowerCase();
                const name = (row.getAttribute('data-name') || '').toLowerCase();
                const sector = (row.getAttribute('data-sector') || '').toLowerCase();
                const cap = (row.getAttribute('data-cap') || '').toLowerCase();
                const status = (row.getAttribute('data-status') || '').toLowerCase();

                const matchQuery = !query || sym.includes(query) || name.includes(query) || sector.includes(query);
                const matchSector = !sectorVal || sector === sectorVal || sector.includes(sectorVal);

                let matchPreset = true;
                if (activeHiddenGemFilter === 'small' || activeHiddenGemFilter === 'mid') {
                    matchPreset = cap === activeHiddenGemFilter;
                } else if (activeHiddenGemFilter !== 'all') {
                    matchPreset = status === activeHiddenGemFilter;
                }

                if (matchQuery && matchSector && matchPreset) {
                    row.style.display = '';
                    shown++;
                } else {
                    row.style.display = 'none';
                }
            });
            const badge = document.getElementById('hiddenGemsCountBadge');
            if (badge) badge.innerText = 'Showing ' + shown + ' Gems';
            return shown;
        }

        let activeAdvancedGrowthFilter = 'all';

        function applyAdvancedGrowthFilter(preset) {
            activeAdvancedGrowthFilter = preset || 'all';
            filterAdvancedGrowth();
        }

        function filterAdvancedGrowth() {
            const query = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
            const sectorVal = (document.getElementById('sectorFilter')?.value || '').toLowerCase().trim();

            let shown = 0;
            document.querySelectorAll('.growth-row').forEach(row => {
                const sym = (row.getAttribute('data-symbol') || '').toLowerCase();
                const name = (row.getAttribute('data-name') || '').toLowerCase();
                const sector = (row.getAttribute('data-sector') || '').toLowerCase();
                const arch = (row.getAttribute('data-archetype') || '').toLowerCase();
                const status = (row.getAttribute('data-status') || '').toLowerCase();
                const cap = (row.getAttribute('data-cap') || '').toLowerCase();
                const verdict = (row.getAttribute('data-verdict') || '').toLowerCase();
                const volInc = parseFloat(row.getAttribute('data-volinc') || '0');
                const isPocket = row.getAttribute('data-pocket') === '1';

                const matchQuery = !query || sym.includes(query) || name.includes(query) || sector.includes(query);
                const matchSector = !sectorVal || sector === sectorVal || sector.includes(sectorVal);

                let matchPreset = true;
                if (activeAdvancedGrowthFilter === 'strong_buy') {
                    matchPreset = verdict === 'strong_buy' || verdict === 'accumulate';
                } else if (activeAdvancedGrowthFilter === 'vol_surge') {
                    matchPreset = volInc >= 15 || isPocket;
                } else if (activeAdvancedGrowthFilter === 'pocket_pivot') {
                    matchPreset = isPocket;
                } else if (activeAdvancedGrowthFilter === 'breakout' || activeAdvancedGrowthFilter === 'pullback') {
                    matchPreset = status === activeAdvancedGrowthFilter;
                } else if (activeAdvancedGrowthFilter === 'small_mid') {
                    matchPreset = cap === 'small_mid';
                } else if (activeAdvancedGrowthFilter !== 'all') {
                    matchPreset = arch === activeAdvancedGrowthFilter;
                }

                if (matchQuery && matchSector && matchPreset) {
                    row.style.display = '';
                    shown++;
                } else {
                    row.style.display = 'none';
                }
            });
            const badge = document.getElementById('advancedGrowthCountBadge');
            if (badge) badge.innerText = 'Showing ' + shown + ' Growth Picks';
            return shown;
        }

        let activeIpoFilter = 'all';

        function applyIpoFilter(preset, btn) {
            activeIpoFilter = preset || 'all';
            document.querySelectorAll('.ipo-filter-btn').forEach(b => b.classList.remove('active'));
            if (btn) btn.classList.add('active');
            filterIpos();
        }

        function filterIpos() {
            const query = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
            let shown = 0;
            document.querySelectorAll('.ipo-row').forEach(row => {
                const name = (row.getAttribute('data-name') || '').toLowerCase();
                const cat = (row.getAttribute('data-category') || '').toLowerCase();
                const st = (row.getAttribute('data-status') || '').toLowerCase();
                const info = (row.getAttribute('data-info') || '').toLowerCase();

                const matchQuery = !query || name.includes(query) || info.includes(query);
                let matchPreset = true;
                if (activeIpoFilter === 'mainboard' || activeIpoFilter === 'sme') {
                    matchPreset = cat === activeIpoFilter;
                } else if (activeIpoFilter !== 'all') {
                    matchPreset = st.includes(activeIpoFilter);
                }

                if (matchQuery && matchPreset) {
                    row.style.display = '';
                    shown++;
                } else {
                    row.style.display = 'none';
                }
            });
            const badge = document.getElementById('iposCountBadge');
            if (badge) badge.innerText = 'Showing ' + shown + ' IPOs';
            return shown;
        }

        function filterStocks() {
            const query = (document.getElementById('searchInput')?.value || '').toLowerCase().trim();
            const sectorVal = (document.getElementById('sectorFilter')?.value || '').toLowerCase().trim();
            const unlistedBox = document.getElementById('unlistedStockBox');
            
            let matchedRowCount = 0;

            // Filter table rows (skip factor-row, gem-row, growth-row, and ipo-row here and handle via dedicated filters)
            document.querySelectorAll('.stock-row:not(.factor-row):not(.gem-row):not(.growth-row):not(.ipo-row)').forEach(row => {
                const sym = (row.getAttribute('data-symbol') || '').toLowerCase();
                const name = (row.getAttribute('data-name') || '').toLowerCase();
                const sector = (row.getAttribute('data-sector') || '').toLowerCase();

                const matchQuery = !query || sym.includes(query) || name.includes(query) || sector.includes(query);
                const matchSector = !sectorVal || sector === sectorVal || sector.includes(sectorVal);

                if (matchQuery && matchSector) {
                    row.style.display = '';
                    matchedRowCount++;
                } else {
                    row.style.display = 'none';
                }
            });
            filterFactorScreener();
            matchedRowCount += filterHiddenGems();
            matchedRowCount += filterAdvancedGrowth();
            filterIpos();

            // Filter cards
            document.querySelectorAll('.stock-card').forEach(card => {
                const sym = (card.getAttribute('data-symbol') || '').toLowerCase();
                const name = (card.getAttribute('data-name') || '').toLowerCase();
                const sector = (card.getAttribute('data-sector') || '').toLowerCase();

                const matchQuery = !query || sym.includes(query) || name.includes(query) || sector.includes(query);
                const matchSector = !sectorVal || sector === sectorVal || sector.includes(sectorVal);

                if (matchQuery && matchSector) {
                    card.style.display = '';
                } else {
                    card.style.display = 'none';
                }
            });

            // If searched stock is NOT in today's active table/cards, search backend NSE database!
            const backendMatches = NSE_DATABASE.filter(s => 
                (s.symbol && s.symbol.toLowerCase() === query) ||
                (s.symbol && s.symbol.toLowerCase().includes(query)) ||
                (s.name && s.name.toLowerCase().includes(query))
            );

            if (matchedRowCount === 0 && backendMatches.length > 0) {
                const top = backendMatches[0];
                unlistedBox.style.display = 'block';
                const prof = ENRICHED_PROFILES[top.symbol];

                if (prof) {
                    const chgColor = prof.change >= 0 ? '#10b981' : '#ef4444';
                    const chgSign = prof.change >= 0 ? '+' : '';
                    unlistedBox.innerHTML = `
                    <div class="rich-stock-profile-card">
                        <!-- Top Bar with Symbol, Status Badge and Real-Time CMP -->
                        <div class="card-top-bar">
                            <div class="card-top-title">
                                <h2><span>🔍 ${prof.symbol}</span> <span style="font-size:15px; color:#94a3b8; font-weight:normal;">— ${prof.name}</span></h2>
                                <p>Sector: <b>${prof.sector}</b> &bull; Database: <b>Verified in NSE 500 Backend Server Data</b></p>
                            </div>
                            <div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
                                <span style="background:${prof.badge_bg}; color:#fff; padding:6px 14px; border-radius:20px; font-size:12px; font-weight:700;">
                                    ${prof.status_badge}
                                </span>
                                <div class="cmp-badge">
                                    <span class="cmp-val">₹${prof.cmp.toLocaleString('en-IN', {minimumFractionDigits: 2})}</span>
                                    <span class="cmp-chg" style="color: ${chgColor};">${chgSign}${prof.change} (${chgSign}${prof.change_pct}%)</span>
                                </div>
                            </div>
                        </div>

                        <!-- 4-Box Key Metrics Ribbon (Technicals + Fundamentals) -->
                        <div class="metrics-ribbon">
                            <div class="m-card">
                                <small>52-Week Range</small>
                                <b>₹${prof.l52.toLocaleString('en-IN')} — ₹${prof.h52.toLocaleString('en-IN')}</b>
                                <span style="font-size:11px; color:#94a3b8;">${prof.dist_52w}% below 52W High</span>
                            </div>
                            <div class="m-card">
                                <small>Technical Momentum</small>
                                <b>RSI (14): ${prof.rsi}</b>
                                <span style="font-size:11px; color:#38bdf8;">1Y Return: ${prof.ret_1y}%</span>
                            </div>
                            <div class="m-card">
                                <small>Valuation &amp; Leverage</small>
                                <b>P/E: ${prof.pe}x | D/E: ${prof.debt_to_equity || 'N/A'}x</b>
                                <span style="font-size:11px; color:#94a3b8;">MCap: ₹${prof.market_cap_cr} Cr &bull; PEG: ${prof.peg || 'N/A'}</span>
                            </div>
                            <div class="m-card">
                                <small>Quality &amp; Inflection</small>
                                <b>ROCE: ${prof.roce}% | LT Score: ⭐ ${prof.long_term_score || prof.fund_score || '—'}/10</b>
                                <span style="font-size:11px; color:#10b981;">OPM: ${prof.opm_latest || 'N/A'} | Qtr PAT YoY: ${prof.qtr_pat_yoy_pct != null ? prof.qtr_pat_yoy_pct + '%' : 'N/A'}</span>
                            </div>
                        </div>

                        <!-- Technical Moving Averages & Institutional Flow Bar -->
                        <div class="tech-bar">
                            <span><b>20 EMA:</b> ₹${prof.ema_20}</span>
                            <span><b>50 EMA:</b> ₹${prof.ema_50}</span>
                            <span><b>200 EMA:</b> ₹${prof.ema_200}</span>
                            <span><b>FII+DII 4Q Flow:</b> ${prof.fii_dii_delta_pct != null ? (prof.fii_dii_delta_pct >= 0 ? '+' : '') + prof.fii_dii_delta_pct + '%' : 'N/A'}</span>
                            <span style="color:#38bdf8;"><b>Structure:</b> ${prof.trend_posture}</span>
                        </div>

                        <!-- Actionable Buy Entry Setup Grid -->
                        <div class="buy-setup-grid">
                            <div class="setup-box buy">
                                <small>Suggested Buy Entry Range</small>
                                <b>${prof.suggested_entry}</b>
                            </div>
                            <div class="setup-box tgt">
                                <small>Target 1 (Resistance)</small>
                                <b>₹${prof.target_1}</b>
                            </div>
                            <div class="setup-box tgt2">
                                <small>Target 2 (Swing Breakout)</small>
                                <b>₹${prof.target_2}</b>
                            </div>
                            <div class="setup-box sl">
                                <small>Strict Stop Loss</small>
                                <b>₹${prof.stop_loss}</b>
                            </div>
                            <div class="setup-box rr">
                                <small>Risk : Reward</small>
                                <b>${prof.risk_reward}</b>
                            </div>
                        </div>

                        <!-- Senior Fund Manager Buy Entry Rationale & Strategy -->
                        <div class="strategy-explanation-box">
                            <h4>🏛️ Senior Fund Manager Buy Entry Rationale &amp; Strategy:</h4>
                            <div>${prof.buy_entry_strategy}</div>
                            <div style="margin-top:10px; font-size:12px; color:#38bdf8;">
                                💡 <b>Live Candlestick Deep Dive:</b> Launch the Streamlit dashboard (<code>Launch_Stock_AI.bat</code>) and select <b>360° Stock Deep Dive</b> to inspect real-time interactive charts and order-book depth for <b>${prof.symbol}</b>.
                            </div>
                        </div>
                    </div>
                    `;
                } else {
                    unlistedBox.innerHTML = `
                    <div style="background: #1e1b4b; border: 1px solid #6366f1; border-left: 5px solid #818cf8; padding: 18px; border-radius: 10px;">
                        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                            <div>
                                <h3 style="margin: 0; color: #fff; display: flex; align-items: center; gap: 10px;">
                                    <span>🔍 ${top.symbol}</span>
                                    <span style="font-size: 14px; color: #94a3b8; font-weight: normal;">— ${top.name}</span>
                                </h3>
                                <div style="font-size: 12px; color: #a5b4fc; margin-top: 4px;">Sector: <b>${top.sector}</b> &bull; Database: <b>Verified in NSE 500 Backend Server Data</b></div>
                            </div>
                            <span style="background: #3730a3; color: #e0e7ff; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: 700;">
                                ⏸️ Consolidation / Neutral Base
                            </span>
                        </div>
                        <hr style="border-color: #312e81; margin: 12px 0;"/>
                        <p style="margin: 0 0 10px 0; font-size: 13px; color: #cbd5e1;">
                            ${top.symbol} is verified in the backend NSE 500 database. To inspect its real-time CMP, candlestick chart, and financial metrics, launch the Streamlit app.
                        </p>
                    </div>
                    `;
                }
            } else if (matchedRowCount > 0) {
                unlistedBox.style.display = 'none';
            } else {
                unlistedBox.style.display = 'block';
                unlistedBox.innerHTML = `
                <div style="background: #1e293b; border: 1px solid #334155; padding: 16px; border-radius: 8px; text-align: center; color: #94a3b8;">
                    No stock matching "<b>${query}</b>" found in active leaderboard or NSE 500 database. Try searching <b>TCS, LAURUSLABS, DIXON, INFY, TRENT</b>.
                </div>
                `;
            }
        }

        // --- Theme Toggle (Dark / Light Mode) ---
        function applyTheme(theme) {
            document.documentElement.setAttribute('data-theme', theme);
            const btn = document.getElementById('themeToggleBtn');
            const icon = document.getElementById('themeToggleIcon');
            const text = document.getElementById('themeToggleText');
            if (theme === 'light') {
                if (icon) icon.innerText = '☀️';
                if (text) text.innerText = 'Light Mode';
                if (btn) btn.title = 'Current: Light Mode. Click to switch to Dark Mode.';
            } else {
                if (icon) icon.innerText = '🌙';
                if (text) text.innerText = 'Dark Mode';
                if (btn) btn.title = 'Current: Dark Mode. Click to switch to Light Mode.';
            }
            try {
                localStorage.setItem('stock_ai_theme', theme);
            } catch (e) {}
        }

        function toggleTheme() {
            const current = document.documentElement.getAttribute('data-theme') || 'dark';
            const next = current === 'dark' ? 'light' : 'dark';
            applyTheme(next);
        }

        // --- Live Refresh & Sync Daemon Health ---
        let autoReadEnabled = true;
        let autoReadTimer = null;
        let isDaemonOnline = false;

        async function checkDaemonStatus(showAlertOnOffline = false) {
            const pill = document.getElementById('daemonStatusPill');
            const label = document.getElementById('daemonStatusText');
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 2000);
                const res = await fetch('http://127.0.0.1:5005/api/status', { signal: controller.signal });
                clearTimeout(timeoutId);

                if (res.ok) {
                    isDaemonOnline = true;
                    if (pill) {
                        pill.className = 'daemon-status-pill online';
                        pill.title = 'Live Sync Daemon is online (Port 5005). Streaming real-time NSE data.';
                    }
                    if (label) label.innerText = 'Live Sync: Online';
                    return true;
                }
            } catch (e) {
                // daemon unreachable
            }

            isDaemonOnline = false;
            if (pill) {
                pill.className = 'daemon-status-pill offline';
                pill.title = 'Live Sync Daemon is offline. Click for start instructions.';
            }
            if (label) label.innerText = 'Live Sync: Offline';

            if (showAlertOnOffline) {
                showDaemonHelpModal();
            }
            return false;
        }

        function showDaemonHelpModal() {
            showSyncToast(`
                <div style="font-weight:700; color:#f87171; font-size:14px; margin-bottom:6px;">⚠️ Live Sync Daemon is Offline</div>
                <div style="font-size:12px; line-height:1.5; color:#cbd5e1;">
                    The local sync daemon (Port 5005) is not running.<br/>
                    To stream real-time CMP quotes and auto-refresh:<br/>
                    <b>1.</b> Double-click <b>start_sync_daemon.bat</b> on Desktop or in <code>D:\STOCK_AI</code><br/>
                    <b>2.</b> Or run <b>Launch_Stock_AI.bat</b> to start both Streamlit & the Live Sync Daemon.<br/>
                </div>
            `, 8000);
        }

        function toggleAutoRead() {
            autoReadEnabled = !autoReadEnabled;
            const pill = document.getElementById('autoReadPill');
            const label = document.getElementById('autoReadLabel');
            if (autoReadEnabled) {
                pill.classList.add('active');
                label.innerText = 'Auto-Read: ON (3m)';
                showSyncToast('🟢 <b>Auto-Read Active:</b> Background quotes will auto-sync every 3 minutes.');
                startAutoReadTimer();
            } else {
                pill.classList.remove('active');
                label.innerText = 'Auto-Read: OFF';
                showSyncToast('⚪ <b>Auto-Read Paused:</b> Manual refresh mode active.');
                if (autoReadTimer) clearInterval(autoReadTimer);
            }
        }

        function showSyncToast(msg, duration = 4500) {
            let toast = document.getElementById('syncToast');
            if (!toast) {
                toast = document.createElement('div');
                toast.id = 'syncToast';
                toast.className = 'sync-toast';
                document.body.appendChild(toast);
            }
            toast.innerHTML = msg;
            toast.style.display = 'block';
            setTimeout(() => { toast.style.display = 'none'; }, duration);
        }

        async function triggerLiveRefresh(isAuto = false) {
            const btn = document.getElementById('refreshBtn');
            const icon = btn.querySelector('.refresh-icon');
            const btnText = document.getElementById('refreshBtnText');

            icon.classList.add('spinning');
            btnText.innerText = 'Syncing Live Feeds...';
            btn.disabled = true;

            const isOnlineHosted = window.location.hostname.includes('github.io') || (window.location.protocol.startsWith('http') && !window.location.hostname.includes('127.0.0.1') && !window.location.hostname.includes('localhost'));
            const pushFlag = isAuto ? 'false' : 'true';

            try {
                showSyncToast('⏳ <b>Syncing Live Feeds:</b> Querying real-time market quotes...');
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 95000);

                let localSuccess = false;
                try {
                    const response = await fetch(`http://127.0.0.1:5005/api/refresh?mode=quick&push=${pushFlag}`, {
                        method: 'GET',
                        headers: { 'Accept': 'application/json' },
                        signal: controller.signal
                    });
                    clearTimeout(timeoutId);

                    if (response.ok) {
                        localSuccess = true;
                        const data = await response.json();
                        showSyncToast(isAuto ? '✅ <b>Live Feeds Updated!</b> Reloading fresh market prices...' : '✅ <b>Market Data & CMP Synced!</b> Updated local dashboard & pushed live to GitHub Pages. Reloading...');
                        setTimeout(() => {
                            window.location.reload();
                        }, 700);
                        return;
                    }
                } catch (fetchErr) {
                    clearTimeout(timeoutId);
                    // Daemon not reachable on 127.0.0.1:5005
                }

                if (isOnlineHosted) {
                    showSyncToast('🌐 <b>Cloud Data Sync:</b> Reloading newest live market intelligence from GitHub Actions...');
                    setTimeout(() => {
                        const url = new URL(window.location.href);
                        url.searchParams.set('_sync', Date.now());
                        window.location.href = url.toString();
                    }, 900);
                } else {
                    checkDaemonStatus(false);
                    showSyncToast(`
                        <div style="font-weight:700; color:#f87171; font-size:13px; margin-bottom:4px;">⚠️ Live Sync Daemon is Offline</div>
                        <div style="font-size:12px; line-height:1.4; color:#cbd5e1;">
                            Could not reach sync server at <b>http://127.0.0.1:5005</b>.<br/>
                            Run <b>start_sync_daemon.bat</b> on Desktop to start local 3-minute streaming feeds.
                        </div>
                    `, 5500);
                }
            } catch (err) {
                console.warn('Sync server connection notice:', err);
            } finally {
                setTimeout(() => {
                    icon.classList.remove('spinning');
                    btnText.innerText = 'Refresh Live Data';
                    btn.disabled = false;
                }, 1200);
            }
        }

        function startAutoReadTimer() {
            if (autoReadTimer) clearInterval(autoReadTimer);
            // 3 minutes = 180,000 ms (background daemon owns git push with cooldown; UI stays local)
            autoReadTimer = setInterval(() => {
                if (autoReadEnabled && isDaemonOnline) {
                    console.log('[IndianStockAI] Auto-read timer triggered live refresh.');
                    triggerLiveRefresh(true);
                }
            }, 180000);
        }


        // --- Click-to-Sort Table Columns ---
        function sortTable(th, colIdx) {
            const table = th.closest('table');
            const tbody = table.querySelector('tbody');
            if (!tbody) return;

            document.querySelectorAll('.chart-drawer-row').forEach(r => r.remove());

            const rows = Array.from(tbody.querySelectorAll('tr.stock-row, tr'));
            const isAsc = th.classList.contains('asc');
            const newAsc = !isAsc;

            table.querySelectorAll('th').forEach(h => h.classList.remove('asc', 'desc'));
            th.classList.add(newAsc ? 'asc' : 'desc');

            rows.sort((rowA, rowB) => {
                const cellA = rowA.children[colIdx]?.innerText?.trim() || '';
                const cellB = rowB.children[colIdx]?.innerText?.trim() || '';

                const cleanA = cellA.replace(/^(P\/E:|ROCE:|QoQ:|Prom:)/i, '').replace(/[₹,%+x⭐🔥]/g, '').split('/')[0].trim();
                const cleanB = cellB.replace(/^(P\/E:|ROCE:|QoQ:|Prom:)/i, '').replace(/[₹,%+x⭐🔥]/g, '').split('/')[0].trim();
                const numA = parseFloat(cleanA);
                const numB = parseFloat(cleanB);

                if (!isNaN(numA) && !isNaN(numB) && cleanA !== '' && cleanB !== '') {
                    return newAsc ? (numA - numB) : (numB - numA);
                }
                return newAsc ? cellA.localeCompare(cellB) : cellB.localeCompare(cellA);
            });

            rows.forEach(r => tbody.appendChild(r));
        }

        // --- CSV Export Engine ---
        function exportActiveTableToCSV() {
            const activePanel = document.querySelector('.view-panel:not([style*="display: none"])');
            if (!activePanel) {
                showSyncToast('⚠️ No active table found to export.');
                return;
            }

            const table = activePanel.querySelector('table');
            if (!table) {
                showSyncToast('⚠️ The active tab does not contain a table.');
                return;
            }

            const rows = [];
            const headers = [];
            table.querySelectorAll('thead th').forEach(th => {
                let txt = th.innerText.replace('▲', '').replace('▼', '').replace('↕', '').trim();
                if (txt !== 'Chart' && txt !== 'Action') {
                    headers.push('"' + txt.split('"').join('""') + '"');
                }
            });
            rows.push(headers.join(','));

            table.querySelectorAll('tbody tr').forEach(tr => {
                if (tr.classList.contains('chart-drawer-row') || tr.style.display === 'none') return;
                
                const rowData = [];
                tr.querySelectorAll('td').forEach((td, idx) => {
                    const headerTxt = table.querySelectorAll('thead th')[idx]?.innerText?.trim() || '';
                    if (headerTxt.includes('Chart') || headerTxt.includes('Action')) return;
                    
                    let txt = td.innerText.trim();
                    rowData.push('"' + txt.split('"').join('""') + '"');
                });
                if (rowData.length > 0) {
                    rows.push(rowData.join(','));
                }
            });

            if (rows.length <= 1) {
                showSyncToast('⚠️ No visible stock rows to export.');
                return;
            }

            const csvContent = String.fromCharCode(0xFEFF) + rows.join(String.fromCharCode(10));
            const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            const viewId = activePanel.id ? activePanel.id.replace('view-', '') : 'stocks';
            const nowStr = new Date().toISOString().slice(0, 10);
            a.href = url;
            a.download = `Indian_Stock_AI_${viewId}_${nowStr}.csv`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showSyncToast(`📥 <b>CSV Exported!</b> Saved as <code>Indian_Stock_AI_${viewId}_${nowStr}.csv</code>`);
        }

        // --- Interactive Candlestick Chart Drawer Engine ---
        async function toggleCandleChart(symbol, btn) {
            const tr = btn.closest('tr');
            if (!tr) return;

            const next = tr.nextElementSibling;
            if (next && next.classList.contains('chart-drawer-row') && next.getAttribute('data-chart-symbol') === symbol) {
                next.remove();
                btn.innerText = '📈 Chart';
                return;
            }

            document.querySelectorAll('.chart-drawer-row').forEach(r => {
                const openSym = r.getAttribute('data-chart-symbol');
                r.remove();
                document.querySelectorAll('.chart-btn').forEach(b => {
                    if (b.getAttribute('onclick')?.includes(openSym)) b.innerText = '📈 Chart';
                });
            });

            btn.innerText = '⏳ Loading...';

            const safeSym = symbol.replace(/[^a-zA-Z0-9]/g, '_');
            const canvasId = 'chart_canvas_' + safeSym;

            const drawerTr = document.createElement('tr');
            drawerTr.className = 'chart-drawer-row';
            drawerTr.setAttribute('data-chart-symbol', symbol);

            drawerTr.innerHTML = `
                <td colspan="100%">
                    <div class="chart-container">
                        <div class="chart-top-bar">
                            <div class="chart-title">
                                <span>📈 ${symbol} &bull; Daily Candlestick Technical Chart</span>
                                <div style="display:flex; gap:6px; margin-left:14px;">
                                    <button class="chart-tf-btn" onclick="reloadCandleChart('${symbol}', '${canvasId}', '1mo', this)">1M</button>
                                    <button class="chart-tf-btn" onclick="reloadCandleChart('${symbol}', '${canvasId}', '3mo', this)">3M</button>
                                    <button class="chart-tf-btn active" onclick="reloadCandleChart('${symbol}', '${canvasId}', '6mo', this)">6M</button>
                                    <button class="chart-tf-btn" onclick="reloadCandleChart('${symbol}', '${canvasId}', '1y', this)">1Y</button>
                                </div>
                            </div>
                            <div style="display:flex; align-items:center; gap:16px;">
                                <div class="chart-legend">
                                    <span style="color:#10b981;">■ Bullish</span>
                                    <span style="color:#ef4444;">■ Bearish</span>
                                    <span style="color:#f59e0b;">― 20 EMA</span>
                                    <span style="color:#38bdf8;">― 50 EMA</span>
                                    <span style="color:#64748b;">■ Volume</span>
                                </div>
                                <button class="chart-close-btn" onclick="this.closest('.chart-drawer-row').remove(); document.querySelectorAll('.chart-btn').forEach(b => { if(b.getAttribute('onclick')?.includes('${symbol}')) b.innerText='📈 Chart'; });">✕ Close</button>
                            </div>
                        </div>
                        <div id="chartTooltip_${safeSym}" style="font-size:12px; font-weight:700; color:var(--text); margin-bottom:8px; min-height:18px;">
                            Hover over any candle to inspect Date, Open, High, Low, Close, and Volume
                        </div>
                        <div style="position:relative;">
                            <canvas id="${canvasId}" class="chart-canvas" width="1100" height="320"></canvas>
                        </div>
                    </div>
                </td>
            `;

            tr.parentNode.insertBefore(drawerTr, tr.nextSibling);
            btn.innerText = '📉 Hide';

            await fetchAndRenderCandles(symbol, canvasId, '6mo');
        }

        async function reloadCandleChart(symbol, canvasId, period, tfBtn) {
            if (tfBtn) {
                tfBtn.parentNode.querySelectorAll('.chart-tf-btn').forEach(b => b.classList.remove('active'));
                tfBtn.classList.add('active');
            }
            await fetchAndRenderCandles(symbol, canvasId, period);
        }

        async function fetchAndRenderCandles(symbol, canvasId, period) {
            const safeSym = symbol.replace(/[^a-zA-Z0-9]/g, '_');
            const tooltipEl = document.getElementById('chartTooltip_' + safeSym);
            if (tooltipEl) {
                tooltipEl.innerHTML = `⏳ Loading <b>${period.toUpperCase()}</b> candlestick data for <b>${symbol}</b>...`;
            }
            let candles = [];
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 8000);
                const res = await fetch(`http://127.0.0.1:5005/api/candles?symbol=${encodeURIComponent(symbol)}&period=${encodeURIComponent(period)}&_t=${Date.now()}`, {
                    cache: 'no-store',
                    signal: controller.signal
                });
                clearTimeout(timeoutId);
                if (res.ok) {
                    const data = await res.json();
                    if (data.candles && data.candles.length > 1) {
                        candles = data.candles;
                    }
                }
            } catch (e) {}

            if (!candles || candles.length <= 1) {
                candles = generateFallbackCandles(symbol, period);
            }

            if (tooltipEl) {
                tooltipEl.innerHTML = 'Hover over any candle to inspect Date, Open, High, Low, Close, and Volume';
            }
            renderCanvasCandlesticks(canvasId, candles, symbol);
        }

        function generateFallbackCandles(symbol, period) {
            const live = getLiveCMPForSymbol(symbol);
            const prof = (typeof ENRICHED_PROFILES !== 'undefined') ? ENRICHED_PROFILES[symbol] : null;
            let basePrice = (live && live.cmp > 0) ? live.cmp : (prof ? prof.cmp : 1500);
            const pNorm = String(period || '6mo').toLowerCase();
            const numDays = (pNorm === '1m' || pNorm === '1mo') ? 22 : (pNorm === '3m' || pNorm === '3mo') ? 63 : (pNorm === '1y') ? 250 : 126;
            const list = [];
            const now = new Date();
            let current = basePrice * 0.90;

            for (let i = numDays; i >= 0; i--) {
                const d = new Date(now.getTime() - i * 86400000);
                if (d.getDay() === 0 || d.getDay() === 6) continue;
                const changePct = (Math.random() - 0.48) * 0.03;
                const open = current;
                current = i === 0 ? basePrice : current * (1 + changePct);
                const close = current;
                const high = Math.max(open, close) * (1 + Math.random() * 0.012);
                const low = Math.min(open, close) * (1 - Math.random() * 0.012);
                const vol = Math.floor(250000 + Math.random() * 1500000);
                list.push({
                    time: d.toISOString().slice(0, 10),
                    open: Math.round(open * 100) / 100,
                    high: Math.round(high * 100) / 100,
                    low: Math.round(low * 100) / 100,
                    close: Math.round(close * 100) / 100,
                    volume: vol
                });
            }
            return list;
        }

        function renderCanvasCandlesticks(canvasId, candles, symbol) {
            const canvas = document.getElementById(canvasId);
            if (!canvas || !candles || candles.length === 0) return;

            const ctx = canvas.getContext('2d');
            const safeSym = symbol.replace(/[^a-zA-Z0-9]/g, '_');
            const tooltipEl = document.getElementById('chartTooltip_' + safeSym);

            const rect = canvas.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            const width = rect.width > 200 ? rect.width : 1100;
            const height = 320;
            canvas.width = width * dpr;
            canvas.height = height * dpr;
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

            function calcEMA(data, period) {
                const k = 2 / (period + 1);
                const emaArr = new Array(data.length);
                let sum = 0;
                for (let i = 0; i < period && i < data.length; i++) {
                    sum += data[i].close;
                }
                let prevEma = sum / Math.min(period, data.length);
                for (let i = 0; i < data.length; i++) {
                    if (i < period - 1) {
                        emaArr[i] = null;
                    } else if (i === period - 1) {
                        emaArr[i] = prevEma;
                    } else {
                        prevEma = (data[i].close - prevEma) * k + prevEma;
                        emaArr[i] = prevEma;
                    }
                }
                return emaArr;
            }

            const hasBackendEma20 = candles.every(c => typeof c.ema20 === 'number');
            const hasBackendEma50 = candles.every(c => typeof c.ema50 === 'number');
            const ema20 = hasBackendEma20 ? candles.map(c => c.ema20) : calcEMA(candles, 20);
            const ema50 = hasBackendEma50 ? candles.map(c => c.ema50) : calcEMA(candles, 50);

            let minPrice = Infinity;
            let maxPrice = -Infinity;
            let maxVol = 0;

            candles.forEach(c => {
                if (c.low < minPrice) minPrice = c.low;
                if (c.high > maxPrice) maxPrice = c.high;
                if (c.volume > maxVol) maxVol = c.volume;
            });

            const pricePadding = (maxPrice - minPrice) * 0.08 || 1;
            minPrice -= pricePadding;
            maxPrice += pricePadding;

            const padLeft = 16;
            const padRight = 75;
            const padTop = 16;
            const padBottom = 30;
            const chartW = width - padLeft - padRight;
            const chartH = height - padTop - padBottom;
            const priceAreaH = chartH * 0.75;
            const volAreaH = chartH * 0.22;
            const volAreaTop = padTop + chartH - volAreaH;

            function priceToY(p) {
                return padTop + priceAreaH - ((p - minPrice) / (maxPrice - minPrice)) * priceAreaH;
            }

            function volToH(v) {
                return (v / (maxVol || 1)) * volAreaH;
            }

            const candleCount = candles.length;
            const candleSlot = chartW / candleCount;
            const candleWidth = Math.max(2, candleSlot * 0.7);

            function drawChart(activeIdx = -1) {
                ctx.clearRect(0, 0, width, height);

                const gridSteps = 5;
                const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
                ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.06)';
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '10px -apple-system, BlinkMacSystemFont, sans-serif';
                ctx.textAlign = 'left';

                for (let i = 0; i <= gridSteps; i++) {
                    const p = minPrice + (maxPrice - minPrice) * (i / gridSteps);
                    const y = priceToY(p);
                    ctx.beginPath();
                    ctx.moveTo(padLeft, y);
                    ctx.lineTo(width - padRight, y);
                    ctx.stroke();
                    ctx.fillText('₹' + p.toFixed(1), width - padRight + 6, y + 3);
                }

                ctx.beginPath();
                ctx.moveTo(padLeft, volAreaTop);
                ctx.lineTo(width - padRight, volAreaTop);
                ctx.stroke();

                for (let i = 0; i < candleCount; i++) {
                    const c = candles[i];
                    const x = padLeft + i * candleSlot + candleSlot / 2;
                    const isBull = c.close >= c.open;
                    const color = isBull ? '#10b981' : '#ef4444';

                    const vh = volToH(c.volume);
                    ctx.fillStyle = isBull ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.3)';
                    ctx.fillRect(x - candleWidth / 2, padTop + chartH - vh, candleWidth, vh);

                    const yHigh = priceToY(c.high);
                    const yLow = priceToY(c.low);
                    ctx.strokeStyle = color;
                    ctx.lineWidth = 1.2;
                    ctx.beginPath();
                    ctx.moveTo(x, yHigh);
                    ctx.lineTo(x, yLow);
                    ctx.stroke();

                    const yOpen = priceToY(c.open);
                    const yClose = priceToY(c.close);
                    const bodyY = Math.min(yOpen, yClose);
                    const bodyH = Math.max(1.5, Math.abs(yClose - yOpen));
                    ctx.fillStyle = color;
                    ctx.fillRect(x - candleWidth / 2, bodyY, candleWidth, bodyH);
                }

                ctx.strokeStyle = '#f59e0b';
                ctx.lineWidth = 1.8;
                ctx.beginPath();
                let started20 = false;
                for (let i = 0; i < candleCount; i++) {
                    if (ema20[i] !== null) {
                        const x = padLeft + i * candleSlot + candleSlot / 2;
                        const y = priceToY(ema20[i]);
                        if (!started20) { ctx.moveTo(x, y); started20 = true; }
                        else { ctx.lineTo(x, y); }
                    }
                }
                ctx.stroke();

                ctx.strokeStyle = '#38bdf8';
                ctx.lineWidth = 1.8;
                ctx.beginPath();
                let started50 = false;
                for (let i = 0; i < candleCount; i++) {
                    if (ema50[i] !== null) {
                        const x = padLeft + i * candleSlot + candleSlot / 2;
                        const y = priceToY(ema50[i]);
                        if (!started50) { ctx.moveTo(x, y); started50 = true; }
                        else { ctx.lineTo(x, y); }
                    }
                }
                ctx.stroke();

                if (activeIdx >= 0 && activeIdx < candleCount) {
                    const activeC = candles[activeIdx];
                    const crossX = padLeft + activeIdx * candleSlot + candleSlot / 2;
                    const crossY = priceToY(activeC.close);

                    ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.45)' : 'rgba(0,0,0,0.45)';
                    ctx.setLineDash([4, 4]);
                    ctx.lineWidth = 1;

                    ctx.beginPath();
                    ctx.moveTo(crossX, padTop);
                    ctx.lineTo(crossX, padTop + chartH);
                    ctx.stroke();

                    ctx.beginPath();
                    ctx.moveTo(padLeft, crossY);
                    ctx.lineTo(width - padRight, crossY);
                    ctx.stroke();
                    ctx.setLineDash([]);

                    ctx.fillStyle = '#38bdf8';
                    ctx.beginPath();
                    ctx.arc(crossX, crossY, 4, 0, Math.PI * 2);
                    ctx.fill();

                    if (tooltipEl) {
                        const chg = activeC.close - activeC.open;
                        const chgPct = ((chg / activeC.open) * 100).toFixed(2);
                        const chgCol = chg >= 0 ? '#10b981' : '#ef4444';
                        const sign = chg >= 0 ? '+' : '';
                        tooltipEl.innerHTML = `
                            <span style="color:var(--text-muted);">Date:</span> <b>${activeC.time}</b> &nbsp;|&nbsp;
                            <span style="color:var(--text-muted);">Open:</span> <b>₹${activeC.open.toFixed(2)}</b> &nbsp;|&nbsp;
                            <span style="color:var(--text-muted);">High:</span> <b style="color:#10b981;">₹${activeC.high.toFixed(2)}</b> &nbsp;|&nbsp;
                            <span style="color:var(--text-muted);">Low:</span> <b style="color:#ef4444;">₹${activeC.low.toFixed(2)}</b> &nbsp;|&nbsp;
                            <span style="color:var(--text-muted);">Close:</span> <b>₹${activeC.close.toFixed(2)}</b> &nbsp;|&nbsp;
                            <span style="color:${chgCol}; font-weight:800;">${sign}${chg.toFixed(2)} (${sign}${chgPct}%)</span> &nbsp;|&nbsp;
                            <span style="color:var(--text-muted);">Vol:</span> <b>${activeC.volume.toLocaleString('en-IN')}</b>
                        `;
                    }
                }
            }

            drawChart(-1);

            canvas.onmousemove = function(e) {
                const bbox = canvas.getBoundingClientRect();
                const mx = e.clientX - bbox.left;
                if (mx < padLeft || mx > width - padRight) return;
                const idx = Math.floor((mx - padLeft) / candleSlot);
                if (idx >= 0 && idx < candleCount) {
                    drawChart(idx);
                }
            };

            canvas.onmouseleave = function() {
                drawChart(-1);
                if (tooltipEl) {
                    tooltipEl.innerHTML = 'Hover over any candle to inspect Date, Open, High, Low, Close, and Volume';
                }
            };
        }

        // --- Personal Portfolio & Real-Time P&L Tracker ---
        const DEFAULT_PORTFOLIO = [
            { symbol: 'TCS', qty: 15, buyPrice: 3820.00 },
            { symbol: 'INFY', qty: 30, buyPrice: 1720.50 },
            { symbol: 'RELIANCE', qty: 10, buyPrice: 2840.00 },
            { symbol: 'TATAMOTORS', qty: 45, buyPrice: 890.00 },
            { symbol: 'DIXON', qty: 5, buyPrice: 11450.00 }
        ];

        function _hasGitSyncedPortfolio() {
            return (typeof SYNCED_PORTFOLIO !== 'undefined' && Array.isArray(SYNCED_PORTFOLIO));
        }

        function _updateGitSyncBadge(customMsg) {
            const el = document.getElementById('portGitSyncBadge');
            if (!el) return;
            if (customMsg) {
                el.innerText = customMsg;
                return;
            }
            const ts = (typeof SYNCED_PORTFOLIO_UPDATED === 'string') ? SYNCED_PORTFOLIO_UPDATED : '';
            if (_hasGitSyncedPortfolio() && ts) {
                el.innerText = `☁️ Git-Synced (${SYNCED_PORTFOLIO.length}): ${ts}`;
                el.style.color = '#10b981';
            } else {
                el.innerText = '💻 Local Browser Only (Click "Sync to Git" on main PC)';
                el.style.color = '#f59e0b';
            }
        }

        function getPortfolio() {
            const hasGit = _hasGitSyncedPortfolio();
            const gitVer = (typeof SYNCED_PORTFOLIO_UPDATED === 'string') ? SYNCED_PORTFOLIO_UPDATED : '';
            try {
                const raw = localStorage.getItem('stock_ai_user_portfolio');
                const localVer = localStorage.getItem('stock_ai_synced_portfolio_ver') || '';
                if (hasGit && gitVer && gitVer > localVer) {
                    localStorage.setItem('stock_ai_user_portfolio', JSON.stringify(SYNCED_PORTFOLIO));
                    localStorage.setItem('stock_ai_synced_portfolio_ver', gitVer);
                    return SYNCED_PORTFOLIO;
                }
                if (raw) {
                    const parsed = JSON.parse(raw);
                    if (Array.isArray(parsed)) {
                        if (parsed.length === 0 && hasGit && SYNCED_PORTFOLIO.length > 0 && !localVer) {
                            return SYNCED_PORTFOLIO;
                        }
                        return parsed;
                    }
                }
            } catch (e) {}
            if (hasGit) return SYNCED_PORTFOLIO;
            return DEFAULT_PORTFOLIO;
        }

        function savePortfolio(list, syncRemote = true) {
            const localEditVer = new Date().toISOString().replace('T', ' ').slice(0, 19);
            try {
                localStorage.setItem('stock_ai_user_portfolio', JSON.stringify(list));
                localStorage.setItem('stock_ai_synced_portfolio_ver', localEditVer);
            } catch (e) {}
            if (syncRemote && isDaemonOnline) {
                fetch('http://127.0.0.1:5005/api/portfolio', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ holdings: list, push_to_git: true })
                }).then(r => r.json()).then(res => {
                    if (res && res.status === 'saved') {
                        _updateGitSyncBadge(`☁️ Queued Git Sync (${res.count} holdings)`);
                    }
                }).catch(() => {});
            }
            renderPortfolio();
            if (syncRemote && isDaemonOnline) {
                syncPortfolioAuditFromServer().then(() => renderPortfolio());
            }
        }

        async function pushPortfolioToGit() {
            const port = getPortfolio();
            const btn = document.getElementById('pushGitPortBtn');
            const orig = btn ? btn.innerHTML : '☁️ Sync to Git';
            if (!isDaemonOnline) {
                showSyncToast('⚠️ <b>Sync Daemon Offline:</b> Run this on your main PC (Port 5005) to publish holdings to GitHub.');
                return;
            }
            if (btn) btn.innerHTML = '⏳ Pushing to Git...';
            try {
                const res = await fetch('http://127.0.0.1:5005/api/portfolio', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ holdings: port, push_to_git: true, sync_wait: true })
                });
                const payload = await res.json();
                if (res.ok && payload.git_pushed) {
                    _updateGitSyncBadge(`☁️ Git-Synced (${payload.count}) • Just Now`);
                    showSyncToast(`✅ <b>Synced ${payload.count} holdings to GitHub!</b> Refresh on your phone/other PC in ~30s.`);
                } else if (res.ok) {
                    showSyncToast(`💾 Saved locally (${payload.count} holdings); check Git credentials/remote.`);
                } else {
                    showSyncToast(`⚠️ Sync error: ${payload.error || 'Unknown error'}`);
                }
            } catch (e) {
                showSyncToast('⚠️ Could not reach localhost:5005 Sync Daemon.');
            } finally {
                if (btn) btn.innerHTML = orig;
            }
        }

        async function syncPortfolioStorageWithServer() {
            try {
                const res = await fetch('http://127.0.0.1:5005/api/portfolio');
                if (!res.ok) return;
                const payload = await res.json();
                const srvList = Array.isArray(payload.holdings) ? payload.holdings : [];
                const localRaw = localStorage.getItem('stock_ai_user_portfolio');
                const localList = localRaw ? JSON.parse(localRaw) : [];
                if (srvList.length > 0 && (!Array.isArray(localList) || localList.length === 0)) {
                    localStorage.setItem('stock_ai_user_portfolio', JSON.stringify(srvList));
                    renderPortfolio();
                } else if (Array.isArray(localList) && localList.length > 0 && JSON.stringify(localList) !== JSON.stringify(srvList)) {
                    // Sync this PC's latest browser holdings up to Git-backed file automatically
                    await fetch('http://127.0.0.1:5005/api/portfolio', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ holdings: localList, push_to_git: true })
                    });
                }
            } catch (e) {}
        }

        function resetPortfolioToDemo() {
            savePortfolio(DEFAULT_PORTFOLIO);
            showSyncToast('↺ <b>Portfolio Reset:</b> High-conviction benchmark demo holdings restored.');
        }

        // --- Portfolio Real-Time Stock Search & Autocomplete ---
        let activeSuggestionIndex = -1;

        function onPortfolioSymbolInput(inputEl) {
            const query = (inputEl.value || '').trim().toLowerCase();
            const dropdown = document.getElementById('portSymbolSuggestions');
            const chip = document.getElementById('portSelectedChip');
            if (chip) chip.style.display = 'none';

            if (!dropdown) return;

            if (!query || query.length < 1) {
                dropdown.style.display = 'none';
                dropdown.innerHTML = '';
                activeSuggestionIndex = -1;
                return;
            }

            const catalog = (typeof NSE_DATABASE !== 'undefined' && Array.isArray(NSE_DATABASE)) ? NSE_DATABASE : [];
            
            const symStart = [];
            const nameStart = [];
            const contains = [];

            catalog.forEach(item => {
                const sym = (item.symbol || '').toLowerCase();
                const nm = (item.name || '').toLowerCase();

                if (sym.startsWith(query)) {
                    symStart.push(item);
                } else {
                    const words = nm.split(' ');
                    const wordMatch = words.some(w => w.startsWith(query));
                    if (wordMatch) {
                        nameStart.push(item);
                    } else if (sym.includes(query) || nm.includes(query)) {
                        contains.push(item);
                    }
                }
            });

            const combined = [...symStart, ...nameStart, ...contains].slice(0, 8);

            if (combined.length === 0) {
                dropdown.innerHTML = `
                    <div style="padding: 12px; font-size: 12px; color: var(--text-muted); text-align: center;">
                        No NSE stock matching "<b>${query}</b>". You can still add it manually.
                    </div>
                `;
                dropdown.style.display = 'block';
                activeSuggestionIndex = -1;
                return;
            }

            let html = '';
            combined.forEach((item, idx) => {
                const live = getLiveCMPForSymbol(item.symbol);
                const cmpStr = live ? ('₹' + live.cmp.toLocaleString('en-IN', {minimumFractionDigits: 2})) : '';
                const cleanName = (item.name || '').split('"').join('');
                const cleanSector = (item.sector || 'NSE Equities').split('"').join('');

                html += `
                    <div class="ac-item" data-index="${idx}" onclick="selectPortfolioStock('${item.symbol}', '${cleanName}', '${cleanSector}')">
                        <div>
                            <span class="ac-sym">${item.symbol}</span>
                            <div class="ac-name" title="${cleanName}">${item.name}</div>
                        </div>
                        <div class="ac-meta">
                            <span class="ac-sector">${cleanSector}</span>
                            ${cmpStr ? `<div class="ac-cmp">${cmpStr}</div>` : ''}
                        </div>
                    </div>
                `;
            });

            dropdown.innerHTML = html;
            dropdown.style.display = 'block';
            activeSuggestionIndex = -1;
        }

        function onPortfolioSymbolKeyDown(e) {
            const dropdown = document.getElementById('portSymbolSuggestions');
            if (!dropdown || dropdown.style.display === 'none') return;

            const items = dropdown.querySelectorAll('.ac-item');
            if (items.length === 0) return;

            if (e.key === 'ArrowDown') {
                e.preventDefault();
                activeSuggestionIndex = (activeSuggestionIndex + 1) % items.length;
                updateSuggestionHighlight(items);
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                activeSuggestionIndex = (activeSuggestionIndex - 1 + items.length) % items.length;
                updateSuggestionHighlight(items);
            } else if (e.key === 'Enter') {
                e.preventDefault();
                if (activeSuggestionIndex >= 0 && activeSuggestionIndex < items.length) {
                    items[activeSuggestionIndex].click();
                } else if (items.length > 0) {
                    items[0].click();
                }
            } else if (e.key === 'Escape') {
                dropdown.style.display = 'none';
                activeSuggestionIndex = -1;
            }
        }

        function updateSuggestionHighlight(items) {
            items.forEach((it, idx) => {
                if (idx === activeSuggestionIndex) {
                    it.classList.add('active');
                    it.scrollIntoView({ block: 'nearest' });
                } else {
                    it.classList.remove('active');
                }
            });
        }

        async function selectPortfolioStock(symbol, name, sector) {
            const input = document.getElementById('portSymbolInput');
            const dropdown = document.getElementById('portSymbolSuggestions');
            const chip = document.getElementById('portSelectedChip');
            const priceInput = document.getElementById('portBuyPriceInput');
            const qtyInput = document.getElementById('portQtyInput');

            if (input) input.value = symbol;
            if (dropdown) {
                dropdown.style.display = 'none';
                dropdown.innerHTML = '';
            }

            if (chip) {
                chip.style.display = 'inline-flex';
                chip.innerHTML = `🏢 <b>${name}</b> &bull; ${sector}`;
            }

            if (priceInput && (!priceInput.value || parseFloat(priceInput.value) <= 0)) {
                priceInput.placeholder = 'Fetching live CMP...';
                const live = await fetchLiveQuote(symbol);
                if (live && live.cmp > 0) {
                    priceInput.value = live.cmp.toFixed(2);
                    showSyncToast(`📌 <b>${symbol}</b>: Verified Live CMP <b>₹${live.cmp.toLocaleString('en-IN', {minimumFractionDigits: 2})}</b> auto-filled into Buy Price!`);
                } else {
                    priceInput.placeholder = 'Buy Price ₹ (e.g. 3850)';
                }
            }

            if (qtyInput) {
                qtyInput.focus();
            }
        }

        // Close autocomplete when clicking outside
        document.addEventListener('click', function(e) {
            const wrapper = document.querySelector('.autocomplete-wrapper');
            const dropdown = document.getElementById('portSymbolSuggestions');
            if (dropdown && wrapper && !wrapper.contains(e.target)) {
                dropdown.style.display = 'none';
            }
        });

        function addPortfolioHolding() {
            const symInput = document.getElementById('portSymbolInput');
            const qtyInput = document.getElementById('portQtyInput');
            const priceInput = document.getElementById('portBuyPriceInput');
            const dateInput = document.getElementById('portBuyDateInput');

            const symbol = (symInput?.value || '').trim().toUpperCase();
            const qty = parseInt(qtyInput?.value || '0', 10);
            const buyPrice = parseFloat(priceInput?.value || '0');
            const buyDate = (dateInput?.value || '').trim();

            if (!symbol) {
                showSyncToast('⚠️ Please enter a stock symbol (e.g. TCS).');
                return;
            }
            if (isNaN(qty) || qty <= 0) {
                showSyncToast('⚠️ Please enter a valid quantity greater than 0.');
                return;
            }
            if (isNaN(buyPrice) || buyPrice <= 0) {
                showSyncToast('⚠️ Please enter a valid buy price.');
                return;
            }

            const port = getPortfolio();
            const existingIdx = port.findIndex(h => h.symbol === symbol);
            if (existingIdx >= 0) {
                const oldH = port[existingIdx];
                const newTotalQty = oldH.qty + qty;
                const newAvgPrice = ((oldH.qty * oldH.buyPrice) + (qty * buyPrice)) / newTotalQty;
                const mergedDate = oldH.buyDate || buyDate || '';
                port[existingIdx] = {
                    symbol,
                    qty: newTotalQty,
                    buyPrice: Math.round(newAvgPrice * 100) / 100,
                    ...(mergedDate ? { buyDate: mergedDate } : {})
                };
            } else {
                port.push({ symbol, qty, buyPrice, ...(buyDate ? { buyDate } : {}) });
            }

            savePortfolio(port);
            if (symInput) symInput.value = '';
            if (qtyInput) qtyInput.value = '';
            if (priceInput) priceInput.value = '';
            if (dateInput) dateInput.value = '';
            const chip = document.getElementById('portSelectedChip');
            if (chip) chip.style.display = 'none';
            showSyncToast(`✅ <b>Added to Portfolio:</b> ${qty} shares of <b>${symbol}</b> @ ₹${buyPrice.toLocaleString('en-IN')}`);
        }

        function deletePortfolioHolding(idx) {
            const port = getPortfolio();
            if (idx >= 0 && idx < port.length) {
                const removed = port.splice(idx, 1)[0];
                savePortfolio(port);
                showSyncToast(`🗑️ Removed <b>${removed.symbol}</b> from portfolio.`);
            }
        }

        // Real-Time Verified Live Quotes Cache for Portfolio
        window.PORTFOLIO_LIVE_PRICES = {};
        try {
            const savedPrices = localStorage.getItem('stock_ai_live_prices');
            if (savedPrices) window.PORTFOLIO_LIVE_PRICES = JSON.parse(savedPrices);
        } catch (e) {}

        async function fetchLiveQuote(sym) {
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 4000);
                const res = await fetch(`http://127.0.0.1:5005/api/quote?symbol=${encodeURIComponent(sym)}`, {
                    signal: controller.signal
                });
                clearTimeout(timeoutId);
                if (res.ok) {
                    const data = await res.json();
                    if (data && data.currentPrice && data.currentPrice > 0) {
                        const quote = {
                            cmp: Number(data.currentPrice),
                            change_pct: Number(data.changePercent || 0),
                            time: Date.now()
                        };
                        window.PORTFOLIO_LIVE_PRICES[sym] = quote;
                        try {
                            localStorage.setItem('stock_ai_live_prices', JSON.stringify(window.PORTFOLIO_LIVE_PRICES));
                        } catch (e) {}
                        return quote;
                    }
                }
            } catch (e) {}
            return null;
        }

        let isSyncingPortfolio = false;
        let _autoPortfolioQuoteSyncedOnce = false;
        window.PORTFOLIO_AUDIT_DATA = {};
        window.PORTFOLIO_AUDIT_META = null;

        async function syncAllPortfolioQuotes(silent = false) {
            if (isSyncingPortfolio) return;
            const port = getPortfolio();
            if (!port || port.length === 0) return;

            if (!isDaemonOnline) {
                if (!silent) {
                    showSyncToast('ℹ️ <b>Offline Mode:</b> Showing embedded market CMPs (start Sync Daemon on PC for live Yahoo quotes).');
                }
                return;
            }

            isSyncingPortfolio = true;
            if (!silent) {
                showSyncToast('⏳ <b>Syncing Real-Time CMP &amp; CIO Audits:</b> Fetching live quotes &amp; senior advisory...');
            }

            const promises = port.map(h => fetchLiveQuote(h.symbol));
            await Promise.all(promises);

            // Asynchronously sync senior CIO portfolio audit from server if daemon is online
            await syncPortfolioAuditFromServer();

            isSyncingPortfolio = false;
            _autoPortfolioQuoteSyncedOnce = true;
            renderPortfolio();
            if (!silent) {
                showSyncToast('✅ <b>Live CMP &amp; Sell Advisory Synced:</b> Accurate market quotes &amp; exit recommendations updated!');
            }
        }

        function getPortfolioStrategyMode() {
            const sel = document.getElementById('portStrategyMode');
            if (sel && sel.value) return sel.value;
            try {
                return localStorage.getItem('stock_ai_port_strategy') || 'long_term';
            } catch (e) {
                return 'long_term';
            }
        }

        async function onPortfolioStrategyChange() {
            const mode = getPortfolioStrategyMode();
            try {
                localStorage.setItem('stock_ai_port_strategy', mode);
            } catch (e) {}
            window.PORTFOLIO_AUDIT_DATA = {};
            renderPortfolio();
            await syncPortfolioAuditFromServer();
            renderPortfolio();
        }

        async function syncPortfolioAuditFromServer() {
            const port = getPortfolio();
            if (!port || port.length === 0) return;
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 15000);
                const res = await fetch('http://127.0.0.1:5005/api/portfolio_audit', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ holdings: port, strategy_mode: getPortfolioStrategyMode() }),
                    signal: controller.signal
                });
                clearTimeout(timeoutId);
                if (res.ok) {
                    const audit = await res.json();
                    window.PORTFOLIO_AUDIT_META = audit;
                    if (audit && audit.holdings) {
                        audit.holdings.forEach(item => {
                            window.PORTFOLIO_AUDIT_DATA[item.symbol] = item;
                        });
                    }
                }
            } catch (e) {}
        }

        function getLiveCMPForSymbol(sym) {
            // 1. Check verified live quotes cache from daemon
            if (window.PORTFOLIO_LIVE_PRICES && window.PORTFOLIO_LIVE_PRICES[sym] && window.PORTFOLIO_LIVE_PRICES[sym].cmp > 0) {
                return window.PORTFOLIO_LIVE_PRICES[sym];
            }
            // 2. Check universal 503-stock verified CMP database (embedded)
            if (typeof ALL_STOCK_CMPS !== 'undefined' && ALL_STOCK_CMPS[sym] && ALL_STOCK_CMPS[sym].cmp > 0) {
                return { cmp: ALL_STOCK_CMPS[sym].cmp, change_pct: ALL_STOCK_CMPS[sym].change_pct || 0 };
            }
            // 3. Check ENRICHED_PROFILES (precomputed backend profiles)
            if (typeof ENRICHED_PROFILES !== 'undefined' && ENRICHED_PROFILES[sym] && ENRICHED_PROFILES[sym].cmp > 0) {
                return { cmp: ENRICHED_PROFILES[sym].cmp, change_pct: ENRICHED_PROFILES[sym].change_pct || 0 };
            }
            // 4. Table-aware CMP lookup (accounting for dedicated CIO Rating / Archetype columns)
            const tableColLookups = [
                ['#view-momentum tr[data-symbol="' + sym + '"]', 3],
                ['#view-hidden_gems tr[data-symbol="' + sym + '"]', 3],
                ['#view-advanced_growth tr[data-symbol="' + sym + '"]', 3],
                ['#view-order_block tr[data-symbol="' + sym + '"]', 3],
                ['#view-radar tr[data-symbol="' + sym + '"]', 3],
                ['#view-leaderboard tr[data-symbol="' + sym + '"]', 3],
                ['#view-fifty_two_week tr[data-symbol="' + sym + '"]', 2],
            ];
            for (const [sel, colIdx] of tableColLookups) {
                const row = document.querySelector(sel);
                if (row && row.children[colIdx]) {
                    const cmpCell = row.children[colIdx].innerText || '';
                    if (cmpCell.includes('₹')) {
                        const clean = parseFloat(cmpCell.replace(/[₹,]/g, '').split(/\s+/)[0]);
                        if (!isNaN(clean) && clean > 0) {
                            return { cmp: clean, change_pct: 0.0 };
                        }
                    }
                }
            }
            return null;
        }

        function renderPortfolio() {
            _updateGitSyncBadge();
            const tbody = document.getElementById('portfolioTbody');
            if (!tbody) return;

            const port = getPortfolio();
            let totalInvested = 0;
            let totalCurrentValue = 0;
            let totalDayPnL = 0;
            let missingQuotes = [];
            let atRiskCount = 0;
            let urgentAlerts = [];

            let rowsHtml = '';
            port.forEach((h, idx) => {
                const live = getLiveCMPForSymbol(h.symbol);
                if (!live) {
                    missingQuotes.push(h.symbol);
                }

                // Use verified live CMP if available, otherwise display buyPrice with pending indicator
                const cmp = live ? live.cmp : h.buyPrice;
                const hasRealCMP = !!live;
                const dayPct = live ? live.change_pct : 0.0;

                const invested = h.qty * h.buyPrice;
                const currentVal = h.qty * cmp;
                const pnl = currentVal - invested;
                const pnlPct = invested > 0 ? (pnl / invested) * 100 : 0;
                const dayPnL = currentVal * (dayPct / 100);

                totalInvested += invested;
                totalCurrentValue += currentVal;
                totalDayPnL += dayPnL;

                const pnlColor = pnl >= 0 ? '#10b981' : '#ef4444';
                const pnlSign = pnl >= 0 ? '+' : '';
                const dayColor = dayPct >= 0 ? '#10b981' : '#ef4444';
                const daySign = dayPct >= 0 ? '+' : '';

                const cmpDisplay = hasRealCMP
                    ? `<b style="color:#38bdf8;">₹${cmp.toLocaleString('en-IN', {minimumFractionDigits: 2})}</b>`
                    : `<span style="color:#f59e0b; font-size:12px;" title="Fetching live quote from daemon...">⏳ ₹${cmp.toLocaleString('en-IN', {minimumFractionDigits: 2})}</span>`;

                // Calculate Trailing Stop-Loss & Senior CIO Action based on active Strategy Horizon
                const stratMode = getPortfolioStrategyMode();
                let trailingSL = h.buyPrice * 0.88;
                let actionBadge = '🟢 STRONG HOLD';
                let actionColor = '#10b981';
                let actionReason = 'Structural posture intact above long-term floor. Let winner compound.';

                const prof = (typeof ENRICHED_PROFILES !== 'undefined' && ENRICHED_PROFILES[h.symbol]) ? ENRICHED_PROFILES[h.symbol] : null;
                const ema20 = prof && prof.ema_20 ? prof.ema_20 : (cmp * 0.97);
                const ema50 = prof && prof.ema_50 ? prof.ema_50 : (cmp * 0.94);
                const ema200 = prof && prof.ema_200 ? prof.ema_200 : (cmp * 0.88);
                const rsi = prof && prof.rsi ? prof.rsi : 55.0;

                if (stratMode === 'long_term') {
                    if (pnlPct >= 50.0) {
                        trailingSL = Math.max(ema200 * 0.98, cmp * 0.85, h.buyPrice * 1.15);
                    } else if (pnlPct >= 15.0) {
                        trailingSL = Math.max(ema200 * 0.96, h.buyPrice * 1.00);
                    } else if (pnlPct >= 0) {
                        trailingSL = Math.min(h.buyPrice * 0.88, ema200 * 0.95);
                    } else {
                        trailingSL = Math.min(h.buyPrice * 0.85, ema200 * 0.93);
                    }
                } else {
                    if (pnlPct >= 35.0) {
                        trailingSL = Math.max(ema20 * 0.985, cmp * 0.91, h.buyPrice * 1.15);
                    } else if (pnlPct >= 15.0) {
                        trailingSL = Math.max(ema50 * 0.98, h.buyPrice * 1.02);
                    } else if (pnlPct >= 0) {
                        trailingSL = Math.min(h.buyPrice * 0.92, ema50 * 0.97);
                    } else {
                        trailingSL = h.buyPrice * 0.92;
                    }
                }
                trailingSL = Math.round(trailingSL * 100) / 100;

                // Action verdict determination
                if (cmp < trailingSL) {
                    if (pnlPct > 0) {
                        actionBadge = '🔴 TRAIL SL HIT';
                        actionColor = '#f97316';
                        actionReason = 'CMP breached trailing profit stop of ₹' + trailingSL.toFixed(2) + '. Lock in remaining gains!';
                    } else {
                        actionBadge = '🔴 FLOOR BREACHED';
                        actionColor = '#dc2626';
                        actionReason = 'CMP breached risk stop at ₹' + trailingSL.toFixed(2) + '. Reassess or cut loser.';
                    }
                    atRiskCount++;
                    urgentAlerts.push({
                        symbol: h.symbol,
                        badge: actionBadge,
                        color: actionColor,
                        reason: actionReason,
                        action: 'Review / exit ' + h.qty + ' shares at ₹' + cmp.toFixed(2) + ' to preserve capital.'
                    });
                } else if (stratMode === 'swing' && pnlPct >= 40.0 && rsi >= 75.0) {
                    actionBadge = '🟠 BOOK 35% PROFIT';
                    actionColor = '#f59e0b';
                    actionReason = 'Overbought swing (RSI ' + rsi.toFixed(1) + ') after +' + pnlPct.toFixed(1) + '% run. Book partial gains!';
                } else if (stratMode === 'swing' && pnlPct >= 25.0 && cmp < ema20) {
                    actionBadge = '🟡 TRIM 25%';
                    actionColor = '#eab308';
                    actionReason = 'Slipped below 20-EMA; protect +' + pnlPct.toFixed(1) + '% profit by trimming 25%.';
                } else if (stratMode === 'long_term' && cmp >= ema200 && prof && (prof.fund_score >= 6.8 || prof.is_bullish)) {
                    actionBadge = '🟢 LET COMPOUNDER RIDE';
                    actionColor = '#10b981';
                    actionReason = 'Long-term wealth posture intact above 200-EMA (₹' + ema200.toFixed(2) + ') with strong fundamentals.';
                } else if (prof && prof.is_bullish) {
                    actionBadge = '🟢 STRONG HOLD (LEADER)';
                    actionColor = '#10b981';
                    actionReason = 'Leading Stage-2 momentum stock above key EMAs. Let winner run!';
                }

                // If live audit cache from server exists, use enriched server audit!
                if (window.PORTFOLIO_AUDIT_DATA && window.PORTFOLIO_AUDIT_DATA[h.symbol]) {
                    const srv = window.PORTFOLIO_AUDIT_DATA[h.symbol];
                    if (srv.action_badge) actionBadge = srv.action_badge;
                    if (srv.action_color) actionColor = srv.action_color;
                    if (srv.trailing_stop_loss) trailingSL = srv.trailing_stop_loss;
                    if (srv.rationale) actionReason = srv.rationale;

                    if (srv.action_code === 'EMERGENCY_SELL' || srv.action_code === 'EXIT_TRAILING_SL' || srv.action_code === 'CUT_LOSS' || srv.action_code === 'TREND_BREAKDOWN_SELL') {
                        if (!urgentAlerts.find(a => a.symbol === h.symbol)) {
                            atRiskCount++;
                            urgentAlerts.push({
                                symbol: h.symbol,
                                badge: srv.action_badge,
                                color: srv.action_color,
                                reason: srv.rationale,
                                action: srv.suggested_action_detail
                            });
                        }
                    }
                }

                const srvMeta = (window.PORTFOLIO_AUDIT_DATA && window.PORTFOLIO_AUDIT_DATA[h.symbol]) ? window.PORTFOLIO_AUDIT_DATA[h.symbol] : null;
                const taxLabel = (srvMeta && srvMeta.tax_status && srvMeta.tax_status !== 'Buy Date N/A')
                    ? `<div class="tax-tag">${srvMeta.tax_status}</div>`
                    : (h.buyDate ? `<div class="tax-tag">Bought ${h.buyDate}</div>` : '');

                rowsHtml += `
                    <tr class="portfolio-holding-row" data-symbol="${h.symbol}">
                        <td>
                            <div class="sym-name">${h.symbol}</div>
                            <div class="sub-text">${(srvMeta && srvMeta.sector) ? srvMeta.sector : 'Holding #' + (idx + 1)}</div>
                            ${taxLabel}
                        </td>
                        <td><b>${h.qty}</b></td>
                        <td>₹${h.buyPrice.toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                        <td>${cmpDisplay}</td>
                        <td>₹${invested.toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                        <td><b>₹${currentVal.toLocaleString('en-IN', {minimumFractionDigits: 2})}</b></td>
                        <td style="color:${dayColor}; font-weight:700;">${daySign}${dayPct.toFixed(2)}%</td>
                        <td style="color:${pnlColor}; font-weight:700;">${pnlSign}₹${pnl.toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                        <td style="color:${pnlColor}; font-weight:800; font-size:14px;">${pnlSign}${pnlPct.toFixed(2)}%</td>
                        <td><b style="color:#f59e0b;">₹${trailingSL.toLocaleString('en-IN', {minimumFractionDigits: 2})}</b></td>
                        <td>
                            <span class="cio-badge" style="color:${actionColor}; border-color:${actionColor};" onclick="openHoldingAuditModal('${h.symbol}', ${idx})" title="Click to view full institutional audit">
                                ${actionBadge} ℹ️
                            </span>
                        </td>
                        <td><button class="chart-btn" onclick="toggleCandleChart('${h.symbol}', this)">📈 Chart</button></td>
                        <td><button class="delete-holding-btn" onclick="deletePortfolioHolding(${idx})" title="Delete holding">🗑️</button></td>
                    </tr>
                `;
            });

            tbody.innerHTML = rowsHtml;

            // Update Urgent Alerts Banner
            const banner = document.getElementById('portUrgentAlertsBanner');
            if (banner) {
                if (urgentAlerts.length > 0) {
                    let bannerHtml = `
                        <div style="font-weight: 800; font-size: 14px; margin-bottom: 4px; display: flex; align-items: center; gap: 6px;">
                            ⚠️ <b>CIO Urgent Sell Warnings (${urgentAlerts.length} At Risk):</b>
                        </div>
                    `;
                    urgentAlerts.forEach(a => {
                        bannerHtml += `
                            <div style="margin-top: 6px; padding: 8px 12px; background: rgba(0,0,0,0.25); border-radius: 6px; border-left: 4px solid ${a.color};">
                                <b>${a.symbol}</b> &bull; <span style="color:${a.color}; font-weight:700;">${a.badge}</span>: ${a.reason}<br/>
                                <span style="color: #38bdf8; font-weight: 600;">👉 Suggested Action: ${a.action}</span>
                            </div>
                        `;
                    });
                    banner.innerHTML = bannerHtml;
                    banner.style.display = 'block';
                } else {
                    banner.style.display = 'none';
                }
            }

            const meta = window.PORTFOLIO_AUDIT_META;
            const concBanner = document.getElementById('portConcentrationBanner');
            if (concBanner) {
                if (meta && ((meta.concentration_alerts && meta.concentration_alerts.length > 0) || (meta.sector_allocation && meta.sector_allocation.length > 0))) {
                    const secPills = (meta.sector_allocation || []).slice(0, 5).map(s =>
                        `<span class="feed-pill"><b>${s.sector}</b> ${s.weight_pct}%</span>`
                    ).join(' ');
                    const concWarnings = (meta.concentration_alerts || []).map(w =>
                        `<div style="color:#fbbf24; margin-top:4px;">⚠️ ${w}</div>`
                    ).join('');
                    concBanner.innerHTML = `
                        <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px;">
                            <div><b>📊 Portfolio Allocation &amp; Risk Guardrails</b> (Diversification Score: <b style="color:#38bdf8;">${meta.diversification_score || '—'}/10</b>)</div>
                            <div style="display:flex; flex-wrap:wrap; gap:6px;">${secPills}</div>
                        </div>
                        ${concWarnings}
                    `;
                    concBanner.style.display = 'block';
                } else {
                    concBanner.style.display = 'none';
                }
            }

            // Fetch missing quotes silently once in background only when local Sync Daemon is online
            if (isDaemonOnline && missingQuotes.length > 0 && !isSyncingPortfolio && !_autoPortfolioQuoteSyncedOnce) {
                _autoPortfolioQuoteSyncedOnce = true;
                syncAllPortfolioQuotes(true);
            }

            const totalPnL = totalCurrentValue - totalInvested;
            const totalPnLPct = totalInvested > 0 ? ((totalPnL / totalInvested) * 100) : 0;
            const totalDayPnLPct = totalCurrentValue > 0 ? ((totalDayPnL / totalCurrentValue) * 100) : 0;

            const elInvested = document.getElementById('portTotalInvested');
            const elCurrent = document.getElementById('portCurrentValue');
            const elPnL = document.getElementById('portTotalPnL');
            const elPnLPct = document.getElementById('portTotalPnLPct');
            const elDayPnL = document.getElementById('portDayPnL');
            const elDayPnLPct = document.getElementById('portDayPnLPct');
            const elHealth = document.getElementById('portHealthScore');
            const elHealthSub = document.getElementById('portHealthSub');
            const elAtRisk = document.getElementById('portAtRiskCount');
            const elAtRiskSub = document.getElementById('portAtRiskSub');

            if (elInvested) elInvested.innerText = '₹' + totalInvested.toLocaleString('en-IN', {minimumFractionDigits: 2});
            if (elCurrent) elCurrent.innerText = '₹' + totalCurrentValue.toLocaleString('en-IN', {minimumFractionDigits: 2});
            
            if (elPnL) {
                elPnL.innerText = (totalPnL >= 0 ? '+' : '') + '₹' + totalPnL.toLocaleString('en-IN', {minimumFractionDigits: 2});
                elPnL.style.color = totalPnL >= 0 ? '#10b981' : '#ef4444';
            }
            if (elPnLPct) {
                elPnLPct.innerText = (totalPnL >= 0 ? '+' : '') + totalPnLPct.toFixed(2) + '% Overall';
                elPnLPct.style.color = totalPnL >= 0 ? '#10b981' : '#ef4444';
            }

            if (elDayPnL) {
                elDayPnL.innerText = (totalDayPnL >= 0 ? '+' : '') + '₹' + totalDayPnL.toLocaleString('en-IN', {minimumFractionDigits: 2});
                elDayPnL.style.color = totalDayPnL >= 0 ? '#10b981' : '#ef4444';
            }
            if (elDayPnLPct) {
                elDayPnLPct.innerText = (totalDayPnL >= 0 ? '+' : '') + totalDayPnLPct.toFixed(2) + '% Today';
                elDayPnLPct.style.color = totalDayPnL >= 0 ? '#10b981' : '#ef4444';
            }

            // Health Score & At Risk Indicators
            if (port.length > 0) {
                const healthyCount = port.length - atRiskCount;
                const healthScore = Math.max(1.0, Math.min(10.0, (healthyCount / port.length) * 10.0));
                if (elHealth) {
                    elHealth.innerText = healthScore.toFixed(1) + ' / 10';
                    elHealth.style.color = healthScore >= 8.0 ? '#38bdf8' : (healthScore >= 5.0 ? '#f59e0b' : '#ef4444');
                }
                if (elHealthSub) {
                    elHealthSub.innerText = healthScore >= 8.0 ? 'Institutional Grade' : (healthScore >= 5.0 ? 'Moderate Health' : 'Risk Elevated');
                    elHealthSub.style.color = healthScore >= 8.0 ? '#10b981' : (healthScore >= 5.0 ? '#f59e0b' : '#ef4444');
                }
                if (elAtRisk) {
                    elAtRisk.innerText = atRiskCount === 0 ? '0 At Risk' : atRiskCount + ' Require Exit';
                    elAtRisk.style.color = atRiskCount === 0 ? '#10b981' : '#ef4444';
                }
                if (elAtRiskSub) {
                    elAtRiskSub.innerText = atRiskCount === 0 ? 'Trailing Stops Intact' : 'Action Required!';
                    elAtRiskSub.style.color = atRiskCount === 0 ? 'var(--text-muted)' : '#ef4444';
                }
            }
        }

        function openHoldingAuditModal(sym, idx) {
            const port = getPortfolio();
            const h = port[idx];
            if (!h) return;

            const live = getLiveCMPForSymbol(sym);
            const cmp = live ? live.cmp : h.buyPrice;
            const invested = h.qty * h.buyPrice;
            const currentVal = h.qty * cmp;
            const pnl = currentVal - invested;
            const pnlPct = invested > 0 ? (pnl / invested) * 100 : 0;

            const prof = (typeof ENRICHED_PROFILES !== 'undefined' && ENRICHED_PROFILES[sym]) ? ENRICHED_PROFILES[sym] : null;
            const srv = (window.PORTFOLIO_AUDIT_DATA && window.PORTFOLIO_AUDIT_DATA[sym]) ? window.PORTFOLIO_AUDIT_DATA[sym] : null;

            const titleEl = document.getElementById('modalHoldingTitle');
            const subEl = document.getElementById('modalHoldingSub');
            const bodyEl = document.getElementById('modalHoldingBody');
            const modal = document.getElementById('holdingAuditModal');

            if (titleEl) titleEl.innerText = sym + ' • Institutional CIO Audit & Exit Advisory';
            if (subEl) subEl.innerText = 'Holding #' + (idx + 1) + ' | ' + h.qty + ' Shares | Bought @ ₹' + h.buyPrice.toFixed(2) + ' | Live CMP: ₹' + cmp.toFixed(2);

            let actionBadge = srv ? srv.action_badge : (pnlPct >= 35 ? '🟢 STRONG HOLD' : '🟢 HOLD');
            let actionColor = srv ? srv.action_color : '#10b981';
            let rationale = srv ? srv.rationale : (prof ? (prof.buy_entry_strategy || prof.strategy_exp || 'Structural posture intact.') : 'Trend structure intact with stop-loss protection active.');
            let actionDetail = srv ? srv.suggested_action_detail : ('Maintain position of ' + h.qty + ' shares with active structural floor.');
            let trailingSL = srv ? srv.trailing_stop_loss : (pnlPct >= 35 ? cmp * 0.88 : h.buyPrice * 0.88);
            let catalyst = srv && srv.news_catalyst ? srv.news_catalyst : 'Stable financial news flow with no critical governance warnings detected.';

            const ema20 = prof && prof.ema_20 ? ('₹' + prof.ema_20.toFixed(2)) : 'N/A';
            const ema50 = prof && prof.ema_50 ? ('₹' + prof.ema_50.toFixed(2)) : 'N/A';
            const ema200 = prof && prof.ema_200 ? ('₹' + prof.ema_200.toFixed(2)) : 'N/A';
            const rsi = prof && prof.rsi ? prof.rsi.toFixed(1) : '55.0';

            if (bodyEl) {
                bodyEl.innerHTML = `
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 16px;">
                        <div style="padding: 12px; background: rgba(255,255,255,0.03); border-radius: 8px; border: 1px solid var(--border);">
                            <div style="font-size: 11px; color: var(--text-muted);">Total P&amp;L Gain / Loss</div>
                            <div style="font-size: 18px; font-weight: 800; color: ${pnl >= 0 ? '#10b981' : '#ef4444'};">
                                ${pnl >= 0 ? '+' : ''}₹${pnl.toLocaleString('en-IN', {minimumFractionDigits: 2})} (${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}%)
                            </div>
                        </div>
                        <div style="padding: 12px; background: rgba(255,255,255,0.03); border-radius: 8px; border: 1px solid var(--border);">
                            <div style="font-size: 11px; color: var(--text-muted);">Dynamic Trailing Stop-Loss</div>
                            <div style="font-size: 18px; font-weight: 800; color: #f59e0b;">
                                ₹${trailingSL.toLocaleString('en-IN', {minimumFractionDigits: 2})}
                            </div>
                        </div>
                    </div>

                    <div style="margin-bottom: 16px; padding: 14px; background: rgba(0,0,0,0.2); border-radius: 8px; border-left: 4px solid ${actionColor};">
                        <div style="font-size: 11px; text-transform: uppercase; font-weight: 800; color: ${actionColor}; margin-bottom: 4px;">
                            🎯 CIO Recommendation: ${actionBadge}
                        </div>
                        <div style="font-size: 13px; line-height: 1.5; color: var(--text-heading); margin-bottom: 8px;">
                            ${rationale}
                        </div>
                        <div style="font-size: 12px; color: #38bdf8; font-weight: 600;">
                            👉 Executable Action: ${actionDetail}
                        </div>
                    </div>

                    <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px;">
                        <div style="padding: 8px; text-align: center; background: rgba(255,255,255,0.02); border-radius: 6px; border: 1px solid var(--border);">
                            <div style="font-size: 10px; color: var(--text-muted);">20-Day EMA</div>
                            <div style="font-size: 12px; font-weight: 700; color: var(--text-heading); margin-top: 3px;">${ema20}</div>
                        </div>
                        <div style="padding: 8px; text-align: center; background: rgba(255,255,255,0.02); border-radius: 6px; border: 1px solid var(--border);">
                            <div style="font-size: 10px; color: var(--text-muted);">50-Day EMA</div>
                            <div style="font-size: 12px; font-weight: 700; color: var(--text-heading); margin-top: 3px;">${ema50}</div>
                        </div>
                        <div style="padding: 8px; text-align: center; background: rgba(255,255,255,0.02); border-radius: 6px; border: 1px solid var(--border);">
                            <div style="font-size: 10px; color: var(--text-muted);">200-Day EMA</div>
                            <div style="font-size: 12px; font-weight: 700; color: var(--text-heading); margin-top: 3px;">${ema200}</div>
                        </div>
                        <div style="padding: 8px; text-align: center; background: rgba(255,255,255,0.02); border-radius: 6px; border: 1px solid var(--border);">
                            <div style="font-size: 10px; color: var(--text-muted);">Daily RSI</div>
                            <div style="font-size: 12px; font-weight: 700; color: #38bdf8; margin-top: 3px;">${rsi}</div>
                        </div>
                    </div>

                    <div style="padding: 12px; background: rgba(255,255,255,0.02); border-radius: 8px; border: 1px solid var(--border);">
                        <div style="font-size: 11px; font-weight: 700; color: var(--text-muted); margin-bottom: 4px;">📰 News Sentiment &amp; Event Catalyst:</div>
                        <div style="font-size: 12px; line-height: 1.5; color: var(--text-heading);">
                            ${catalyst}
                        </div>
                    </div>
                `;
            }

            if (modal) modal.style.display = 'flex';
        }

        function closeHoldingAuditModal(e) {
            const modal = document.getElementById('holdingAuditModal');
            if (modal) modal.style.display = 'none';
        }

        window.addEventListener('DOMContentLoaded', async () => {
            let currentTheme = 'dark';
            try {
                currentTheme = localStorage.getItem('stock_ai_theme') || 'dark';
            } catch (e) {}
            applyTheme(currentTheme);
            try {
                const savedMode = localStorage.getItem('stock_ai_port_strategy');
                const modeSel = document.getElementById('portStrategyMode');
                if (savedMode && modeSel) modeSel.value = savedMode;
            } catch (e) {}

            populateSectorFilter();
            renderPortfolio();

            const online = await checkDaemonStatus(false);
            if (online) {
                await syncPortfolioStorageWithServer();
                syncPortfolioAuditFromServer().then(() => renderPortfolio());
                refreshFeedHealthRibbon();
            }
            startAutoReadTimer();
            // Periodically ping daemon status every 45s
            setInterval(() => checkDaemonStatus(false), 45000);

            // Initialize SIP Calculator
            calcSipWealth(15000, 10, 10);
        });

        async function refreshFeedHealthRibbon() {
            const el = document.getElementById('feedHealthRibbon');
            if (!el) return;
            try {
                const res = await fetch('http://127.0.0.1:5005/api/feed_health');
                if (!res.ok) return;
                const fh = await res.json();
                if (!fh || !Array.isArray(fh.feeds)) return;
                const pills = fh.feeds.map(f =>
                    `<span class="feed-pill" title="${f.detail} • Updated: ${f.updated_at}"><span class="feed-dot" style="background:${f.color};"></span><b>${f.feed}:</b> ${f.status} (${f.age})</span>`
                ).join('');
                el.innerHTML = `<span class="feed-health-title">📡 Feeds (${fh.healthy_count}/${fh.total_feeds} Healthy):</span>` + pills;
            } catch (e) {}
        }

        // --- Telegram Modal Functions ---
        function openTelegramModal() {
            const modal = document.getElementById('telegramModal');
            if (modal) modal.style.display = 'flex';
        }

        function closeTelegramModal(event) {
            if (!event || event.target.id === 'telegramModal' || event.target.classList.contains('modal-close-btn') || event.target.tagName === 'BUTTON') {
                const modal = document.getElementById('telegramModal');
                if (modal) modal.style.display = 'none';
            }
        }

        // --- 1-Click Broker CSV Upload & Parser (Zerodha, Groww, Angel One, Upstox) ---
        function handleBrokerCsvUpload(input) {
            const file = input.files && input.files[0];
            if (!file) return;

            const reader = new FileReader();
            reader.onload = function(e) {
                try {
                    const text = e.target.result || '';
                    const rawLines = text.split(String.fromCharCode(10));
                    const lines = [];
                    for (let i = 0; i < rawLines.length; i++) {
                        const cleanLine = rawLines[i].split(String.fromCharCode(13)).join('').trim();
                        if (cleanLine.length > 0) {
                            lines.push(cleanLine);
                        }
                    }

                    if (lines.length < 2) {
                        alert('Uploaded CSV file appears empty or invalid.');
                        return;
                    }

                    const delim = lines[0].indexOf(';') !== -1 ? ';' : ',';
                    const rawHeaders = lines[0].split(delim);
                    const header = [];
                    for (let i = 0; i < rawHeaders.length; i++) {
                        header.push(rawHeaders[i].trim().toLowerCase().replace(/['"]/g, ''));
                    }

                    let symIdx = -1;
                    let qtyIdx = -1;
                    let priceIdx = -1;

                    for (let i = 0; i < header.length; i++) {
                        const h = header[i];
                        if (symIdx === -1 && (h.indexOf('symbol') !== -1 || h.indexOf('instrument') !== -1 || h.indexOf('ticker') !== -1 || h.indexOf('stock') !== -1 || h.indexOf('scrip') !== -1)) {
                            symIdx = i;
                        }
                        if (qtyIdx === -1 && (h.indexOf('qty') !== -1 || h.indexOf('quantity') !== -1 || h.indexOf('shares') !== -1)) {
                            qtyIdx = i;
                        }
                        if (priceIdx === -1 && (h.indexOf('avg') !== -1 || h.indexOf('cost') !== -1 || h.indexOf('buy') !== -1 || h.indexOf('price') !== -1)) {
                            priceIdx = i;
                        }
                    }

                    if (symIdx === -1 || qtyIdx === -1) {
                        alert('Could not automatically identify Symbol and Quantity columns in your CSV. Please check the header row.');
                        return;
                    }

                    const newHoldings = [];
                    let importedCount = 0;

                    for (let i = 1; i < lines.length; i++) {
                        const rawRow = lines[i].split(delim);
                        if (rawRow.length <= Math.max(symIdx, qtyIdx)) continue;

                        let rawSym = rawRow[symIdx].toUpperCase().replace('-EQ', '').replace('.NS', '').replace('NSE:', '').trim();
                        rawSym = rawSym.replace(/['"\s]/g, '');

                        const qtyStr = (rawRow[qtyIdx] || '0').replace(/,/g, '').trim();
                        const qty = parseFloat(qtyStr);

                        let price = 0.0;
                        if (priceIdx !== -1 && rawRow[priceIdx]) {
                            const priceStr = rawRow[priceIdx].replace(/,/g, '').replace('₹', '').replace('Rs', '').trim();
                            price = parseFloat(priceStr);
                        }

                        if (rawSym && !isNaN(qty) && qty > 0) {
                            let cmp = price;
                            if (window.PORTFOLIO_CMP_CACHE && window.PORTFOLIO_CMP_CACHE[rawSym]) {
                                cmp = window.PORTFOLIO_CMP_CACHE[rawSym];
                            }
                            newHoldings.push({'symbol': rawSym, 'qty': qty, 'buyPrice': (isNaN(price) || price <= 0) ? cmp : price, 'cmp': cmp > 0 ? cmp : price});
                            importedCount++;
                        }
                    }

                    if (importedCount > 0) {
                        savePortfolio(newHoldings);
                        showSyncToast('✅ Successfully imported ' + importedCount + ' holdings from broker CSV! Running AI Health Audit...');
                        syncAllPortfolioQuotes();
                    } else {
                        alert('No valid holdings could be parsed from the CSV file.');
                    }
                } catch (err) {
                    alert('Error parsing CSV file: ' + err.message);
                }
            };
            reader.readAsText(file);
            input.value = '';
        }

        // --- Smart SIP & Step-Up Compounding Calculator ---
        function onSipSliderChange() {
            const amt = parseFloat(document.getElementById('sipAmountSlider').value);
            const yrs = parseFloat(document.getElementById('sipYearsSlider').value);
            const step = parseFloat(document.getElementById('sipStepUpSlider').value);

            document.getElementById('sipAmountVal').innerText = '₹' + amt.toLocaleString('en-IN');
            document.getElementById('sipYearsVal').innerText = yrs + ' Years';
            document.getElementById('sipStepUpVal').innerText = step + '% / year';

            calcSipWealth(amt, yrs, step);
        }

        function setSipAmount(amt) {
            document.getElementById('sipAmountSlider').value = amt;
            onSipSliderChange();
        }

        function setSipYears(yrs) {
            document.getElementById('sipYearsSlider').value = yrs;
            onSipSliderChange();
        }

        function setSipStepUp(step) {
            document.getElementById('sipStepUpSlider').value = step;
            onSipSliderChange();
        }

        function adjustSipYears(delta) {
            const slider = document.getElementById('sipYearsSlider');
            if (!slider) return;
            let val = parseInt(slider.value, 10) + delta;
            val = Math.max(1, Math.min(30, val));
            slider.value = val;
            onSipSliderChange();
        }

        function adjustSipStepUp(delta) {
            const slider = document.getElementById('sipStepUpSlider');
            if (!slider) return;
            let val = parseInt(slider.value, 10) + delta;
            val = Math.max(0, Math.min(30, val));
            slider.value = val;
            onSipSliderChange();
        }

        function adjustSipAmount(delta) {
            const slider = document.getElementById('sipAmountSlider');
            if (!slider) return;
            let val = parseInt(slider.value, 10) + delta;
            val = Math.max(1000, Math.min(200000, val));
            slider.value = val;
            onSipSliderChange();
        }

        function formatIndianCurrency(num) {
            if (num >= 10000000) {
                return '₹' + (num / 10000000).toFixed(2) + ' Cr';
            } else if (num >= 100000) {
                return '₹' + (num / 100000).toFixed(2) + ' L';
            } else {
                return '₹' + Math.round(num).toLocaleString('en-IN');
            }
        }

        function calcSipWealth(monthlySip = 15000, years = 10, stepUpPct = 10) {
            let totalInvested = 0;
            let fdWealth = 0;
            let niftyWealth = 0;
            let alphaWealth = 0;

            const rFd = 0.07 / 12;
            const rNifty = 0.125 / 12;
            const rAlpha = 0.185 / 12;

            let curSip = monthlySip;
            let crorepatiYear = null;

            for (let y = 1; y <= years; y++) {
                for (let m = 1; m <= 12; m++) {
                    totalInvested += curSip;
                    fdWealth = (fdWealth + curSip) * (1 + rFd);
                    niftyWealth = (niftyWealth + curSip) * (1 + rNifty);
                    alphaWealth = (alphaWealth + curSip) * (1 + rAlpha);

                    if (!crorepatiYear && alphaWealth >= 10000000) {
                        crorepatiYear = y;
                    }
                }
                curSip = curSip * (1 + (stepUpPct / 100));
            }

            const elInvested = document.getElementById('sipTotalInvested');
            if (elInvested) elInvested.innerText = formatIndianCurrency(totalInvested);

            const elFd = document.getElementById('sipFdWealth');
            if (elFd) elFd.innerText = formatIndianCurrency(fdWealth);
            const elFdGain = document.getElementById('sipFdGain');
            if (elFdGain) elFdGain.innerText = 'Gain: +' + formatIndianCurrency(Math.max(0, fdWealth - totalInvested));

            const elNifty = document.getElementById('sipNiftyWealth');
            if (elNifty) elNifty.innerText = formatIndianCurrency(niftyWealth);
            const elNiftyGain = document.getElementById('sipNiftyGain');
            if (elNiftyGain) elNiftyGain.innerText = 'Gain: +' + formatIndianCurrency(Math.max(0, niftyWealth - totalInvested));

            const elAlpha = document.getElementById('sipAlphaWealth');
            if (elAlpha) elAlpha.innerText = formatIndianCurrency(alphaWealth);
            const elAlphaGain = document.getElementById('sipAlphaGain');
            if (elAlphaGain) elAlphaGain.innerText = 'Gain: +' + formatIndianCurrency(Math.max(0, alphaWealth - totalInvested));

            const elBonus = document.getElementById('sipAlphaBonus');
            if (elBonus) elBonus.innerText = '+' + formatIndianCurrency(Math.max(0, alphaWealth - niftyWealth));

            const elBadge = document.getElementById('sipMilestoneBadge');
            if (elBadge) {
                if (crorepatiYear) {
                    elBadge.innerText = `🏆 Crorepati Milestone: Year ${crorepatiYear}!`;
                    elBadge.style.background = '#16a34a';
                } else {
                    elBadge.innerText = `🎯 ₹1 Crore Target: ${years}Y Path`;
                    elBadge.style.background = '#0284c7';
                }
            }
        }

        // =====================================================================
        // INSTITUTIONAL ORDER BLOCK, LIQUIDITY & VOLUME PROFILE TERMINAL
        // =====================================================================
        let _obInitialized = false;
        let _obBoard = null;
        let _obChartCache = {};
        let _obCurrentDetail = null;
        let _obSelectedSymbol = '';
        let _obTimeframe = '5m';
        let _obFilter = 'all';
        let _obSectorFilter = '';
        let _obPrevPrices = {};
        let _obTimerId = null;
        let _obZoomStart = 0;
        let _obZoomEnd = -1;

        function _getObViewportBounds(total) {
            if (!total || total <= 0) return { sIdx: 0, eIdx: 0 };
            let sIdx = Math.max(0, _obZoomStart || 0);
            let eIdx = (_obZoomEnd >= 0 && _obZoomEnd < total) ? _obZoomEnd : (total - 1);
            if (eIdx - sIdx + 1 < Math.min(12, total)) {
                eIdx = Math.min(total - 1, sIdx + Math.min(12, total) - 1);
                sIdx = Math.max(0, eIdx - Math.min(12, total) + 1);
            }
            return { sIdx, eIdx };
        }

        function zoomObChart(factor, anchorFrac = 0.68) {
            const candles = (_obCurrentDetail && _obCurrentDetail.candles) || [];
            const n = candles.length;
            if (n < 12) return;
            const { sIdx, eIdx } = _getObViewportBounds(n);
            const curSpan = eIdx - sIdx + 1;
            const minSpan = Math.min(12, n);
            const newSpan = Math.max(minSpan, Math.min(n, Math.round(curSpan * factor)));
            const anchorIdx = sIdx + Math.round(anchorFrac * Math.max(1, curSpan - 1));
            let nextS = Math.round(anchorIdx - anchorFrac * (newSpan - 1));
            let nextE = nextS + newSpan - 1;
            if (nextS < 0) { nextS = 0; nextE = newSpan - 1; }
            if (nextE >= n) { nextE = n - 1; nextS = Math.max(0, nextE - newSpan + 1); }
            _obZoomStart = nextS;
            _obZoomEnd = nextE;
            drawObChartAndVolumeProfile(_obCurrentDetail);
        }

        function panObChart(stepBars) {
            const candles = (_obCurrentDetail && _obCurrentDetail.candles) || [];
            const n = candles.length;
            if (n < 2) return;
            const { sIdx, eIdx } = _getObViewportBounds(n);
            const span = eIdx - sIdx + 1;
            let nextS = Math.max(0, Math.min(n - span, sIdx + stepBars));
            _obZoomStart = nextS;
            _obZoomEnd = nextS + span - 1;
            drawObChartAndVolumeProfile(_obCurrentDetail);
        }

        function setObZoomLast(count) {
            const candles = (_obCurrentDetail && _obCurrentDetail.candles) || [];
            const n = candles.length;
            if (!n) return;
            const take = Math.max(Math.min(12, n), Math.min(n, count));
            _obZoomStart = Math.max(0, n - take);
            _obZoomEnd = n - 1;
            drawObChartAndVolumeProfile(_obCurrentDetail);
        }

        function resetObChartZoom() {
            _obZoomStart = 0;
            _obZoomEnd = -1;
            if (_obCurrentDetail) drawObChartAndVolumeProfile(_obCurrentDetail);
        }

        function observeObReveals() {
            const els = document.querySelectorAll('#view-order_block .ob-reveal');
            if (!els.length) return;
            if (!('IntersectionObserver' in window)) {
                els.forEach(el => el.classList.add('ob-in'));
                return;
            }
            const io = new IntersectionObserver(entries => {
                entries.forEach(en => {
                    if (en.isIntersecting) {
                        en.target.classList.add('ob-in');
                        io.unobserve(en.target);
                    }
                });
            }, { threshold: 0.05 });
            els.forEach(el => io.observe(el));
        }

        function initOrderBlockTerminal() {
            observeObReveals();
            if (!_obBoard && typeof ORDER_BLOCK_DATA !== 'undefined' && ORDER_BLOCK_DATA) {
                _obBoard = ORDER_BLOCK_DATA.board || {};
                const pre = ORDER_BLOCK_DATA.charts || {};
                Object.keys(pre).forEach(sym => { _obChartCache[sym] = pre[sym]; });
            }
            if (!_obBoard) _obBoard = {};

            if (!_obInitialized) {
                _obInitialized = true;
                const dl = document.getElementById('obStockDatalist');
                if (dl && typeof NSE_DATABASE !== 'undefined' && Array.isArray(NSE_DATABASE)) {
                    dl.innerHTML = NSE_DATABASE.slice(0, 800).map(item =>
                        `<option value="${item.symbol}">${item.symbol} — ${item.name || ''}</option>`
                    ).join('');
                }
                if (!_obTimerId) {
                    _obTimerId = setInterval(() => {
                        const panel = document.getElementById('view-order_block');
                        if (!document.hidden && panel && panel.style.display !== 'none' && isDaemonOnline) {
                            refreshOrderBlockLiveBoard(false);
                        }
                    }, 60000);
                }
            }

            renderOrderBlockAll();

            if (!_obSelectedSymbol) {
                const bulls = _obBoard.bullish_board || [];
                const bears = _obBoard.bearish_board || [];
                const firstSym = (bulls[0] && bulls[0].symbol) || (bears[0] && bears[0].symbol) || 'SBIN';
                selectOrderBlockStock(firstSym, _obTimeframe);
            } else if (_obCurrentDetail) {
                drawObChartAndVolumeProfile(_obCurrentDetail);
            }

            if (isDaemonOnline) {
                refreshOrderBlockLiveBoard(false);
            }
        }

        async function refreshOrderBlockLiveBoard(forceRefresh = false) {
            const btn = document.getElementById('obLiveSyncBtn');
            if (btn && forceRefresh) btn.innerText = '⏳ Syncing...';
            try {
                const controller = new AbortController();
                const tid = setTimeout(() => controller.abort(), 12000);
                const res = await fetch(`http://127.0.0.1:5005/api/order_block_board?refresh=${forceRefresh ? '1' : '0'}&_t=${Date.now()}`, {
                    cache: 'no-store',
                    signal: controller.signal
                });
                clearTimeout(tid);
                if (res.ok) {
                    const liveBoard = await res.json();
                    if (liveBoard && (liveBoard.bullish_board || liveBoard.bearish_board)) {
                        _obBoard = liveBoard;
                        renderOrderBlockAll();
                        if (_obSelectedSymbol) {
                            selectOrderBlockStock(_obSelectedSymbol, _obTimeframe, true);
                        }
                        if (forceRefresh) {
                            showSyncToast('✅ <b>OrderBlock Terminal Synced:</b> Live strength rankings, zones &amp; Market X-Ray updated!');
                        }
                    }
                }
            } catch (e) {
                if (forceRefresh) {
                    showSyncToast('ℹ️ <b>Offline Mode:</b> Showing latest embedded OrderBlock snapshot (start Sync Daemon on Port 5005 for 1-min live updates).');
                }
            } finally {
                if (btn) btn.innerText = '🔄 Live Sync Board';
                const fill = document.getElementById('obCountdownFill');
                if (fill) {
                    fill.style.animation = 'none';
                    void fill.offsetWidth;
                    fill.style.animation = 'obCountdownBar 60s linear infinite';
                }
            }
        }

        function setOrderBlockTimeframe(tf, btn) {
            _obTimeframe = tf || '5m';
            if (btn && btn.parentNode) {
                btn.parentNode.querySelectorAll('.ob-tf-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            }
            if (_obSelectedSymbol) {
                selectOrderBlockStock(_obSelectedSymbol, _obTimeframe, true);
            }
        }

        function setOrderBlockFilter(flt) {
            _obFilter = flt || 'all';
            renderObBoards();
        }

        function toggleObSectorFilter(sectorName) {
            _obSectorFilter = (_obSectorFilter === sectorName) ? '' : sectorName;
            const badge = document.getElementById('obActiveSectorBadge');
            if (badge) {
                if (_obSectorFilter) {
                    badge.style.display = 'inline-block';
                    badge.innerText = `Sector: ${_obSectorFilter} ✕`;
                } else {
                    badge.style.display = 'none';
                }
            }
            renderObSectors();
            renderObBoards();
        }

        function clearObSectorFilter() {
            _obSectorFilter = '';
            const badge = document.getElementById('obActiveSectorBadge');
            if (badge) badge.style.display = 'none';
            renderObSectors();
            renderObBoards();
        }

        function inspectTypedObSymbol() {
            const inp = document.getElementById('obSymbolSearchInput');
            const raw = (inp && inp.value ? inp.value : '').trim().toUpperCase().split(' ')[0];
            if (!raw) return;
            selectOrderBlockStock(raw, _obTimeframe, true);
        }

        function openOrderBlockFor(symbol) {
            const btn = document.getElementById('tabBtnOrderBlock');
            switchView('order_block', btn);
            selectOrderBlockStock(symbol, _obTimeframe, true);
        }

        function renderOrderBlockAll() {
            const b = _obBoard || {};
            const br = b.market_breadth || {};
            const elBias = document.getElementById('obKpiBias');
            const elCnt = document.getElementById('obKpiCounts');
            const elClk = document.getElementById('obKpiClock');
            if (elBias) elBias.innerText = br.bias_label || 'Neutral';
            if (elCnt) elCnt.innerText = `${br.bullish_count || 0} ▲ / ${br.bearish_count || 0} ▼`;
            if (elClk && b.timestamp) elClk.innerText = b.timestamp;

            const fillEl = document.getElementById('obBreadthFill');
            const bullLbl = document.getElementById('obBreadthBullLabel');
            const bearLbl = document.getElementById('obBreadthBearLabel');
            const biasPill = document.getElementById('obBreadthBiasPill');
            if (fillEl) fillEl.style.width = `${br.bullish_pct || 50}%`;
            if (bullLbl) bullLbl.innerText = `▲ ${br.bullish_count || 0} Bullish`;
            if (bearLbl) bearLbl.innerText = `▼ ${br.bearish_count || 0} Bearish`;
            if (biasPill) biasPill.innerText = `${br.bias_label || 'Balanced'} (${br.total_scanned || 0} Scanned)`;

            drawObXrayScatter();
            renderObSectors();
            renderObBoards();
            renderObJournalLog();
        }

        function renderObSectors() {
            const wrap = document.getElementById('obSectorBaskets');
            const sumLine = document.getElementById('obSectorSummaryLine');
            if (!wrap) return;
            const sectors = (_obBoard && _obBoard.sector_baskets) || [];
            if (!sectors.length) {
                wrap.innerHTML = '<div style="font-size:12px;color:var(--text-muted);">Run a live sync to populate sector baskets.</div>';
                return;
            }
            const lead = sectors[0];
            const lag = sectors[sectors.length - 1];
            if (sumLine && lead && lag) {
                sumLine.innerHTML = `Leading: <b style="color:#10b981;">${lead.sector} (${lead.avg_move_pct >= 0 ? '+' : ''}${lead.avg_move_pct}%)</b> &bull; Lagging: <b style="color:#ef4444;">${lag.sector} (${lag.avg_move_pct >= 0 ? '+' : ''}${lag.avg_move_pct}%)</b>`;
            }

            wrap.innerHTML = sectors.map(sec => {
                const isActive = _obSectorFilter === sec.sector;
                const col = sec.avg_move_pct >= 0 ? '#10b981' : '#ef4444';
                const sign = sec.avg_move_pct >= 0 ? '+' : '';
                const cells = (sec.cells || []).slice(0, 14).map(c =>
                    `<i title="${c.symbol}: ${c.pct >= 0 ? '+' : ''}${c.pct}%" style="background:${c.up ? '#10b981' : '#ef4444'};"></i>`
                ).join('');
                const safeSec = String(sec.sector || '').split("'").join('');
                return `
                    <div class="ob-sector-pill ${isActive ? 'active' : ''}" onclick="toggleObSectorFilter('${safeSec}')">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:4px; font-size:11.5px;">
                            <b style="color:var(--text-heading); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${sec.sector}</b>
                            <span style="color:${col}; font-weight:800;">${sign}${sec.avg_move_pct}%</span>
                        </div>
                        <div style="font-size:10px; color:var(--text-muted); margin-top:2px;">${sec.green_count}/${sec.total_count} green &bull; RVOL ${sec.avg_rvol || 1}x</div>
                        <div class="ob-mini-cells">${cells}</div>
                    </div>
                `;
            }).join('');
        }

        function drawObXrayScatter() {
            const canvas = document.getElementById('obXrayCanvas');
            if (!canvas) return;
            const ctx = canvas.getContext('2d');
            const width = canvas.width;
            const height = canvas.height;
            ctx.clearRect(0, 0, width, height);

            const dots = (_obBoard && _obBoard.market_xray_dots) || [];
            const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
            const padL = 36, padR = 24, padT = 18, padB = 28;
            const plotW = width - padL - padR;
            const plotH = height - padT - padB;
            const midX = padL + plotW / 2;

            // Background axes
            ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(15,23,42,0.10)';
            ctx.lineWidth = 1;
            ctx.strokeRect(padL, padT, plotW, plotH);

            ctx.beginPath();
            ctx.setLineDash([4, 4]);
            ctx.moveTo(midX, padT);
            ctx.lineTo(midX, padT + plotH);
            ctx.stroke();
            ctx.setLineDash([]);

            ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
            ctx.font = '10px sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText('0% Flat', midX, height - 8);
            ctx.fillText('◀ Strong Bearish Moves', padL + plotW * 0.22, height - 8);
            ctx.fillText('Strong Bullish Moves ▶', padL + plotW * 0.78, height - 8);

            if (!dots.length) {
                ctx.fillText('Market X-Ray populates on Live Sync', midX, padT + plotH / 2);
                return;
            }

            const maxPct = Math.max(4.0, ...dots.map(d => Math.abs(d.pct || 0)));
            const maxStr = Math.max(2.0, ...dots.map(d => d.strength || 0));
            const plotted = [];

            dots.forEach(d => {
                const pct = Number(d.pct || 0);
                const strength = Number(d.strength || 0);
                const cx = midX + (pct / maxPct) * (plotW * 0.46);
                const cy = padT + plotH - 12 - (Math.min(strength, maxStr) / maxStr) * (plotH - 26);
                const rad = d.is_pick ? 6.5 : (d.is_contender ? 5.0 : 3.6);
                let col = pct >= 0 ? '#10b981' : '#ef4444';
                if (d.event_risk) col = '#f59e0b';

                if (d.is_contender || d.is_pick) {
                    ctx.beginPath();
                    ctx.arc(cx, cy, rad + 4, 0, Math.PI * 2);
                    ctx.fillStyle = d.event_risk ? 'rgba(245,158,11,0.18)' : (pct >= 0 ? 'rgba(16,185,129,0.22)' : 'rgba(239,68,68,0.22)');
                    ctx.fill();
                }

                ctx.beginPath();
                ctx.arc(cx, cy, rad, 0, Math.PI * 2);
                ctx.fillStyle = col;
                ctx.fill();

                if (d.is_pick || d.symbol === _obSelectedSymbol) {
                    ctx.lineWidth = d.symbol === _obSelectedSymbol ? 2.5 : 1.6;
                    ctx.strokeStyle = d.symbol === _obSelectedSymbol ? '#38bdf8' : '#ffffff';
                    ctx.stroke();
                    ctx.font = 'bold 10px monospace';
                    ctx.fillStyle = isDark ? '#f8fafc' : '#0f172a';
                    ctx.fillText(d.symbol, cx, cy - rad - 4);
                }
                plotted.push({ x: cx, y: cy, r: rad + 5, d });
            });

            const tip = document.getElementById('obXrayTooltip');
            canvas.onmousemove = function(e) {
                const rect = canvas.getBoundingClientRect();
                const sx = (e.clientX - rect.left) * (width / rect.width);
                const sy = (e.clientY - rect.top) * (height / rect.height);
                const hit = plotted.find(p => Math.hypot(p.x - sx, p.y - sy) <= p.r);
                if (hit && tip) {
                    const dd = hit.d;
                    const pCol = dd.pct >= 0 ? '#10b981' : '#ef4444';
                    tip.innerHTML = `
                        <div><b>${dd.symbol}</b> <span style="color:var(--text-muted);">(${dd.sector})</span></div>
                        <div>Move: <b style="color:${pCol};">${dd.pct >= 0 ? '+' : ''}${dd.pct}%</b> &bull; Strength: <b>${dd.strength}x</b></div>
                        <div>Buy Vol: <b>${dd.buy_vol_pct}%</b> &bull; RVOL: <b style="color:#38bdf8;">${dd.rvol}x</b></div>
                        <div style="font-size:10px; color:#2dd4bf;">${dd.is_pick ? '⭐ TOP PICK' : (dd.event_risk ? '⚠️ Event Risk' : 'Click dot to load OB Chart')}</div>
                    `;
                    tip.style.left = (e.clientX + 12) + 'px';
                    tip.style.top = (e.clientY - 10) + 'px';
                    tip.style.display = 'block';
                } else if (tip) {
                    tip.style.display = 'none';
                }
            };
            canvas.onmouseleave = () => { if (tip) tip.style.display = 'none'; };
            canvas.onclick = function(e) {
                const rect = canvas.getBoundingClientRect();
                const sx = (e.clientX - rect.left) * (width / rect.width);
                const sy = (e.clientY - rect.top) * (height / rect.height);
                const hit = plotted.find(p => Math.hypot(p.x - sx, p.y - sy) <= p.r + 3);
                if (hit) {
                    selectOrderBlockStock(hit.d.symbol, _obTimeframe, true);
                }
            };
        }

        function _matchesObFilter(row) {
            if (_obSectorFilter && row.sector !== _obSectorFilter) return false;
            if (_obFilter === 'picks') return !!row.is_pick;
            if (_obFilter === 'retest') return String(row.ob_status || '').toLowerCase().includes('retest');
            if (_obFilter === 'vol_surge') return !!row.ob_volume_confirmed || Number(row.peak_rvol || 0) >= 1.5;
            return true;
        }

        function _buildBoardRowsHtml(rows, isBull) {
            return rows.map((r, idx) => {
                const prev = _obPrevPrices[r.symbol];
                let flashCls = '';
                if (typeof prev === 'number' && prev !== r.cmp) {
                    flashCls = r.cmp > prev ? 'ob-tick-up' : 'ob-tick-down';
                }
                _obPrevPrices[r.symbol] = r.cmp;
                const selCls = (r.symbol === _obSelectedSymbol) ? 'ob-selected' : '';
                const mvCol = Number(r.day_change_pct || 0) >= 0 ? '#10b981' : '#ef4444';
                const mvSign = Number(r.day_change_pct || 0) >= 0 ? '+' : '';
                const barPct = Math.min(100, Math.round((Number(r.strength_score || 0) / 3.0) * 100));
                const pickPill = r.is_pick
                    ? `<span style="background:${isBull ? '#065f46' : '#7f1d1d'}; color:${isBull ? '#34d399' : '#fca5a5'}; font-size:9.5px; padding:1px 6px; border-radius:4px; font-weight:800;">⭐ PICK</span>`
                    : `<span style="font-size:10.5px; color:var(--text-muted);">${r.rank_str || ('#' + (idx + 1))}</span>`;
                const volBadge = Number(r.peak_rvol || 1) >= 1.8
                    ? `<span style="color:#fbbf24; font-weight:800;">⚡ ${r.peak_rvol}x</span>`
                    : `${r.peak_rvol || r.rvol || 1}x`;

                return `
                    <tr class="ob-row ${flashCls} ${selCls}" data-symbol="${r.symbol}" onclick="selectOrderBlockStock('${r.symbol}', _obTimeframe, true)">
                        <td>
                            <div style="font-weight:800; color:var(--text-heading);">#${idx + 1}</div>
                            ${pickPill}
                        </td>
                        <td>
                            <div class="sym-name">${r.symbol}</div>
                            <div class="sub-text">${r.sector || ''}</div>
                        </td>
                        <td>
                            <b style="color:${isBull ? '#10b981' : '#ef4444'};">${Number(r.strength_score || 0).toFixed(2)}x</b>
                            <div class="ob-strength-bar"><i style="width:${barPct}%; background:${isBull ? '#10b981' : '#ef4444'};"></i></div>
                        </td>
                        <td>
                            <b>₹${Number(r.cmp || 0).toLocaleString('en-IN', {minimumFractionDigits: 2})}</b>
                            <div class="sub-text" style="color:${mvCol}; font-weight:700;">${mvSign}${Number(r.day_change_pct || 0).toFixed(2)}%</div>
                        </td>
                        <td>
                            <div style="font-weight:700; color:${isBull ? '#34d399' : '#f87171'};">Z: ₹${r.zone_level}</div>
                            <div class="sub-text">${r.ob_status || 'OB Zone'} ${r.ob_volume_confirmed ? '• Vol✓' : ''}</div>
                        </td>
                        <td>
                            <div>Buy: <b style="color:${Number(r.buy_vol_pct || 50) >= 58 ? '#10b981' : '#f59e0b'};">${r.buy_vol_pct || 50}%</b></div>
                            <div class="sub-text">RVOL: ${volBadge}</div>
                        </td>
                    </tr>
                `;
            }).join('') || '<tr><td colspan="6" style="text-align:center; color:var(--text-muted); padding:18px;">No matching setups for current filter.</td></tr>';
        }

        function renderObBoards() {
            const bulls = ((_obBoard && _obBoard.bullish_board) || []).filter(_matchesObFilter);
            const bears = ((_obBoard && _obBoard.bearish_board) || []).filter(_matchesObFilter);
            const surges = ((_obBoard && _obBoard.volume_surges_board) || []).filter(r => !_obSectorFilter || r.sector === _obSectorFilter);

            const bullTb = document.getElementById('obBullishBoardTbody');
            const bearTb = document.getElementById('obBearishBoardTbody');
            const surfTb = document.getElementById('obVolumeSurgesTbody');
            const bBadge = document.getElementById('obBullCountBadge');
            const brBadge = document.getElementById('obBearCountBadge');

            if (bullTb) bullTb.innerHTML = _buildBoardRowsHtml(bulls, true);
            if (bearTb) bearTb.innerHTML = _buildBoardRowsHtml(bears, false);
            if (bBadge) bBadge.innerText = `${bulls.length} Setups`;
            if (brBadge) brBadge.innerText = `${bears.length} Setups`;

            if (surfTb) {
                surfTb.innerHTML = surges.map(s => {
                    const chgCol = Number(s.day_change_pct || 0) >= 0 ? '#10b981' : '#ef4444';
                    const buyCol = Number(s.buy_vol_pct || 50) >= 60 ? '#10b981' : (Number(s.buy_vol_pct || 50) <= 40 ? '#ef4444' : '#38bdf8');
                    return `
                        <tr class="ob-row ${s.symbol === _obSelectedSymbol ? 'ob-selected' : ''}" onclick="selectOrderBlockStock('${s.symbol}', _obTimeframe, true)">
                            <td><div class="sym-name">${s.symbol}</div><div class="sub-text">${s.sector || ''}</div></td>
                            <td><b>₹${Number(s.cmp || 0).toFixed(2)}</b> <span style="color:${chgCol}; font-weight:700;">(${Number(s.day_change_pct || 0) >= 0 ? '+' : ''}${Number(s.day_change_pct || 0).toFixed(2)}%)</span></td>
                            <td><b style="color:${buyCol};">${s.buy_vol_pct || 50}%</b> <span class="sub-text">(U/D ${s.up_down_vol_ratio || 1}x)</span></td>
                            <td><b style="color:#fbbf24;">${s.peak_rvol || s.rvol || 1}x</b></td>
                            <td><b style="color:#38bdf8;">₹${s.poc_price || s.cmp}</b></td>
                            <td class="sub-text" style="color:${s.latest_big_player ? '#fbbf24' : 'var(--text-muted)'};">${s.latest_big_player || 'Volume Spike Watch'}</td>
                        </tr>
                    `;
                }).join('') || '<tr><td colspan="6" style="text-align:center; color:var(--text-muted); padding:16px;">No volume spikes cached yet.</td></tr>';
            }
        }

        async function selectOrderBlockStock(symbol, tf = '5m', tryNetwork = true) {
            const sym = String(symbol || 'SBIN').trim().toUpperCase();
            _obSelectedSymbol = sym;
            _obTimeframe = tf || '5m';
            _obZoomStart = 0;
            _obZoomEnd = -1;
            renderObBoards();
            drawObXrayScatter();

            const titleEl = document.getElementById('obChartTitle');
            const subEl = document.getElementById('obChartSubtitle');
            if (titleEl) titleEl.innerText = `🧱 ${sym} • Loading ${_obTimeframe.toUpperCase()} Order Block & Volume Profile...`;

            let detail = null;
            let fallbackNotice = '';
            const cacheKey = `${sym}_${_obTimeframe}`;
            if (_obChartCache[cacheKey] && _obChartCache[cacheKey].candles && _obChartCache[cacheKey].candles.length) {
                detail = _obChartCache[cacheKey];
            }
            if (tryNetwork && isDaemonOnline) {
                try {
                    const controller = new AbortController();
                    const tid = setTimeout(() => controller.abort(), 9000);
                    const res = await fetch(`http://127.0.0.1:5005/api/order_block?symbol=${encodeURIComponent(sym)}&tf=${encodeURIComponent(_obTimeframe)}&_t=${Date.now()}`, {
                        cache: 'no-store',
                        signal: controller.signal
                    });
                    clearTimeout(tid);
                    if (res.ok) {
                        const netDetail = await res.json();
                        if (netDetail && netDetail.candles && netDetail.candles.length) {
                            detail = netDetail;
                            _obChartCache[cacheKey] = netDetail;
                            if (_obTimeframe === '5m') _obChartCache[sym] = netDetail;
                        }
                    }
                } catch (e) {}
            }

            if (!detail) {
                const base5m = _obChartCache[`${sym}_5m`] || _obChartCache[sym];
                if (base5m && Array.isArray(base5m.candles) && base5m.candles.length) {
                    detail = base5m;
                    if (_obTimeframe !== '5m') {
                        fallbackNotice = ` • Showing real 5M data (start Sync Daemon :5005 for ${_obTimeframe.toUpperCase()} candles)`;
                    }
                } else {
                    detail = _buildFallbackOrderBlockChart(sym, _obTimeframe);
                    fallbackNotice = ' • Offline Telemetry Snapshot (click live daemon sync for full candles)';
                }
            }
            _obCurrentDetail = detail;

            if (titleEl) {
                const sCol = detail.side === 'BULLISH' ? '#10b981' : '#ef4444';
                const tfShown = String(detail.timeframe || _obTimeframe).toUpperCase();
                titleEl.innerHTML = `🧱 ${detail.symbol} &bull; <span style="color:${sCol};">${detail.side}</span> Order Block &amp; Volume Profile (${tfShown})`;
            }
            if (subEl) {
                subEl.innerText = `Z: ₹${detail.zone_level} | POC: ₹${detail.poc_price} | Buy Vol: ${detail.buy_vol_pct}% | Peak RVOL: ${detail.peak_rvol}x${fallbackNotice}`;
            }

            drawObChartAndVolumeProfile(detail);
            renderObInspector(detail);
        }

        function _buildFallbackOrderBlockChart(sym, tf) {
            const allRows = (_obBoard && (_obBoard.bullish_board || []).concat(_obBoard.bearish_board || [])) || [];
            const match = allRows.find(r => r.symbol === sym) || {};
            const live = getLiveCMPForSymbol(sym);
            const cmp = Number(match.cmp || (live && live.cmp) || 0);
            const obLow = Number(match.ob_low || (cmp ? (cmp * 0.99).toFixed(2) : 0));
            const obHigh = Number(match.ob_high || (cmp ? (cmp * 0.995).toFixed(2) : 0));
            const poc = Number(match.poc_price || cmp);
            const stopLvl = Number(match.invalidation || (cmp ? (cmp * 0.982).toFixed(2) : 0));
            const t1Lvl = Number(match.target_1 || (cmp ? (cmp * 1.02).toFixed(2) : 0));
            const t2Lvl = Number(match.target_2 || (cmp ? (cmp * 1.04).toFixed(2) : 0));
            return {
                ...match,
                is_telemetry_only: true,
                symbol: sym,
                name: match.name || sym,
                sector: match.sector || 'Equities',
                timeframe: tf,
                cmp,
                day_change_pct: Number(match.day_change_pct || (live && live.change_pct) || 0),
                side: match.side || 'BULLISH',
                strength_score: Number(match.strength_score || 0),
                latest_vwap: Number(match.latest_vwap || cmp),
                vwap_aligned: match.vwap_aligned !== undefined ? match.vwap_aligned : true,
                rvol: Number(match.rvol || 1.0),
                peak_rvol: Number(match.peak_rvol || 1.0),
                buy_vol_pct: Number(match.buy_vol_pct || 50.0),
                up_down_vol_ratio: Number(match.up_down_vol_ratio || 1.0),
                poc_price: poc,
                vah: Number(match.vah || cmp),
                val: Number(match.val || cmp),
                zone_level: Number(match.zone_level || cmp),
                ob_low: obLow,
                ob_high: obHigh,
                ob_status: match.ob_status || 'Level Summary',
                invalidation: stopLvl,
                target_1: t1Lvl,
                target_2: t2Lvl,
                rr_ratio: match.rr_ratio || '1 : 2.0',
                risk_per_share: Number(match.risk_per_share || Math.max(0.5, Math.abs(cmp - stopLvl)).toFixed(2)),
                sparkline: [],
                candles: [],
                volume_profile: { poc_price: poc, buckets: [] },
                bullish_obs: match.side !== 'BEARISH' ? [{ direction: 'BULLISH', ob_idx: 0, ob_low: obLow, ob_high: obHigh, is_active: true, status: match.ob_status || 'Active OB' }] : [],
                bearish_obs: match.side === 'BEARISH' ? [{ direction: 'BEARISH', ob_idx: 0, ob_low: obLow, ob_high: obHigh, is_active: true, status: match.ob_status || 'Active OB' }] : [],
                liquidity_lines: [
                    { label: 'R1 / Target 1', price: t1Lvl, kind: 'resistance' },
                    { label: 'Stop / Invalidation', price: stopLvl, kind: 'support' },
                ].filter(l => l.price > 0),
                sweeps: [],
                big_player_events: [],
            };
        }

        function drawObChartAndVolumeProfile(detail) {
            const canvas = document.getElementById('obChartCanvas');
            if (!canvas || !detail) return;
            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            const logicalW = Math.max(540, Math.round(canvas.clientWidth || 900));
            const logicalH = 480;
            if (canvas.width !== Math.round(logicalW * dpr) || canvas.height !== Math.round(logicalH * dpr)) {
                canvas.width = Math.round(logicalW * dpr);
                canvas.height = Math.round(logicalH * dpr);
            }
            const ctx = canvas.getContext('2d');
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            const width = logicalW;
            const height = logicalH;
            const candles = Array.isArray(detail.candles) ? detail.candles : [];
            const isDark = document.documentElement.getAttribute('data-theme') !== 'light';

            if (!candles.length) {
                const zoomBadge0 = document.getElementById('obZoomBadge');
                if (zoomBadge0) zoomBadge0.innerText = 'Telemetry Mode';
                ctx.clearRect(0, 0, width, height);
                ctx.fillStyle = isDark ? 'rgba(15, 23, 42, 0.85)' : '#f8fafc';
                ctx.fillRect(0, 0, width, height);
                const levels = [
                    { label: `Target 2`, price: Number(detail.target_2 || 0), color: '#10b981' },
                    { label: `Target 1 / R1`, price: Number(detail.target_1 || 0), color: '#f59e0b' },
                    { label: `CMP`, price: Number(detail.cmp || 0), color: '#38bdf8' },
                    { label: `Huge-Vol POC`, price: Number(detail.poc_price || 0), color: '#06b6d4' },
                    { label: `Order Block Zone Z`, price: Number(detail.zone_level || 0), color: '#14b8a6' },
                    { label: `Stop Invalidation`, price: Number(detail.invalidation || 0), color: '#ef4444' },
                ].filter(l => l.price > 0).sort((a, b) => b.price - a.price);
                const minL = levels.length ? Math.min(...levels.map(l => l.price)) * 0.992 : 0;
                const maxL = levels.length ? Math.max(...levels.map(l => l.price)) * 1.008 : 100;
                const mapY = p => 56 + (height - 96) * (1 - ((p - minL) / Math.max(maxL - minL, 1e-6)));
                ctx.fillStyle = isDark ? '#e2e8f0' : '#0f172a';
                ctx.font = 'bold 13px sans-serif';
                ctx.fillText(`${detail.symbol} — Live Institutional Level Map (${detail.side})`, 24, 30);
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '11px sans-serif';
                ctx.fillText(`Real-time level summary (start Sync Daemon on Port 5005 for full ${String(detail.timeframe || '5M').toUpperCase()} candle bars on this rank)`, 24, 48);
                levels.forEach(lv => {
                    const y = mapY(lv.price);
                    ctx.strokeStyle = lv.color;
                    ctx.lineWidth = 1.6;
                    ctx.setLineDash([6, 4]);
                    ctx.beginPath(); ctx.moveTo(24, y); ctx.lineTo(width - 140, y); ctx.stroke();
                    ctx.setLineDash([]);
                    ctx.fillStyle = lv.color;
                    ctx.font = 'bold 11px monospace';
                    ctx.fillText(`${lv.label}: ₹${lv.price.toFixed(2)}`, 28, y - 5);
                });
                const tipEl = document.getElementById('obChartTooltip');
                if (tipEl) tipEl.innerText = `Buy Vol: ${detail.buy_vol_pct}% | Peak RVOL: ${detail.peak_rvol}x | POC: ₹${detail.poc_price} | Stop: ₹${detail.invalidation}`;
                canvas.onwheel = null;
                canvas.onmousedown = null;
                return;
            }

            const totalN = candles.length;
            const { sIdx, eIdx } = _getObViewportBounds(totalN);
            const vis = candles.slice(sIdx, eIdx + 1);
            const isZoomed = vis.length < totalN;
            const zoomBadge = document.getElementById('obZoomBadge');
            if (zoomBadge) {
                zoomBadge.innerText = `Bars ${sIdx + 1}–${eIdx + 1} / ${totalN} (${vis.length})`;
                zoomBadge.style.color = isZoomed ? '#2dd4bf' : 'var(--text-muted)';
            }

            let minP = Infinity, maxP = -Infinity, maxVol = 1;
            let minCvd = Infinity, maxCvd = -Infinity;
            vis.forEach(c => {
                if (c.low < minP) minP = c.low;
                if (c.high > maxP) maxP = c.high;
                if (c.volume > maxVol) maxVol = c.volume;
                if (c.cvd < minCvd) minCvd = c.cvd;
                if (c.cvd > maxCvd) maxCvd = c.cvd;
            });
            const visMid = (minP + maxP) / 2 || 1;
            if (!isZoomed) {
                (detail.liquidity_lines || []).forEach(l => {
                    if (l.price > 0 && Math.abs(l.price - visMid) / visMid <= 0.10) {
                        minP = Math.min(minP, l.price);
                        maxP = Math.max(maxP, l.price);
                    }
                });
                if (detail.invalidation > 0 && Math.abs(detail.invalidation - visMid) / visMid <= 0.10) {
                    minP = Math.min(minP, detail.invalidation);
                    maxP = Math.max(maxP, detail.invalidation);
                }
            } else {
                // Keep zoomed scale focused on visible candles + nearby active setup zone
                if (detail.ob_low > 0 && detail.ob_high > 0 && Math.abs(detail.zone_level - visMid) / visMid <= 0.035) {
                    minP = Math.min(minP, detail.ob_low);
                    maxP = Math.max(maxP, detail.ob_high);
                }
            }
            const pad = (maxP - minP) * 0.09 || 1;
            minP -= pad; maxP += pad;

            const padL = 12, padR = 148, padT = 18, padB = 18;
            const xAxisH = 20;
            const chartW = width - padL - padR;
            const chartH = height - padT - padB - xAxisH;
            const priceH = chartH * 0.72;
            const xAxisY = padT + priceH + 14;
            const volTop = padT + priceH + xAxisH + 8;
            const volH = Math.max(64, height - padB - volTop);
            const vpW = 64;
            const candleWTotal = chartW - vpW - 10;
            const slot = candleWTotal / vis.length;
            const cWidth = Math.max(2, Math.min(18, slot * 0.68));

            const pY = p => padT + priceH - ((p - minP) / Math.max(maxP - minP, 1e-6)) * priceH;
            const vH = v => (v / maxVol) * (volH - 12);
            const cvdY = v => volTop + volH - ((v - minCvd) / Math.max(maxCvd - minCvd, 1)) * (volH - 14);

            // Dynamic Volume Profile bins across visible window so zooming reveals local accumulation/distribution shelves
            function buildVisibleVP(sliceCandles, loBound, hiBound) {
                const bins = 22;
                const step = Math.max((hiBound - loBound) / bins, 1e-4);
                const buyBins = new Array(bins).fill(0);
                const sellBins = new Array(bins).fill(0);
                sliceCandles.forEach(c => {
                    const vol = Number(c.volume || 0);
                    if (vol <= 0) return;
                    const bf = Math.max(0.05, Math.min(0.95, Number(c.buy_pct || 50) / 100));
                    const b0 = Math.max(0, Math.min(bins - 1, Math.floor((c.low - loBound) / step)));
                    const b1 = Math.max(0, Math.min(bins - 1, Math.floor((c.high - loBound) / step)));
                    const cnt = Math.max(1, b1 - b0 + 1);
                    for (let b = b0; b <= b1; b++) {
                        buyBins[b] += (vol / cnt) * bf;
                        sellBins[b] += (vol / cnt) * (1 - bf);
                    }
                });
                let maxTot = 0, pocIdx = 0;
                const out = [];
                for (let b = 0; b < bins; b++) {
                    const t = buyBins[b] + sellBins[b];
                    if (t > maxTot) { maxTot = t; pocIdx = b; }
                    out.push({ low: loBound + b * step, high: loBound + (b + 1) * step, buy_vol: buyBins[b], sell_vol: sellBins[b], total: t, is_poc: false });
                }
                if (out[pocIdx]) out[pocIdx].is_poc = true;
                return { buckets: out, maxTot: Math.max(maxTot, 1), pocPrice: (out[pocIdx] ? (out[pocIdx].low + out[pocIdx].high) / 2 : detail.poc_price) };
            }
            const visVP = isZoomed ? buildVisibleVP(vis, minP, maxP) : null;

            function paint(activeLocalIdx = -1) {
                ctx.clearRect(0, 0, width, height);

                // Grid & price labels
                ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.06)';
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '10px monospace';
                ctx.textAlign = 'left';
                for (let g = 0; g <= 5; g++) {
                    const p = minP + (maxP - minP) * (g / 5);
                    const y = pY(p);
                    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + candleWTotal + vpW + 6, y); ctx.stroke();
                    ctx.fillText('₹' + p.toFixed(2), padL + candleWTotal + vpW + 10, y + 3);
                }

                // Bottom X-axis Timestamp Ticks
                const tickStep = Math.max(1, Math.ceil(vis.length / 6));
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '10px monospace';
                ctx.textAlign = 'center';
                for (let i = 0; i < vis.length; i += tickStep) {
                    const tx = padL + i * slot + slot / 2;
                    const rawT = String(vis[i].time || '');
                    const shortT = rawT.length >= 16 ? rawT.slice(5, 16) : rawT;
                    ctx.fillText(shortT, tx, xAxisY);
                }
                ctx.textAlign = 'left';

                // Helper: De-collided pill label renderer so level labels NEVER overlap each other or blind candles
                const usedLabelYs = [];
                function drawDeCollidedTag(text, targetY, color, xOffset = padL + 6) {
                    if (targetY < padT - 4 || targetY > padT + priceH + 4) return;
                    let ty = Math.max(padT + 10, Math.min(padT + priceH - 6, targetY - 4));
                    for (let attempt = 0; attempt < 6; attempt++) {
                        if (!usedLabelYs.some(u => Math.abs(u - ty) < 15)) break;
                        ty = (ty + 15 <= padT + priceH - 4) ? ty + 15 : ty - 15;
                    }
                    usedLabelYs.push(ty);
                    ctx.font = 'bold 9.5px sans-serif';
                    const tw = ctx.measureText(text).width;
                    ctx.fillStyle = isDark ? 'rgba(15, 23, 42, 0.88)' : 'rgba(255, 255, 255, 0.92)';
                    ctx.fillRect(xOffset - 3, ty - 10, tw + 6, 13);
                    ctx.strokeStyle = color;
                    ctx.lineWidth = 0.8;
                    ctx.strokeRect(xOffset - 3, ty - 10, tw + 6, 13);
                    ctx.fillStyle = color;
                    ctx.fillText(text, xOffset, ty);
                }

                // Clip price plot area neatly
                ctx.save();
                ctx.beginPath();
                ctx.rect(padL, padT, candleWTotal, priceH);
                ctx.clip();

                // FVG Displacement Zones
                (detail.fvgs || []).forEach(fvg => {
                    const localStart = (fvg.start_idx || 0) - sIdx;
                    const localEnd = localStart + 14;
                    if (localEnd < 0 || localStart >= vis.length) return;
                    const x0 = padL + Math.max(0, localStart) * slot;
                    const x1 = padL + Math.min(vis.length, localEnd) * slot;
                    const y1 = pY(fvg.high), y2 = pY(fvg.low);
                    ctx.fillStyle = fvg.type === 'BULLISH_FVG' ? 'rgba(20, 184, 166, 0.13)' : 'rgba(244, 63, 94, 0.12)';
                    ctx.fillRect(x0, Math.min(y1, y2), Math.max(6, x1 - x0), Math.max(3, Math.abs(y2 - y1)));
                });

                // Order Block Zones (Active emerald/rose + de-collided tag)
                const drawOBBox = (ob, isBull) => {
                    const localIdx = (ob.ob_idx || 0) - sIdx;
                    if (ob.ob_high < minP || ob.ob_low > maxP) return;
                    const startX = padL + Math.max(0, localIdx) * slot;
                    const endX = padL + candleWTotal;
                    if (endX <= startX) return;
                    const yTop = pY(ob.ob_high);
                    const yBot = pY(ob.ob_low);
                    const bh = Math.max(5, Math.abs(yBot - yTop));
                    const boxY = Math.min(yTop, yBot);
                    ctx.fillStyle = isBull ? 'rgba(16, 185, 129, 0.22)' : 'rgba(239, 68, 68, 0.20)';
                    ctx.fillRect(startX, boxY, endX - startX, bh);
                    if (ob.is_active) {
                        ctx.strokeStyle = isBull ? '#10b981' : '#ef4444';
                        ctx.lineWidth = 1.4;
                        ctx.strokeRect(startX, boxY, endX - startX, bh);
                    }
                };
                (detail.bullish_obs || []).forEach(ob => drawOBBox(ob, true));
                (detail.bearish_obs || []).forEach(ob => drawOBBox(ob, false));

                // Liquidity Lines & Invalidation
                (detail.liquidity_lines || []).forEach(ll => {
                    if (ll.price < minP || ll.price > maxP) return;
                    const y = pY(ll.price);
                    ctx.save();
                    ctx.setLineDash([5, 4]);
                    ctx.strokeStyle = ll.kind === 'resistance' ? '#f59e0b' : (ll.kind === 'support' ? '#ef4444' : '#d97706');
                    ctx.lineWidth = 1.25;
                    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + candleWTotal, y); ctx.stroke();
                    ctx.restore();
                });

                // Candlesticks inside clipped plot
                for (let i = 0; i < vis.length; i++) {
                    const c = vis[i];
                    const x = padL + i * slot + slot / 2;
                    const isBull = c.close >= c.open;
                    const col = isBull ? '#10b981' : '#ef4444';
                    ctx.strokeStyle = col;
                    ctx.lineWidth = isZoomed ? 1.4 : 1.1;
                    ctx.beginPath(); ctx.moveTo(x, pY(c.high)); ctx.lineTo(x, pY(c.low)); ctx.stroke();
                    const yO = pY(c.open), yC = pY(c.close);
                    ctx.fillStyle = col;
                    ctx.fillRect(x - cWidth / 2, Math.min(yO, yC), cWidth, Math.max(1.8, Math.abs(yC - yO)));
                }

                // Dashed VWAP curve
                ctx.save();
                ctx.setLineDash([4, 3]);
                ctx.strokeStyle = '#c084fc';
                ctx.lineWidth = 1.6;
                ctx.beginPath();
                vis.forEach((c, idx) => {
                    const x = padL + idx * slot + slot / 2;
                    const y = pY(c.vwap);
                    if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                });
                ctx.stroke();
                ctx.restore();

                // Big-Player RVOL >= 1.8x Stars
                (detail.big_player_events || []).forEach(ev => {
                    const loc = ev.index - sIdx;
                    if (loc >= 0 && loc < vis.length) {
                        const x = padL + loc * slot + slot / 2;
                        const y = ev.side === 'BUY_SURGE' ? pY(ev.low) + 12 : pY(ev.high) - 7;
                        ctx.fillStyle = ev.side === 'BUY_SURGE' ? '#10b981' : (ev.side === 'SELL_SURGE' ? '#ef4444' : '#fbbf24');
                        ctx.font = 'bold 12px sans-serif';
                        ctx.textAlign = 'center';
                        ctx.fillText('★', x, y);
                    }
                });

                ctx.restore(); // end price plot clip

                // Draw de-collided horizontal line tags & primary OB tag outside clip cleanly
                (detail.liquidity_lines || []).forEach(ll => {
                    if (ll.price >= minP && ll.price <= maxP) {
                        const lCol = ll.kind === 'resistance' ? '#f59e0b' : (ll.kind === 'support' ? '#ef4444' : '#d97706');
                        drawDeCollidedTag(`${ll.label} ₹${ll.price}`, pY(ll.price), lCol, padL + 6);
                    }
                });
                const actOBs = [
                    ...(detail.bullish_obs || []).filter(b => b.is_active).slice(-1).map(b => ({ ...b, _bull: true })),
                    ...(detail.bearish_obs || []).filter(b => b.is_active).slice(-1).map(b => ({ ...b, _bull: false })),
                ];
                actOBs.forEach(ob => {
                    if (ob.ob_high >= minP && ob.ob_low <= maxP) {
                        drawDeCollidedTag(`${ob._bull ? 'Bull OB' : 'Bear OB'} ₹${ob.ob_low}–${ob.ob_high}`, pY(ob.ob_high), ob._bull ? '#34d399' : '#f87171', padL + 6);
                    }
                });

                // Right-Side Horizontal Volume Profile (Split Buying vs Selling Vol + POC Shelf + 70% Value Area)
                const vpX0 = padL + candleWTotal + 8;
                if (!isZoomed && detail.vah > 0 && detail.val > 0 && detail.vah > detail.val) {
                    const vaTop = Math.max(padT, pY(detail.vah));
                    const vaBot = Math.min(padT + priceH, pY(detail.val));
                    if (vaBot > vaTop) {
                        ctx.fillStyle = isDark ? 'rgba(56, 189, 248, 0.08)' : 'rgba(2, 132, 199, 0.08)';
                        ctx.fillRect(vpX0, vaTop, vpW, vaBot - vaTop);
                    }
                }
                const bucketsToDraw = visVP ? visVP.buckets : ((detail.volume_profile && detail.volume_profile.buckets) || []);
                bucketsToDraw.forEach(bk => {
                    if (bk.high < minP || bk.low > maxP) return;
                    const y1 = Math.max(padT, Math.min(padT + priceH, pY(bk.high)));
                    const y2 = Math.max(padT, Math.min(padT + priceH, pY(bk.low)));
                    const bh = Math.max(2, Math.abs(y2 - y1) - 1);
                    const by = Math.min(y1, y2);
                    const ratioMax = visVP ? (bk.total / visVP.maxTot) : (Number(bk.pct_of_poc || 0) / 100);
                    const totalBw = Math.max(3, ratioMax * vpW);
                    const totBkVol = Math.max(1, Number(bk.buy_vol || 0) + Number(bk.sell_vol || 0));
                    const buyFracBk = Math.max(0.1, Math.min(0.9, Number(bk.buy_vol || 0) / totBkVol));
                    const buyBw = totalBw * buyFracBk;
                    const sellBw = totalBw - buyBw;
                    ctx.fillStyle = bk.is_poc ? 'rgba(16, 185, 129, 0.92)' : 'rgba(16, 185, 129, 0.55)';
                    ctx.fillRect(vpX0, by, buyBw, bh);
                    ctx.fillStyle = bk.is_poc ? 'rgba(239, 68, 68, 0.85)' : 'rgba(239, 68, 68, 0.48)';
                    ctx.fillRect(vpX0 + buyBw, by, sellBw, bh);
                    if (bk.is_poc) {
                        ctx.strokeStyle = '#38bdf8';
                        ctx.lineWidth = 1.4;
                        ctx.strokeRect(vpX0, by, totalBw, bh);
                    }
                });
                const pocShowPrice = visVP ? Number(visVP.pocPrice.toFixed(2)) : Number(detail.poc_price || 0);
                if (pocShowPrice >= minP && pocShowPrice <= maxP) {
                    const pocY = pY(pocShowPrice);
                    ctx.save();
                    ctx.setLineDash([2, 3]);
                    ctx.strokeStyle = '#38bdf8';
                    ctx.lineWidth = 1.2;
                    ctx.beginPath(); ctx.moveTo(padL, pocY); ctx.lineTo(vpX0 + vpW, pocY); ctx.stroke();
                    ctx.restore();
                    drawDeCollidedTag(`${isZoomed ? 'Vis POC' : 'POC'} ₹${pocShowPrice}`, pocY, '#38bdf8', vpX0);
                }

                // Live Last Candle / CMP Y-Axis Pill Badge
                const lastC = vis[vis.length - 1];
                if (lastC && lastC.close >= minP && lastC.close <= maxP) {
                    const cmpY = pY(lastC.close);
                    const cmpCol = lastC.close >= lastC.open ? '#10b981' : '#ef4444';
                    ctx.fillStyle = cmpCol;
                    ctx.fillRect(padL + candleWTotal + vpW + 8, cmpY - 7, 56, 14);
                    ctx.fillStyle = '#090d16';
                    ctx.font = 'bold 9.5px monospace';
                    ctx.fillText('₹' + lastC.close.toFixed(1), padL + candleWTotal + vpW + 11, cmpY + 3);
                }

                // Volume/CVD lower panel
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = 'bold 9.5px sans-serif';
                ctx.fillText('Buy/Sell Vol & CVD', padL + 4, volTop + 9);

                for (let i = 0; i < vis.length; i++) {
                    const c = vis[i];
                    const x = padL + i * slot + slot / 2;
                    const totH = vH(c.volume);
                    const buyFrac = Math.max(0.05, Math.min(0.95, Number(c.buy_pct || 50) / 100));
                    const buyH = totH * buyFrac;
                    const sellH = totH - buyH;
                    const yBase = volTop + volH;
                    const isActiveBar = i === activeLocalIdx;
                    ctx.fillStyle = isActiveBar ? '#34d399' : 'rgba(16, 185, 129, 0.78)';
                    ctx.fillRect(x - cWidth / 2, yBase - buyH, cWidth, buyH);
                    ctx.fillStyle = isActiveBar ? '#f87171' : 'rgba(239, 68, 68, 0.55)';
                    ctx.fillRect(x - cWidth / 2, yBase - buyH - sellH, cWidth, sellH);
                }

                // Cumulative Volume Delta (CVD) curve across visible volume panel
                ctx.strokeStyle = '#fbbf24';
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                vis.forEach((c, idx) => {
                    const x = padL + idx * slot + slot / 2;
                    const y = cvdY(c.cvd);
                    if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                });
                ctx.stroke();

                // Interactive Crosshair, Y-Axis Readout & Detailed OHLCV HUD
                const tipEl = document.getElementById('obChartTooltip');
                if (activeLocalIdx >= 0 && activeLocalIdx < vis.length) {
                    const ac = vis[activeLocalIdx];
                    const cx = padL + activeLocalIdx * slot + slot / 2;
                    const cy = pY(ac.close);
                    ctx.save();
                    ctx.setLineDash([3, 3]);
                    ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.48)' : 'rgba(15,23,42,0.48)';
                    ctx.beginPath(); ctx.moveTo(cx, padT); ctx.lineTo(cx, volTop + volH); ctx.stroke();
                    ctx.beginPath(); ctx.moveTo(padL, cy); ctx.lineTo(padL + candleWTotal, cy); ctx.stroke();
                    ctx.restore();

                    // Compact in-chart HUD card at top-right of plot so data stays readable at any scroll position
                    const hudW = 248, hudH = 52;
                    const hudX = padL + candleWTotal - hudW - 6;
                    const hudY = padT + 4;
                    ctx.fillStyle = isDark ? 'rgba(15, 23, 42, 0.90)' : 'rgba(255, 255, 255, 0.94)';
                    ctx.fillRect(hudX, hudY, hudW, hudH);
                    ctx.strokeStyle = '#14b8a6';
                    ctx.lineWidth = 1;
                    ctx.strokeRect(hudX, hudY, hudW, hudH);
                    ctx.fillStyle = isDark ? '#e2e8f0' : '#0f172a';
                    ctx.font = 'bold 9.5px monospace';
                    ctx.fillText(`${ac.time}`, hudX + 7, hudY + 13);
                    ctx.fillStyle = ac.close >= ac.open ? '#10b981' : '#ef4444';
                    ctx.fillText(`O:${ac.open} H:${ac.high} L:${ac.low} C:${ac.close}`, hudX + 7, hudY + 28);
                    ctx.fillStyle = '#38bdf8';
                    ctx.fillText(`Buy:${ac.buy_pct}%  RVOL:${ac.rvol}x  VWAP:${ac.vwap}`, hudX + 7, hudY + 43);

                    if (tipEl) {
                        tipEl.innerHTML = `
                            <b>${ac.time}</b> | O: <b>₹${ac.open}</b> H: <b style="color:#10b981;">₹${ac.high}</b> L: <b style="color:#ef4444;">₹${ac.low}</b> C: <b>₹${ac.close}</b> |
                            VWAP: <b style="color:#c084fc;">₹${ac.vwap}</b> |
                            Buy Vol: <b style="color:#10b981;">${ac.buy_pct}%</b> |
                            RVOL: <b style="color:#fbbf24;">${ac.rvol}x</b> (${ac.volume.toLocaleString('en-IN')})
                        `;
                    }
                } else if (tipEl) {
                    tipEl.innerText = `${isZoomed ? 'Visible' : 'Session'} POC Shelf: ₹${pocShowPrice} | Value Area: ₹${detail.val || '-'}–₹${detail.vah || '-'} | Scroll wheel to zoom • Drag to pan`;
                }
            }

            paint(-1);

            let dragStartX = null;
            let dragStartS = sIdx;
            canvas.style.cursor = isZoomed ? 'grab' : 'crosshair';

            canvas.onwheel = function(e) {
                e.preventDefault();
                const rect = canvas.getBoundingClientRect();
                const sx = (e.clientX - rect.left) * (width / rect.width);
                const frac = Math.max(0.05, Math.min(0.95, (sx - padL) / Math.max(candleWTotal, 1)));
                zoomObChart(e.deltaY < 0 ? 0.78 : 1.28, frac);
            };

            canvas.onmousedown = function(e) {
                dragStartX = e.clientX;
                dragStartS = _getObViewportBounds(totalN).sIdx;
                canvas.style.cursor = 'grabbing';
            };

            canvas.onmousemove = function(e) {
                const rect = canvas.getBoundingClientRect();
                const sx = (e.clientX - rect.left) * (width / rect.width);
                if (dragStartX !== null && e.buttons === 1) {
                    const dx = (e.clientX - dragStartX) * (width / rect.width);
                    const shiftBars = Math.round(-dx / Math.max(slot, 2));
                    if (shiftBars !== 0) {
                        const { sIdx: cs, eIdx: ce } = _getObViewportBounds(totalN);
                        const span = ce - cs + 1;
                        const nextS = Math.max(0, Math.min(totalN - span, dragStartS + shiftBars));
                        if (nextS !== cs) {
                            _obZoomStart = nextS;
                            _obZoomEnd = nextS + span - 1;
                            drawObChartAndVolumeProfile(detail);
                            return;
                        }
                    }
                }
                const idx = Math.floor((sx - padL) / slot);
                if (idx >= 0 && idx < vis.length) paint(idx);
            };

            canvas.onmouseup = function() {
                dragStartX = null;
                canvas.style.cursor = _getObViewportBounds(totalN).eIdx - _getObViewportBounds(totalN).sIdx + 1 < totalN ? 'grab' : 'crosshair';
            };
            canvas.onmouseleave = () => {
                dragStartX = null;
                paint(-1);
            };
            canvas.ondblclick = resetObChartZoom;
        }

        function _buildObSparklineSvg(pts, isUp) {
            if (!pts || pts.length < 2) return '';
            const w = 110, h = 28;
            const min = Math.min(...pts), max = Math.max(...pts), rng = Math.max(max - min, 0.01);
            const coords = pts.map((v, i) => `${((i / (pts.length - 1)) * w).toFixed(1)},${(h - 3 - ((v - min) / rng) * (h - 6)).toFixed(1)}`).join(' ');
            const col = isUp ? '#10b981' : '#ef4444';
            return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="flex:none;"><polyline fill="none" stroke="${col}" stroke-width="2" points="${coords}"/></svg>`;
        }

        function renderObInspector(d) {
            const box = document.getElementById('obInspectorBody');
            if (!box || !d) return;
            const isBull = d.side === 'BULLISH';
            const mvCol = Number(d.day_change_pct || 0) >= 0 ? '#10b981' : '#ef4444';
            const sign = Number(d.day_change_pct || 0) >= 0 ? '+' : '';
            const spark = _buildObSparklineSvg(d.sparkline || [], isBull);
            const br = (_obBoard && _obBoard.market_breadth) || {};
            const secMatch = ((_obBoard && _obBoard.sector_baskets) || []).find(s => s.sector === d.sector);
            const sectorAligned = secMatch ? (isBull ? secMatch.avg_move_pct >= 0 : secMatch.avg_move_pct <= 0) : false;
            const breadthAligned = isBull ? (br.bullish_count >= br.bearish_count) : (br.bearish_count > br.bullish_count);
            const topBoardAligned = Number(d.strength_score || 0) >= 0.8;
            const alignCount = [topBoardAligned, sectorAligned, breadthAligned, !!d.vwap_aligned].filter(Boolean).length;
            const bigEventsHtml = (d.big_player_events || []).slice(-3).reverse().map(ev =>
                `<div style="font-size:11px; color:${ev.side === 'BUY_SURGE' ? '#10b981' : '#fbbf24'};">${ev.time} • <b>${ev.label}</b> @ ₹${ev.price}</div>`
            ).join('') || '<div style="font-size:11px; color:var(--text-muted);">No >=1.8x volume spikes in latest window.</div>';

            const actionableEdge = isBull
                ? `Buyers control <b>${d.buy_vol_pct}%</b> of volume (Peak <b>${d.peak_rvol}x</b> RVOL). Institutional demand rests at <b>₹${d.ob_low}–₹${d.ob_high}</b> near Huge-Vol POC <b>₹${d.poc_price}</b>; valid above <b>₹${d.invalidation}</b> stop.`
                : `Sellers dominate (<b>${(100 - Number(d.buy_vol_pct || 50)).toFixed(1)}%</b> sell vol, Peak <b>${d.peak_rvol}x</b> RVOL). Supply Order Block overhead at <b>₹${d.ob_low}–₹${d.ob_high}</b> near POC <b>₹${d.poc_price}</b>; invalid above <b>₹${d.invalidation}</b>.`;

            box.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; padding-bottom:10px; border-bottom:1px solid var(--border); margin-bottom:8px;">
                    <div>
                        <div style="font-size:17px; font-weight:800; color:var(--text-heading);">${d.symbol} <span style="font-size:11px; color:var(--text-muted); font-weight:600;">${d.sector}</span></div>
                        <div style="font-size:13px;"><b>₹${Number(d.cmp || 0).toLocaleString('en-IN', {minimumFractionDigits:2})}</b> <span style="color:${mvCol}; font-weight:700;">${sign}${Number(d.day_change_pct || 0).toFixed(2)}%</span></div>
                    </div>
                    ${spark}
                </div>

                <div style="background: rgba(20, 184, 166, 0.09); border-left: 3px solid ${isBull ? '#10b981' : '#ef4444'}; padding: 7px 10px; border-radius: 6px; font-size: 11.5px; line-height: 1.45; margin-bottom: 8px; color: var(--text);">
                    ${actionableEdge}
                </div>

                <div class="ob-inspector-row"><span style="color:var(--text-muted);">1. RANK & RULE</span><b>${d.rank_str || 'Live Rank'} &bull; <span style="color:#fbbf24;">${d.rule_badge || d.side}</span></b></div>
                <div class="ob-inspector-row"><span style="color:var(--text-muted);">2. ORDER BLOCK (OB)</span><b>₹${d.ob_low} – ₹${d.ob_high} <span style="color:#2dd4bf;">(${d.ob_status})</span></b></div>
                <div class="ob-inspector-row"><span style="color:var(--text-muted);">3. ZONE Z vs INVALIDATION</span><b>Z: <span style="color:#38bdf8;">₹${d.zone_level}</span> &bull; Stop: <span style="color:#ef4444;">₹${d.invalidation}</span> (₹${d.risk_per_share}/sh)</b></div>
                <div class="ob-inspector-row"><span style="color:var(--text-muted);">4. LIQUIDITY & R:R</span><b>T1: ₹${d.target_1} | T2: <span style="color:#10b981;">₹${d.target_2}</span> &bull; <span style="color:#34d399;">${d.rr_ratio}</span></b></div>
                <div class="ob-inspector-row"><span style="color:var(--text-muted);">5. BUYING VOL &amp; HUGE POC</span><b>Buy: <span style="color:#10b981;">${d.buy_vol_pct}%</span> &bull; POC: <span style="color:#38bdf8;">₹${d.poc_price}</span> &bull; RVOL ${d.peak_rvol}x</b></div>

                <div style="margin-top:8px;">
                    <div style="font-size:11px; font-weight:800; color:var(--text-muted); margin-bottom:4px;">6. 4-POINT ALIGNMENT CHECK (${alignCount}/4)</div>
                    <div class="ob-align-strip">
                        <div class="ob-align-chip ${topBoardAligned ? 'ok' : 'no'}">Strength</div>
                        <div class="ob-align-chip ${sectorAligned ? 'ok' : 'no'}">Sector</div>
                        <div class="ob-align-chip ${breadthAligned ? 'ok' : 'no'}">Breadth</div>
                        <div class="ob-align-chip ${d.vwap_aligned ? 'ok' : 'no'}">VWAP</div>
                    </div>
                </div>

                <div style="background:var(--card-sub-bg); border:1px solid var(--border); border-radius:8px; padding:8px 10px; margin-top:8px;">
                    <div style="font-size:10.5px; font-weight:800; color:#fbbf24; margin-bottom:4px;">★ Big-Player Institutional Volume Spikes</div>
                    ${bigEventsHtml}
                </div>

                <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:10px;">
                    <button class="action-btn" onclick="logObSetupToJournal()" style="flex:1; font-size:11.5px; padding:7px; background:rgba(16,185,129,0.16); border-color:#10b981; color:#34d399;">📝 Log Setup</button>
                    <button class="action-btn" onclick="connectObToPortfolio('${d.symbol}', ${Number(d.cmp || 0)})" style="flex:1; font-size:11.5px; padding:7px;">💼 Track Portfolio</button>
                    <button class="action-btn" onclick="connectObToDeepDive('${d.symbol}')" style="flex:1; font-size:11.5px; padding:7px;">🔍 Deep Search</button>
                </div>
            `;
            calcObPositionSize();
        }

        function calcObPositionSize() {
            const out = document.getElementById('obRiskOutput');
            if (!out || !_obCurrentDetail) return;
            const cap = Math.max(1000, parseFloat(document.getElementById('obRiskCapital')?.value || '100000'));
            const rPct = Math.max(0.1, parseFloat(document.getElementById('obRiskPct')?.value || '1.0'));
            const riskBudget = cap * (rPct / 100.0);
            const rps = Math.max(0.05, Number(_obCurrentDetail.risk_per_share || 1.0));
            const qty = Math.max(1, Math.floor(riskBudget / rps));
            const posVal = qty * Number(_obCurrentDetail.zone_level || _obCurrentDetail.cmp || 1);
            out.innerHTML = `Qty: <b>${qty} sh</b> (₹${Math.round(posVal).toLocaleString('en-IN')})<br><span style="color:#fbbf24; font-size:10.5px;">Risk: ₹${Math.round(qty * rps).toLocaleString('en-IN')}</span>`;
        }

        function connectObToPortfolio(sym, cmp) {
            switchView('portfolio', null);
            const sInp = document.getElementById('portSymbolInput');
            const pInp = document.getElementById('portBuyPriceInput');
            const qInp = document.getElementById('portQtyInput');
            if (sInp) sInp.value = sym;
            if (pInp && cmp > 0) pInp.value = cmp.toFixed(2);
            if (qInp) qInp.focus();
            showSyncToast(`💼 Pre-filled <b>${sym}</b> @ ₹${cmp.toFixed(2)} into Portfolio Tracker.`);
        }

        function connectObToDeepDive(sym) {
            switchView('momentum', document.querySelector('.tab-btn'));
            if (typeof quickSearch === 'function') quickSearch(sym);
        }

        function _getObJournal() {
            try { return JSON.parse(localStorage.getItem('stock_ai_ob_journal') || '[]'); } catch (e) { return []; }
        }

        function logObSetupToJournal() {
            if (!_obCurrentDetail) return;
            const d = _obCurrentDetail;
            const list = _getObJournal();
            list.unshift({
                time: new Date().toLocaleString('en-IN', { hour12: false }),
                symbol: d.symbol,
                tf: d.timeframe || _obTimeframe,
                side: d.side,
                zone: d.zone_level,
                stop: d.invalidation,
                target: d.target_2,
                rr: d.rr_ratio,
                buyPct: d.buy_vol_pct,
                rvol: d.peak_rvol,
            });
            try { localStorage.setItem('stock_ai_ob_journal', JSON.stringify(list.slice(0, 30))); } catch (e) {}
            renderObJournalLog();
            showSyncToast(`📝 Logged <b>${d.symbol}</b> (${d.side} @ Z: ₹${d.zone_level}) into Order-Block Trade Log!`);
        }

        function clearObJournalLog() {
            try { localStorage.removeItem('stock_ai_ob_journal'); } catch (e) {}
            renderObJournalLog();
        }

        function renderObJournalLog() {
            const tb = document.getElementById('obJournalTbody');
            if (!tb) return;
            const list = _getObJournal();
            if (!list.length) {
                tb.innerHTML = '<tr><td colspan="6" style="text-align:center; color:var(--text-muted); padding:16px;">Click "📝 Log Setup" inside the inspector to record Order-Block trade plans &amp; R:R.</td></tr>';
                return;
            }
            tb.innerHTML = list.map((j, idx) => `
                <tr>
                    <td><b>${j.symbol}</b><div class="sub-text">${j.time}</div></td>
                    <td><span class="badge" style="background:${j.side === 'BULLISH' ? '#065f46' : '#7f1d1d'};">${String(j.tf).toUpperCase()} ${j.side}</span></td>
                    <td>Z: <b>₹${j.zone}</b><div class="sub-text" style="color:#ef4444;">Stop: ₹${j.stop}</div></td>
                    <td>T2: <b style="color:#10b981;">₹${j.target}</b><div class="sub-text">${j.rr}</div></td>
                    <td>${j.buyPct}% Buy<div class="sub-text">${j.rvol}x RVOL</div></td>
                    <td><button class="chart-btn" onclick="selectOrderBlockStock('${j.symbol}', '${j.tf || '5m'}', true)">📈 View</button></td>
                </tr>
            `).join('');
        }

        let _agSelectedSymbol = '';
        let _agCurrentItem = null;
        let _agZoomStart = 0;
        let _agZoomEnd = -1;

        function initAdvancedGrowthPanel() {
            const list = (typeof ADVANCED_GROWTH_DATA !== 'undefined' && Array.isArray(ADVANCED_GROWTH_DATA)) ? ADVANCED_GROWTH_DATA : [];
            renderAgSpotlightCards(list);
            if (!_agSelectedSymbol && list.length) {
                selectAgGrowthChart(list[0].symbol);
            } else if (_agCurrentItem) {
                drawAgVolumePriceChart(_agCurrentItem);
            }
        }

        function renderAgSpotlightCards(list) {
            const wrap = document.getElementById('agSpotlightCards');
            if (!wrap) return;
            const picks = (list || []).slice(0, 6);
            if (!picks.length) {
                wrap.innerHTML = '<div style="font-size:12px;color:var(--text-muted);">Click Refresh Live Data to load future growth picks.</div>';
                return;
            }
            wrap.innerHTML = picks.map(item => {
                const isSel = item.symbol === _agSelectedSymbol;
                const dCol = Number(item.day_change_pct || 0) >= 0 ? '#10b981' : '#ef4444';
                const dSign = Number(item.day_change_pct || 0) >= 0 ? '+' : '';
                const vCol = item.verdict_key === 'strong_buy' ? '#10b981' : (item.verdict_key === 'accumulate' ? '#38bdf8' : '#f59e0b');
                const buyInc = Number(item.buying_vol_increase_pct || 0);
                const buyCol = buyInc >= 15 ? '#10b981' : (buyInc > 0 ? '#38bdf8' : '#94a3b8');
                return `
                    <div class="ag-spot-card ${isSel ? 'active' : ''}" onclick="selectAgGrowthChart('${item.symbol}')">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
                            <b style="font-size:13.5px; color:var(--text-heading);">${item.symbol} <span style="font-size:10px;color:var(--text-muted);">${item.cap_tier || ''}</span></b>
                            <span style="font-size:11.5px; font-weight:800; color:${dCol};">₹${Number(item.cmp || 0).toFixed(1)} (${dSign}${Number(item.day_change_pct || 0).toFixed(1)}%)</span>
                        </div>
                        <div style="margin:4px 0; font-size:10.5px; font-weight:800; color:${vCol};">${item.future_growth_verdict || ''}</div>
                        <div style="font-size:11px; color:var(--text);">${item.price_action_pattern || ''}</div>
                        <div style="display:flex; justify-content:space-between; font-size:10.5px; margin-top:5px; color:var(--text-muted);">
                            <span>Buy Vol &uarr;: <b style="color:${buyCol};">${buyInc >= 0 ? '+' : ''}${buyInc}%</b></span>
                            <span>RVOL: <b style="color:#fbbf24;">${item.rvol_today || 1}x</b></span>
                        </div>
                        <div style="display:flex; justify-content:space-between; font-size:10px; margin-top:3px; color:var(--text-muted);">
                            <span>Buy 5D: <b>${item.buy_share_5d_pct || 50}%</b></span>
                            <span>Target: <b style="color:#10b981;">₹${Number(item.target_1 || 0).toFixed(0)}</b></span>
                        </div>
                    </div>
                `;
            }).join('');
        }

        function selectAgGrowthChart(symbol) {
            const list = (typeof ADVANCED_GROWTH_DATA !== 'undefined' && Array.isArray(ADVANCED_GROWTH_DATA)) ? ADVANCED_GROWTH_DATA : [];
            const item = list.find(x => x.symbol === symbol) || list[0];
            if (!item) return;
            _agSelectedSymbol = item.symbol;
            _agCurrentItem = item;
            _agZoomStart = 0;
            _agZoomEnd = -1;
            renderAgSpotlightCards(list);
            const tEl = document.getElementById('agChartTitle');
            const sEl = document.getElementById('agChartSub');
            if (tEl) tEl.innerText = `📊 ${item.symbol} • ${item.future_growth_verdict || 'Future Growth'} (${item.growth_score}/10)`;
            if (sEl) sEl.innerText = `Buy Vol ↑: ${item.buying_vol_increase_pct >= 0 ? '+' : ''}${item.buying_vol_increase_pct}% | 5D Buy Share: ${item.buy_share_5d_pct}% | RVOL: ${item.rvol_today}x | ${item.price_action_pattern}`;
            drawAgVolumePriceChart(item);
        }

        function zoomAgChart(factor) {
            const bars = (_agCurrentItem && _agCurrentItem.vpa_bars) || [];
            if (bars.length < 8) return;
            const total = bars.length;
            const s = Math.max(0, _agZoomStart || 0);
            const e = (_agZoomEnd >= 0 && _agZoomEnd < total) ? _agZoomEnd : (total - 1);
            const newSpan = Math.max(Math.min(8, total), Math.min(total, Math.round((e - s + 1) * factor)));
            _agZoomStart = Math.max(0, e - newSpan + 1);
            _agZoomEnd = e;
            drawAgVolumePriceChart(_agCurrentItem);
        }

        function setAgZoomLast(count) {
            const bars = (_agCurrentItem && _agCurrentItem.vpa_bars) || [];
            if (!bars.length) return;
            const n = bars.length;
            _agZoomStart = Math.max(0, n - Math.min(n, count));
            _agZoomEnd = n - 1;
            drawAgVolumePriceChart(_agCurrentItem);
        }

        function resetAgChartZoom() {
            _agZoomStart = 0;
            _agZoomEnd = -1;
            if (_agCurrentItem) drawAgVolumePriceChart(_agCurrentItem);
        }

        function drawAgVolumePriceChart(item) {
            const canvas = document.getElementById('agVpaChartCanvas');
            if (!canvas || !item) return;
            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            const width = Math.max(420, Math.round(canvas.clientWidth || 600));
            const height = 310;
            if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
                canvas.width = Math.round(width * dpr);
                canvas.height = Math.round(height * dpr);
            }
            const ctx = canvas.getContext('2d');
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            const bars = Array.isArray(item.vpa_bars) ? item.vpa_bars : [];
            const isDark = document.documentElement.getAttribute('data-theme') !== 'light';

            if (!bars.length) {
                ctx.clearRect(0, 0, width, height);
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '12px sans-serif';
                ctx.fillText(`Run Live Sync to load 30-day Buying Volume & Price bars for ${item.symbol}.`, 16, 40);
                return;
            }

            const total = bars.length;
            const sIdx = Math.max(0, _agZoomStart || 0);
            const eIdx = (_agZoomEnd >= 0 && _agZoomEnd < total) ? _agZoomEnd : (total - 1);
            const vis = bars.slice(sIdx, eIdx + 1);

            let minP = Infinity, maxP = -Infinity, maxV = 1;
            vis.forEach(b => {
                minP = Math.min(minP, b.low, b.ema20 || b.low);
                maxP = Math.max(maxP, b.high, b.ema20 || b.high);
                maxV = Math.max(maxV, b.volume || 0, b.vol_ma20 || 0);
            });
            const pPad = (maxP - minP) * 0.08 || 1;
            minP -= pPad; maxP += pPad;

            const padL = 10, padR = 54, padT = 12, padB = 18;
            const priceH = (height - padT - padB) * 0.56;
            const volTop = padT + priceH + 22;
            const volH = height - padB - volTop;
            const plotW = width - padL - padR;
            const slot = plotW / vis.length;
            const bw = Math.max(3, Math.min(18, slot * 0.68));
            const pY = p => padT + priceH - ((p - minP) / Math.max(maxP - minP, 1e-6)) * priceH;
            const vY = v => volTop + volH - (v / maxV) * volH;

            function paint(activeIdx = -1) {
                ctx.clearRect(0, 0, width, height);
                ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.06)';
                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '9.5px monospace';
                for (let g = 0; g <= 3; g++) {
                    const p = minP + (maxP - minP) * (g / 3);
                    const y = pY(p);
                    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke();
                    ctx.fillText('₹' + p.toFixed(1), padL + plotW + 4, y + 3);
                }

                for (let i = 0; i < vis.length; i++) {
                    const b = vis[i];
                    const x = padL + i * slot + slot / 2;
                    const cCol = b.close >= b.open ? '#10b981' : '#ef4444';
                    ctx.strokeStyle = cCol;
                    ctx.lineWidth = 1.2;
                    ctx.beginPath(); ctx.moveTo(x, pY(b.high)); ctx.lineTo(x, pY(b.low)); ctx.stroke();
                    ctx.fillStyle = cCol;
                    ctx.fillRect(x - bw / 2, Math.min(pY(b.open), pY(b.close)), bw, Math.max(1.5, Math.abs(pY(b.close) - pY(b.open))));

                    const totH = Math.max(2, (b.volume / maxV) * volH);
                    const bFrac = Math.max(0.05, Math.min(0.95, Number(b.buy_pct || 50) / 100));
                    const buyH = totH * bFrac;
                    const sellH = totH - buyH;
                    const yBase = volTop + volH;
                    ctx.fillStyle = i === activeIdx ? '#34d399' : 'rgba(16, 185, 129, 0.85)';
                    ctx.fillRect(x - bw / 2, yBase - buyH, bw, buyH);
                    ctx.fillStyle = i === activeIdx ? '#f87171' : 'rgba(239, 68, 68, 0.60)';
                    ctx.fillRect(x - bw / 2, yBase - buyH - sellH, bw, sellH);
                }

                ctx.save();
                ctx.strokeStyle = '#f59e0b';
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                vis.forEach((b, i) => {
                    const x = padL + i * slot + slot / 2, y = pY(b.ema20 || b.close);
                    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                });
                ctx.stroke();

                ctx.setLineDash([4, 3]);
                ctx.strokeStyle = '#38bdf8';
                ctx.lineWidth = 1.2;
                ctx.beginPath();
                vis.forEach((b, i) => {
                    const x = padL + i * slot + slot / 2, y = vY(b.vol_ma20 || 0);
                    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                });
                ctx.stroke();
                ctx.restore();

                ctx.fillStyle = isDark ? '#94a3b8' : '#64748b';
                ctx.font = '9.5px sans-serif';
                ctx.fillText('Green: Buying Vol | Red: Selling Vol | Blue Dashed: 20D Avg Vol', padL + 2, volTop - 5);
                const step = Math.max(1, Math.ceil(vis.length / 4));
                for (let i = 0; i < vis.length; i += step) {
                    const tx = padL + i * slot + slot / 2;
                    ctx.fillText(String(vis[i].date || '').slice(5), tx - 14, height - 4);
                }

                const tipEl = document.getElementById('agChartTooltip');
                if (activeIdx >= 0 && activeIdx < vis.length) {
                    const ab = vis[activeIdx];
                    const cx = padL + activeIdx * slot + slot / 2;
                    ctx.save();
                    ctx.setLineDash([2, 2]);
                    ctx.strokeStyle = 'rgba(255,255,255,0.4)';
                    ctx.beginPath(); ctx.moveTo(cx, padT); ctx.lineTo(cx, volTop + volH); ctx.stroke();
                    ctx.restore();
                    if (tipEl) {
                        tipEl.innerHTML = `<b>${ab.date}</b> | C: <b>₹${ab.close}</b> | Buy Vol: <b style="color:#10b981;">${Number(ab.buy_vol).toLocaleString('en-IN')} (${ab.buy_pct}%)</b> | Sell Vol: <b style="color:#ef4444;">${Number(ab.sell_vol).toLocaleString('en-IN')}</b>`;
                    }
                } else if (tipEl) {
                    tipEl.innerText = `Bars ${sIdx + 1}–${eIdx + 1}/${total} • Scroll wheel to zoom • Drag to pan`;
                }
            }

            paint(-1);
            let dragX = null, dragS = sIdx;
            canvas.onwheel = e => { e.preventDefault(); zoomAgChart(e.deltaY < 0 ? 0.78 : 1.28); };
            canvas.onmousedown = e => { dragX = e.clientX; dragS = Math.max(0, _agZoomStart || 0); };
            canvas.onmousemove = e => {
                const rect = canvas.getBoundingClientRect();
                const sx = (e.clientX - rect.left) * (width / rect.width);
                if (dragX !== null && e.buttons === 1) {
                    const dx = (e.clientX - dragX) * (width / rect.width);
                    const shift = Math.round(-dx / Math.max(slot, 2));
                    const span = eIdx - sIdx + 1;
                    const ns = Math.max(0, Math.min(total - span, dragS + shift));
                    if (ns !== sIdx) { _agZoomStart = ns; _agZoomEnd = ns + span - 1; drawAgVolumePriceChart(item); return; }
                }
                const idx = Math.floor((sx - padL) / slot);
                if (idx >= 0 && idx < vis.length) paint(idx);
            };
            canvas.onmouseup = () => { dragX = null; };
            canvas.onmouseleave = () => { dragX = null; paint(-1); };
            canvas.ondblclick = resetAgChartZoom;
        }
    
    
