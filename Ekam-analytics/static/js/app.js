/**
 * Ekam — Dashboard Controller
 * Handles tab navigation, data fetching, and all UI rendering.
 */
(function () {
    'use strict';

    const page = document.querySelector('.page-dashboard');
    if (!page) return;

    const DSID = page.dataset.datasetId;
    const BASE = `/api/dataset/${DSID}`;

    let SCHEMA = {};
    let LOADED = {};

    /* ═══════════════════════════════════════════════════════════
       TOAST NOTIFICATION SYSTEM
       Allows user to switch tabs while AI is thinking.
       When answer arrives, a toast pops up to notify them.
       ═══════════════════════════════════════════════════════════ */
    const _toast = (function () {
        let container = document.getElementById('toastContainer');
        if (!container) {
            container = document.createElement('div');
            container.id = 'toastContainer';
            container.style.cssText = [
                'position:fixed', 'bottom:24px', 'right:24px',
                'z-index:99999', 'display:flex', 'flex-direction:column',
                'gap:10px', 'pointer-events:none'
            ].join(';');
            document.body.appendChild(container);
        }

        function show(msg, type = 'info', duration = 5000, onClick = null) {
            const t = document.createElement('div');
            const colors = {
                info:    { bg: 'rgba(99,102,241,0.92)',  icon: '💡' },
                success: { bg: 'rgba(16,185,129,0.92)',  icon: '✅' },
                warning: { bg: 'rgba(245,158,11,0.92)',  icon: '⚠️' },
                error:   { bg: 'rgba(239,68,68,0.90)',   icon: '❌' },
            };
            const c = colors[type] || colors.info;
            t.style.cssText = [
                `background:${c.bg}`,
                'color:#fff', 'padding:12px 18px',
                'border-radius:12px', 'font-size:0.87rem', 'font-weight:600',
                'box-shadow:0 4px 20px rgba(0,0,0,0.35)',
                'pointer-events:auto', 'cursor:pointer',
                'display:flex', 'align-items:center', 'gap:8px',
                'max-width:320px', 'line-height:1.4',
                'animation:toastIn 0.3s ease',
                'backdrop-filter:blur(8px)',
                'border:1px solid rgba(255,255,255,0.15)',
            ].join(';');
            t.innerHTML = `<span style="font-size:1.1rem">${c.icon}</span><span>${msg}</span>`;
            if (onClick) { t.addEventListener('click', () => { onClick(); t.remove(); }); }
            container.appendChild(t);
            // Auto-dismiss
            const timer = setTimeout(() => {
                t.style.opacity = '0';
                t.style.transition = 'opacity 0.4s';
                setTimeout(() => t.remove(), 400);
            }, duration);
            t.addEventListener('click', () => { clearTimeout(timer); t.remove(); });
            return t;
        }

        return { show };
    })();

    // Inject toast keyframe animation once
    (function injectToastCSS() {
        if (document.getElementById('toastKeyframes')) return;
        const s = document.createElement('style');
        s.id = 'toastKeyframes';
        s.textContent = '@keyframes toastIn{from{opacity:0;transform:translateY(16px) scale(0.95)}to{opacity:1;transform:translateY(0) scale(1)}}';
        document.head.appendChild(s);
    })();

    /* ═══════════════════════════════════════════════════════════
       TAB NAVIGATION
       ═══════════════════════════════════════════════════════════ */
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
            btn.classList.add('active');
            const tab = btn.dataset.tab;
            document.getElementById('tab-' + tab).classList.add('active');

            if (tab === 'overview' && !LOADED.overview) loadOverview();
            if (tab === 'statistics' && !LOADED.statistics) loadStats();
            if (tab === 'correlations' && !LOADED.correlations) loadCorrelations();
            if (tab === 'charts' && !LOADED.chartBuilder) initChartBuilder();
            if (tab === 'gallery' && !LOADED.gallery) loadGallery();
            if (tab === 'forecast' && !LOADED.forecast) loadForecast();
            if (tab === 'intel' && !LOADED.intel) loadIntelBrief();
            if (tab === 'dashboard' && !LOADED.dashboard) loadDashboard();
        });
    });

    // Auto-load overview on page load
    loadOverview();

    /* ═══════════════════════════════════════════════════════════
       OVERVIEW TAB
       ═══════════════════════════════════════════════════════════ */
    async function loadOverview() {
        LOADED.overview = true;
        try {
            const [overviewResp, quality, stats, charts, insights] = await Promise.all([
                Proto.api(`${BASE}/overview`),
                Proto.api(`${BASE}/quality`),
                Proto.api(`${BASE}/stats`),
                Proto.api(`${BASE}/charts`),
                Proto.api(`${BASE}/insights`),
            ]);

            SCHEMA = { columns: overviewResp.columns || {}, separated: overviewResp.separated || {} };
            const ov = overviewResp.overview || {};
            const rowCount = ov.rows || 0;
            const colCount = ov.cols || 0;

            // ── KPI Row ──
            renderKPIs(rowCount, colCount, quality, stats);

            // ── Auto Summary ──
            renderSummary(rowCount, colCount, quality, stats, insights);

            // ── Quality Gauge ──
            renderQualityGauge(quality);

            // ── Column Type Chart ──
            renderTypeChart(SCHEMA.separated);

            // ── Missing Data Chart ──
            renderNullChart(stats);
        } catch (err) {
            console.error('Overview failed:', err);
        }
    }

    function renderKPIs(rowCount, colCount, quality, stats) {
        const el = document.getElementById('kpiRow');
        if (!el) return;

        // Start with some baseline metrics
        const tiles = [
            { icon: '📋', value: Proto.fmt(rowCount), label: 'Total Records' },
            { icon: '📊', value: colCount, label: 'Columns' }
        ];

        // Find up to 3 interesting numeric columns (sorted by variation)
        const numStats = stats.numeric || {};
        const numEntries = Object.entries(numStats)
            .filter(([k, v]) => v && !v.error)
            .sort((a, b) => Math.abs(b[1].coefficient_of_variation || 0) - Math.abs(a[1].coefficient_of_variation || 0));

        numEntries.slice(0, 3).forEach(([col, stat]) => {
            tiles.push({ icon: '📈', value: Proto.fmt(stat.mean), label: `Avg ${col}` });
        });

        // Find up to 2 interesting categorical columns
        const catStats = stats.categorical || {};
        const catEntries = Object.entries(catStats)
            .filter(([k, v]) => v && !v.error && v.mode)
            .sort((a, b) => (b[1].unique_count || 0) - (a[1].unique_count || 0));

        catEntries.slice(0, 2).forEach(([col, stat]) => {
            tiles.push({ icon: '🏷️', value: stat.unique_count, label: `${col} Categories` });
        });

        // Fill remaining space with Data Quality if needed, or Missing Values
        if (tiles.length < 5) {
            tiles.push({ icon: '🎯', value: quality.score + '/100', label: `Quality (${quality.grade})`, cls: `grade-${quality.grade}` });
        }
        if (tiles.length < 6) {
            let totalNulls = 0;
            for (const s of Object.values(numStats)) { if (s && s.null_count) totalNulls += s.null_count; }
            for (const s of Object.values(catStats)) { if (s && s.null_count) totalNulls += s.null_count; }
            if (totalNulls > 0) {
                tiles.push({ icon: '⚠️', value: Proto.fmt(totalNulls), label: 'Missing Values' });
            }
        }

        // Cap at 6 tiles maximum to cleanly fit the grid row
        el.innerHTML = tiles.slice(0, 6).map(t =>
            `<div class="kpi-tile">
                <div class="kpi-icon">${t.icon}</div>
                <div class="kpi-value ${t.cls || ''}">${t.value}</div>
                <div class="kpi-label">${t.label}</div>
            </div>`
        ).join('');
    }

    function renderSummary(rowCount, colCount, quality, stats, insights) {
        const el = document.getElementById('autoSummary');
        const sep = (SCHEMA.separated || {});
        const nNum = (sep.numeric || []).length;
        const nCat = (sep.categorical || []).length;
        const nDt = (sep.datetime || []).length;

        let parts = [
            `This dataset contains <strong>${Proto.fmt(rowCount)}</strong> rows across <strong>${colCount}</strong> columns`,
            `(<span class="highlight">${nNum}</span> numeric, <span class="highlight">${nCat}</span> categorical${nDt > 0 ? `, <span class="highlight">${nDt}</span> datetime` : ''}).`,
        ];

        const warns = insights.filter(i => i.severity === 'warning' || i.severity === 'critical');
        if (warns.length > 0) {
            parts.push(`<br><br>⚠️ <strong>Notable findings</strong>: ${warns.slice(0, 2).map(w => w.text).join(' • ')}`);
        } else {
            parts.push(`<br><br>✅ Data quality is extremely stable and ready for analysis.`);
        }

        el.innerHTML = parts.join(' ');
    }

    function renderQualityGauge(quality) {
        const el = document.getElementById('qualityGauge');
        const s = quality.score;
        const g = quality.grade;
        const gradStr = s >= 80 ? 'var(--accent-emerald)' : s >= 60 ? 'var(--accent-amber)' : 'var(--accent-red)';
        el.innerHTML = `
            <div class="gauge-ring" style="background:conic-gradient(${gradStr} ${s * 3.6}deg, rgba(99,102,241,0.06) 0)">
                <div class="gauge-ring-inner">
                    <div class="gauge-score grade-${g}">${s}</div>
                    <div class="gauge-grade grade-${g}">Grade ${g}</div>
                </div>
            </div>
            <div class="gauge-label">Data Quality Score</div>`;

        // Mini breakdown — show real values from breakdown_details
        const bd = document.getElementById('qualityBreakdownMini');
        if (bd) {
            const bDetails = quality.breakdown_details || {};
            const bKeys = Object.keys(bDetails);
            if (bKeys.length > 0) {
                bd.innerHTML = bKeys.map(k => {
                    const d = bDetails[k];
                    const pct = Math.min(100, (d.score / Math.max(1, d.max)) * 100);
                    const col = pct >= 80 ? 'var(--accent-emerald)' : pct >= 50 ? 'var(--accent-amber)' : 'var(--accent-red)';
                    const rv = d.real_values || {};
                    const realText = rv.affected !== undefined ? `${Proto.fmt(rv.affected)}/${Proto.fmt(rv.total)} (${rv.pct}%)` : `${d.score}/${d.max}`;
                    return `<div class="quality-bar">
                        <span class="quality-bar-label">${d.label || k.replace(/_/g, ' ')}</span>
                        <div class="quality-bar-track"><div class="quality-bar-fill" style="width:${pct}%;background:${col}"></div></div>
                        <span class="quality-bar-value" title="${d.detail || ''}">${realText}</span>
                    </div>`;
                }).join('');
            } else if (quality.breakdown) {
                const maxScores = { missing: 25, duplicates: 15, type_consistency: 20, outliers: 15, cardinality: 10, date_continuity: 15 };
                bd.innerHTML = Object.entries(quality.breakdown).map(([k, v]) => {
                    const max = maxScores[k] || 15;
                    const pct = Math.min(100, (v / max) * 100);
                    const col = pct >= 80 ? 'var(--accent-emerald)' : pct >= 50 ? 'var(--accent-amber)' : 'var(--accent-red)';
                    return `<div class="quality-bar">
                        <span class="quality-bar-label">${k.replace(/_/g, ' ')}</span>
                        <div class="quality-bar-track"><div class="quality-bar-fill" style="width:${pct}%;background:${col}"></div></div>
                        <span class="quality-bar-value">${v}/${max}</span>
                    </div>`;
                }).join('');
            }
        }
    }

    function renderTypeChart(separated) {
        const typeCounts = {};
        const typeColumns = {};
        for (const [type, cols] of Object.entries(separated)) {
            if (cols && cols.length > 0 && !['excluded', 'constant'].includes(type)) {
                typeCounts[type] = cols.length;
                typeColumns[type] = cols;
            }
        }
        const labels = Object.keys(typeCounts);
        const values = Object.values(typeCounts);
        if (labels.length > 0) {
            ProtoCharts.pie('typeChart', labels, values, '', 'doughnut');
        }

        const summaryEl = document.getElementById('typeChartSummary');
        if (summaryEl) {
            const totalCols = values.reduce((a, b) => a + b, 0);
            const colors = { numeric: '#818cf8', categorical: '#c084fc', datetime: '#22d3ee', boolean: '#34d399', id: '#f97316' };
            let html = '<div style="display:flex;flex-wrap:wrap;gap:0.4rem;margin-bottom:0.6rem">';
            labels.forEach(type => {
                const c = colors[type] || '#94a3b8';
                html += `<span style="font-size:0.75rem;padding:0.2rem 0.6rem;border-radius:12px;background:${c}20;color:${c};font-weight:600;border:1px solid ${c}40">${typeCounts[type]} ${type}</span>`;
            });
            html += '</div>';
            html += `<div style="margin-top:0.4rem;font-size:0.72rem;color:var(--text-dim)">${totalCols} columns total</div>`;
            summaryEl.innerHTML = html;
        }
    }

    function renderNullChart(stats) {
        const nullCols = [];
        const nullVals = [];
        let totalCols = 0;
        let totalNull = 0;
        let totalRows = 0;
        for (const group of ['numeric', 'categorical', 'boolean', 'datetime']) {
            for (const [col, s] of Object.entries(stats[group] || {})) {
                totalCols++;
                if (s && s.count) totalRows = Math.max(totalRows, s.count + (s.null_count || 0));
                if (s && s.null_count > 0) {
                    nullCols.push(col);
                    nullVals.push(s.null_count);
                    totalNull += s.null_count;
                }
            }
        }
        if (nullCols.length > 0) {
            ProtoCharts.horizontalBar('nullChart', nullCols, nullVals, 'Missing Values by Column');
        } else {
            const chartGroup = document.getElementById('nullChart').closest('.chart-container');
            if (chartGroup) chartGroup.innerHTML = '<div class="empty-state" style="display:flex;align-items:center;justify-content:center;height:100%;font-size:1.1rem;color:var(--accent-emerald);">✅ No missing values found!</div>';
        }

        const summaryEl = document.getElementById('nullChartSummary');
        if (summaryEl) {
            const completeCols = totalCols - nullCols.length;
            const totalCells = totalCols * Math.max(1, totalRows);
            const completePct = totalCells > 0 ? ((1 - totalNull / totalCells) * 100).toFixed(1) : '100.0';
            const pctNum = parseFloat(completePct);
            let html = '<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.4rem">';
            html += `<div style="font-size:1.4rem;font-weight:700;color:${pctNum >= 95 ? 'var(--accent-emerald)' : pctNum >= 80 ? 'var(--accent-amber)' : 'var(--accent-red)'}">${completePct}%</div>`;
            html += '<div style="font-size:0.8rem;color:var(--text-secondary)">Data Completeness</div></div>';
            if (nullCols.length > 0) {
                html += `<div style="font-size:0.72rem;color:var(--text-dim)">${completeCols}/${totalCols} columns fully complete \u2022 ${nullCols.length} column${nullCols.length > 1 ? 's' : ''} with gaps</div>`;
            } else {
                html += `<div style="font-size:0.72rem;color:var(--accent-emerald)">All ${totalCols} columns are 100% complete \u2014 no gaps in your data!</div>`;
            }
            summaryEl.innerHTML = html;
        }
    }

    async function renderAutoBestCharts(charts) {
        const el = document.getElementById('autoBestCharts');
        const showcase = charts.showcase || [];
        if (showcase.length === 0) {
            el.innerHTML = '<div class="empty-state">No auto-charts generated yet.</div>';
            return;
        }
        const top = showcase.slice(0, 2);
        el.innerHTML = top.map((c, i) =>
            `<div class="card chart-card">
                <div class="gallery-title">${c.x_col}${c.y_col ? ' vs ' + c.y_col : ''} <span class="gallery-score">${c.score}</span></div>
                <div class="chart-container"><canvas id="autoBest${i}"></canvas></div>
            </div>`
        ).join('');

        for (let i = 0; i < top.length; i++) {
            try {
                const c = top[i];
                const result = await Proto.post(`${BASE}/aggregate`, {
                    x_col: c.x_col, y_col: c.y_col || '', agg_func: c.agg_func || 'mean', top_k: 20, sort_order: c.sort_order || 'desc',
                });
                ProtoCharts.fromAggregation(`autoBest${i}`, result, c.chart_type || 'bar', '');
            } catch { /* continue */ }
        }
    }

    /* ── Column Profiles (searchable table with expandable rows) ── */
    function renderColumnProfiles(columnsInfo, rowCount, stats) {
        const el = document.getElementById('columnProfileCards');
        const cols = Object.keys(columnsInfo);

        let html = '<table class="col-profile-table"><thead><tr>';
        html += '<th>Column</th><th>Type</th><th>Non-null</th><th>Unique</th><th>Key Stat</th><th></th>';
        html += '</tr></thead><tbody>';

        cols.forEach(col => {
            const info = columnsInfo[col] || {};
            const dtype = info.type || info.inferred_type || 'unknown';
            const nonNull = info.non_null_count || 0;
            const unique = info.unique_count || 0;
            const total = rowCount || 1;
            const nullPct = ((1 - nonNull / total) * 100).toFixed(1);

            let keyStat = '';
            const numS = (stats.numeric || {})[col];
            const catS = (stats.categorical || {})[col];
            if (numS && !numS.error) {
                keyStat = `Mean: ${Proto.fmt(numS.mean)} · ${Proto.describeSkew(numS.skewness)}`;
            } else if (catS && !catS.error) {
                keyStat = `Top: ${catS.mode || '—'} (${Proto.fmt(catS.mode_pct || 0)}%)`;
            }

            html += `<tr class="col-profile-row" data-col="${Proto.esc(col)}">
                <td><strong>${Proto.esc(col)}</strong></td>
                <td>${Proto.typeBadge(dtype)}</td>
                <td>${Proto.fmt(nonNull)} <span style="color:var(--text-dim);font-size:0.7rem">(${nullPct}% null)</span></td>
                <td>${Proto.fmt(unique)}</td>
                <td style="font-size:0.82rem;color:var(--text-secondary)">${keyStat}</td>
                <td><button class="btn-secondary btn-xs col-expand-btn" data-col="${Proto.esc(col)}">▼</button></td>
            </tr>`;

            // Expandable detail row
            html += `<tr class="col-profile-detail" id="detail-${Proto.esc(col)}" style="display:none"><td colspan="6">`;
            if (numS && !numS.error) {
                html += `<div class="col-detail-grid">
                    <div class="col-detail-item"><span class="col-detail-label">Min</span><span class="col-detail-val">${Proto.fmt(numS.min)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Q1</span><span class="col-detail-val">${Proto.fmt(numS.q1)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Median</span><span class="col-detail-val">${Proto.fmt(numS.median)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Q3</span><span class="col-detail-val">${Proto.fmt(numS.q3)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Max</span><span class="col-detail-val">${Proto.fmt(numS.max)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Std Dev</span><span class="col-detail-val">${Proto.fmt(numS.std)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">How spread out?</span><span class="col-detail-val">${Proto.describeCV(numS.coefficient_of_variation)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Distribution shape</span><span class="col-detail-val">${Proto.describeSkew(numS.skewness)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Extreme values?</span><span class="col-detail-val">${Proto.describeKurtosis(numS.kurtosis)}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Outliers</span><span class="col-detail-val">${numS.outlier_count || 0} (${Proto.fmt(numS.outlier_pct || 0)}%)</span></div>
                </div>`;
            } else if (catS && !catS.error) {
                const topVals = catS.top_values || [];
                html += `<div class="col-detail-grid">
                    <div class="col-detail-item"><span class="col-detail-label">Unique values</span><span class="col-detail-val">${catS.unique_count || 0}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Most common</span><span class="col-detail-val">${catS.mode || '—'}</span></div>
                    <div class="col-detail-item"><span class="col-detail-label">Dominance</span><span class="col-detail-val">${Proto.fmt((catS.dominance_ratio || 0) * 100)}%</span></div>
                </div>`;
                if (topVals.length > 0) {
                    html += '<div style="margin-top:0.5rem"><strong style="font-size:0.75rem;color:var(--text-muted)">TOP VALUES:</strong>';
                    html += '<div class="top-values-bars">';
                    topVals.slice(0, 8).forEach(tv => {
                        const pct = tv.pct || tv.percentage || 0;
                        html += `<div class="top-val-row">
                            <span class="top-val-name">${Proto.esc(String(tv.value))}</span>
                            <div class="top-val-bar-track"><div class="top-val-bar-fill" style="width:${pct}%"></div></div>
                            <span class="top-val-pct">${Proto.fmt(pct)}%</span>
                        </div>`;
                    });
                    html += '</div></div>';
                }
            }
            html += '</td></tr>';
        });

        html += '</tbody></table>';
        el.innerHTML = html;

        // Click to expand
        el.querySelectorAll('.col-expand-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const col = btn.dataset.col;
                const detail = document.getElementById('detail-' + col);
                if (detail) {
                    const visible = detail.style.display !== 'none';
                    detail.style.display = visible ? 'none' : 'table-row';
                    btn.textContent = visible ? '▼' : '▲';
                }
            });
        });

        // Search filter
        const searchInput = document.getElementById('colProfileSearch');
        if (searchInput) {
            searchInput.addEventListener('input', () => {
                const q = searchInput.value.toLowerCase();
                el.querySelectorAll('.col-profile-row').forEach(row => {
                    const col = (row.dataset.col || '').toLowerCase();
                    const match = col.includes(q);
                    row.style.display = match ? '' : 'none';
                    const detail = document.getElementById('detail-' + row.dataset.col);
                    if (detail && !match) detail.style.display = 'none';
                });
            });
        }
    }

    /* ═══════════════════════════════════════════════════════════
       STATISTICS TAB — Compact horizontal rows
       ═══════════════════════════════════════════════════════════ */
    async function loadStats() {
        LOADED.statistics = true;
        try {
            const stats = await Proto.api(`${BASE}/stats`);
            renderNumericStats(stats.numeric || {});
            renderCategoricalStats(stats.categorical || {});
            renderDatetimeStats(stats.datetime || {});
        } catch (err) {
            console.error('Stats failed:', err);
        }
    }

    function renderNumericStats(numStats) {
        const el = document.getElementById('numericStatCards');
        const entries = Object.entries(numStats).filter(([k, v]) => v && !v.error);
        if (entries.length === 0) {
            el.innerHTML = '<div class="empty-state">No numeric columns found.</div>';
            return;
        }

        let html = '<div class="compact-stat-list">';
        entries.forEach(([col, s], idx) => {
            const range = s.max - s.min;
            const meanPct = range > 0 ? ((s.mean - s.min) / range * 100) : 50;
            const medPct = range > 0 ? ((s.median - s.min) / range * 100) : 50;
            const hasHist = s.histogram_counts && s.histogram_counts.length > 0;

            // Key Stat summary line
            const keyStat = `Mean: ${Proto.fmt(s.mean)} · ${Proto.describeSkew(s.skewness)}`;

            html += `
            <div class="compact-stat-row">
                <div class="compact-stat-header">
                    <strong>${Proto.esc(col)}</strong>
                    ${Proto.typeBadge('numeric')}
                    <span style="font-size:0.75rem;color:var(--text-secondary);margin-left:auto" title="Key Stat">📌 ${keyStat}</span>
                </div>
                <div class="compact-stat-body" style="display:grid;grid-template-columns:${hasHist ? '1fr 160px' : '1fr'};gap:1rem;align-items:start">
                    <div>
                        <div class="compact-stat-visual">
                            <div class="range-bar">
                                <div class="range-bar-track">
                                    <div class="range-bar-q" style="left:${range > 0 ? (s.q1 - s.min) / range * 100 : 25}%;width:${range > 0 ? (s.q3 - s.q1) / range * 100 : 50}%"></div>
                                    <div class="range-bar-mean" style="left:${meanPct}%" title="Mean: ${Proto.fmt(s.mean)}"></div>
                                    <div class="range-bar-median" style="left:${medPct}%" title="Median: ${Proto.fmt(s.median)}"></div>
                                </div>
                                <div class="range-bar-labels">
                                    <span>${Proto.fmt(s.min)}</span>
                                    <span style="color:var(--accent-primary-light);font-weight:700">${Proto.fmt(s.mean)}</span>
                                    <span>${Proto.fmt(s.max)}</span>
                                </div>
                            </div>
                        </div>
                        <div class="compact-stat-details">
                            <span title="How the values are spread"><strong>How spread out?</strong> ${Proto.describeCV(s.coefficient_of_variation)}</span>
                            <span title="Shape of the distribution"><strong>Distribution shape:</strong> ${Proto.describeSkew(s.skewness)}</span>
                            <span title="Extreme values / tail heaviness"><strong>Extreme values?</strong> ${Proto.describeKurtosis(s.kurtosis)}</span>
                            <span title="Outlier count"><strong>Outliers:</strong> ${s.outlier_count || 0} (${Proto.fmt(s.outlier_pct || 0)}%)</span>
                        </div>
                        <div class="compact-stat-values">
                            <div class="stat-val-chip"><span class="stat-val-label">Min</span><span class="stat-val-num">${Proto.fmt(s.min)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Q1</span><span class="stat-val-num">${Proto.fmt(s.q1)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Mean</span><span class="stat-val-num">${Proto.fmt(s.mean)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Median</span><span class="stat-val-num">${Proto.fmt(s.median)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Q3</span><span class="stat-val-num">${Proto.fmt(s.q3)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Max</span><span class="stat-val-num">${Proto.fmt(s.max)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">Std Dev</span><span class="stat-val-num">${Proto.fmt(s.std)}</span></div>
                            <div class="stat-val-chip"><span class="stat-val-label">IQR</span><span class="stat-val-num">${Proto.fmt(s.q3 - s.q1)}</span></div>
                        </div>
                    </div>
                    ${hasHist ? `<div style="height:80px"><canvas id="hist_${idx}"></canvas></div>` : ''}
                </div>
            </div>`;
        });
        html += '</div>';
        el.innerHTML = html;

        // Render inline histograms after DOM is ready
        requestAnimationFrame(() => {
            entries.forEach(([col, s], idx) => {
                if (!s.histogram_counts || !s.histogram_counts.length) return;
                const canvas = document.getElementById(`hist_${idx}`);
                if (!canvas) return;
                const bins = s.histogram_bins || [];
                const labels = s.histogram_counts.map((_, i) => {
                    if (bins[i] !== undefined && bins[i + 1] !== undefined) return Proto.fmt(bins[i]);
                    return '';
                });
                new Chart(canvas, {
                    type: 'bar',
                    data: { labels, datasets: [{ data: s.histogram_counts, backgroundColor: 'rgba(99,102,241,0.5)', borderColor: 'rgba(99,102,241,0.8)', borderWidth: 1, borderRadius: 2 }] },
                    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { title: (t) => { const i = t[0].dataIndex; return bins[i] !== undefined ? `${Proto.fmt(bins[i])} – ${Proto.fmt(bins[i + 1])}` : ''; } } } }, scales: { x: { display: false }, y: { display: false } }, animation: false }
                });
            });
        });
    }

    function renderCategoricalStats(catStats) {
        const el = document.getElementById('categoricalStatCards');
        const entries = Object.entries(catStats).filter(([k, v]) => v && !v.error);
        if (entries.length === 0) {
            el.innerHTML = '<div class="empty-state">No categorical columns found.</div>';
            return;
        }

        let html = '<div class="compact-stat-list">';
        entries.forEach(([col, s]) => {
            // Handle top_values as array or object (dict)
            let rawTop = s.top_values || [];
            if (rawTop && !Array.isArray(rawTop)) {
                // Convert {value: count, ...} dict to [{value, pct}, ...]
                const total = Object.values(rawTop).reduce((a, b) => a + b, 0) || 1;
                rawTop = Object.entries(rawTop).map(([v, c]) => ({ value: v, pct: (c / total) * 100 }));
            }
            const topVals = rawTop.slice(0, 5);
            html += `
            <div class="compact-stat-row">
                <div class="compact-stat-header">
                    <strong>${Proto.esc(col)}</strong>
                    ${Proto.typeBadge('categorical')}
                    <span style="font-size:0.75rem;color:var(--text-muted);margin-left:auto">${s.unique_count || 0} unique</span>
                </div>
                <div class="compact-stat-body">
                    <div class="top-values-bars">
                        ${topVals.map(tv => {
                const pct = tv.pct || tv.percentage || 0;
                return `<div class="top-val-row">
                                <span class="top-val-name">${Proto.esc(String(tv.value))}</span>
                                <div class="top-val-bar-track"><div class="top-val-bar-fill" style="width:${Math.min(100, pct)}%"></div></div>
                                <span class="top-val-pct">${Proto.fmt(pct)}%</span>
                            </div>`;
            }).join('')}
                    </div>
                    <div class="compact-stat-details" style="margin-top:0.4rem">
                        <span><strong>Most common:</strong> ${Proto.esc(s.mode || '—')} (${Proto.fmt(s.mode_pct || 0)}%)</span>
                        <span><strong>Dominance:</strong> ${Proto.fmt((s.dominance_ratio || 0) * 100)}%</span>
                        <span><strong>Diversity:</strong> ${Proto.describeCV(1 / (s.dominance_ratio || 1))}</span>
                        <span><strong>Non-null:</strong> ${Proto.fmt(s.non_null_count || 0)} ${s.null_count ? '(' + Proto.fmt(s.null_count) + ' missing)' : ''}</span>
                    </div>
                </div>
            </div>`;
        });
        html += '</div>';
        el.innerHTML = html;
    }

    function renderDatetimeStats(dtStats) {
        const el = document.getElementById('datetimeStatCards');
        const entries = Object.entries(dtStats).filter(([k, v]) => v && !v.error);
        if (entries.length === 0) {
            el.innerHTML = '<div class="empty-state">No datetime columns found.</div>';
            return;
        }
        el.innerHTML = entries.map(([col, s]) =>
            `<div class="col-stat-card">
                <div class="col-stat-header">
                    <span class="col-stat-name">${Proto.esc(col)}</span>
                    ${Proto.typeBadge('datetime')}
                </div>
                <div class="col-stat-mini-grid">
                    <div class="col-mini-stat"><span class="col-mini-label">Earliest</span><span class="col-mini-value">${s.min || '—'}</span></div>
                    <div class="col-mini-stat"><span class="col-mini-label">Latest</span><span class="col-mini-value">${s.max || '—'}</span></div>
                    <div class="col-mini-stat"><span class="col-mini-label">Span</span><span class="col-mini-value">${s.range_description || '—'}</span></div>
                    <div class="col-mini-stat"><span class="col-mini-label">Non-null</span><span class="col-mini-value">${Proto.fmt(s.non_null_count || 0)}</span></div>
                </div>
            </div>`
        ).join('');
    }

    /* ═══════════════════════════════════════════════════════════
       CORRELATIONS TAB — Divergent bar + three sections
       ═══════════════════════════════════════════════════════════ */
    async function loadCorrelations() {
        LOADED.correlations = true;
        try {
            const corr = await Proto.api(`${BASE}/correlations`);

            // ── Store correlation matrix data for CSV export ──
            const matrix = corr.matrix || {};
            const mCols = Object.keys(matrix);
            if (mCols.length >= 2) {
                Proto._exportData['corrHeatmap'] = {
                    headers: ['', ...mCols],
                    rows: mCols.map(r => [r, ...mCols.map(c => (matrix[r]?.[c] ?? '').toString())])
                };
            }

            // Divergent bar chart of top pairs (full width)
            const topPairs = corr.top_pairs || [];
            if (topPairs.length > 0) {
                const labels = topPairs.slice(0, 15).map(p => `${p.col_a} ↔ ${p.col_b}`);
                const values = topPairs.slice(0, 15).map(p => p.pearson);
                ProtoCharts.divergentBar('corrDivergentBar', labels, values, 'Top Correlation Pairs');
            }

            // Categorized correlations
            const cat = corr.categorized || {};
            renderCorrSection('corrStrongestList', cat.strongest || [], 'strongest');
            renderCorrSection('corrInverseList', cat.inverse || [], 'inverse');
            renderCorrSection('corrIndependentList', cat.independent || [], 'independent');

            // Cramér's V
            const cramers = corr.cramers_v || {};
            const cvPairs = cramers.pairs || [];
            if (cvPairs.length > 0) {
                document.getElementById('cramersVList').innerHTML = cvPairs.slice(0, 10).map(p =>
                    `<div class="corr-pair">
                        <span class="corr-cols">${Proto.esc(p.col_a)} ↔ ${Proto.esc(p.col_b)}</span>
                        <span class="corr-value ${p.v >= 0.3 ? 'corr-strong' : p.v >= 0.15 ? 'corr-moderate' : 'corr-weak'}">${(p.v || 0).toFixed(3)}</span>
                    </div>`
                ).join('');
            } else {
                document.getElementById('cramersVList').innerHTML = '<div class="empty-state">No categorical associations found.</div>';
            }

            // Missingness
            const miss = corr.missingness || {};
            const mc = miss.columns_with_nulls || [];
            if (mc.length > 0) {
                document.getElementById('missingnessInfo').innerHTML =
                    `<p style="margin-bottom:0.6rem;color:var(--text-secondary)">${mc.length} column(s) have missing values</p>` +
                    mc.slice(0, 10).map(c =>
                        `<div class="quality-bar">
                            <span class="quality-bar-label">${Proto.esc(c.column)}</span>
                            <div class="quality-bar-track"><div class="quality-bar-fill" style="width:${c.pct}%;background:${c.pct > 30 ? 'var(--accent-red)' : 'var(--accent-amber)'}"></div></div>
                            <span class="quality-bar-value">${c.pct.toFixed(1)}%</span>
                        </div>`
                    ).join('');
            } else {
                document.getElementById('missingnessInfo').innerHTML = '<div class="empty-state">✅ No missing data patterns found.</div>';
            }
        } catch (err) {
            console.error('Correlations failed:', err);
        }
    }

    function renderCorrSection(elementId, pairs, type) {
        const el = document.getElementById(elementId);
        if (!el) return;
        if (pairs.length === 0) {
            el.innerHTML = '<div class="empty-state" style="padding:1rem;">No pairs found</div>';
            return;
        }
        el.innerHTML = pairs.slice(0, 8).map(p => {
            const r = p.pearson;
            const cls = Math.abs(r) >= 0.7 ? 'corr-strong' : Math.abs(r) >= 0.5 ? 'corr-moderate' : 'corr-weak';
            const emoji = type === 'strongest' ? '🟢' : type === 'inverse' ? '🔴' : '⚪';
            return `<div class="corr-pair">
                <span class="corr-cols">${emoji} ${Proto.esc(p.col_a)} ↔ ${Proto.esc(p.col_b)}</span>
                <span class="corr-value ${cls}">${r.toFixed(3)}</span>
            </div>`;
        }).join('');
    }

    /** Render an interactive correlation heatmap on a canvas */
    function _renderCorrHeatmap(cols, matrix) {
        const canvas = document.getElementById('corrHeatmapCanvas');
        if (!canvas) return;
        const wrap = document.getElementById('corrHeatmapWrap');
        const n = cols.length;
        const cellSize = Math.min(40, Math.max(18, Math.floor(360 / n)));
        const labelW = Math.min(80, Math.max(40, cellSize * 2.5));
        const w = labelW + n * cellSize + 10;
        const h = labelW + n * cellSize + 10;
        canvas.width = w * 2; canvas.height = h * 2;
        canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
        const ctx = canvas.getContext('2d');
        ctx.scale(2, 2);
        ctx.clearRect(0, 0, w, h);

        // Color interpolation: -1 → red, 0 → dark, +1 → blue
        function corrColor(v) {
            if (v >= 0) {
                const t = Math.min(1, v);
                return `rgba(99, ${Math.round(102 + 153 * t)}, ${Math.round(241 * t + 100 * (1 - t))}, ${0.3 + 0.7 * t})`;
            } else {
                const t = Math.min(1, -v);
                return `rgba(${Math.round(239 * t + 100 * (1 - t))}, ${Math.round(68 * t + 100 * (1 - t))}, ${Math.round(68 * t + 100 * (1 - t))}, ${0.3 + 0.7 * t})`;
            }
        }

        // Draw column labels (top, rotated)
        ctx.save();
        ctx.font = `${Math.min(10, cellSize * 0.5)}px Inter, sans - serif`;
        ctx.fillStyle = '#94a3b8';
        ctx.textAlign = 'left';
        cols.forEach((col, i) => {
            ctx.save();
            ctx.translate(labelW + i * cellSize + cellSize / 2, labelW - 4);
            ctx.rotate(-Math.PI / 4);
            const label = col.length > 10 ? col.slice(0, 9) + '…' : col;
            ctx.fillText(label, 0, 0);
            ctx.restore();
        });
        ctx.restore();

        // Draw row labels (left)
        ctx.font = `${Math.min(10, cellSize * 0.5)}px Inter, sans - serif`;
        ctx.fillStyle = '#94a3b8';
        ctx.textAlign = 'right';
        cols.forEach((col, i) => {
            const label = col.length > 10 ? col.slice(0, 9) + '…' : col;
            ctx.fillText(label, labelW - 4, labelW + i * cellSize + cellSize / 2 + 3);
        });

        // Draw cells
        cols.forEach((row, ri) => {
            cols.forEach((col, ci) => {
                const v = matrix[row]?.[col];
                if (v === undefined || v === null) return;
                const x = labelW + ci * cellSize;
                const y = labelW + ri * cellSize;

                ctx.fillStyle = corrColor(v);
                ctx.fillRect(x + 1, y + 1, cellSize - 2, cellSize - 2);

                // Cell text if cells are large enough
                if (cellSize >= 24) {
                    ctx.fillStyle = Math.abs(v) > 0.5 ? '#fff' : '#94a3b8';
                    ctx.font = `600 ${Math.min(9, cellSize * 0.35)}px Inter, sans - serif`;
                    ctx.textAlign = 'center';
                    ctx.fillText(v.toFixed(2), x + cellSize / 2, y + cellSize / 2 + 3);
                }
            });
        });

        // Tooltip on hover
        const tooltip = document.createElement('div');
        tooltip.style.cssText = 'position:absolute;display:none;background:rgba(15,23,42,0.95);color:#e2e8f0;padding:6px 10px;border-radius:8px;font-size:0.75rem;pointer-events:none;z-index:999;white-space:nowrap;border:1px solid rgba(99,102,241,0.3)';
        wrap.appendChild(tooltip);

        canvas.addEventListener('mousemove', (e) => {
            const rect = canvas.getBoundingClientRect();
            const mx = (e.clientX - rect.left);
            const my = (e.clientY - rect.top);
            const ci = Math.floor((mx - labelW) / cellSize);
            const ri = Math.floor((my - labelW) / cellSize);
            if (ci >= 0 && ci < n && ri >= 0 && ri < n) {
                const v = matrix[cols[ri]]?.[cols[ci]];
                if (v !== undefined) {
                    tooltip.style.display = 'block';
                    tooltip.style.left = (mx + 12) + 'px';
                    tooltip.style.top = (my - 20) + 'px';
                    tooltip.innerHTML = `< strong > ${cols[ri]}</strong > ↔ <strong>${cols[ci]}</strong><br>r = ${v.toFixed(4)}`;
                    return;
                }
            }
            tooltip.style.display = 'none';
        });
        canvas.addEventListener('mouseleave', () => { tooltip.style.display = 'none'; });
    }

    /* ═══════════════════════════════════════════════════════════
       CHART BUILDER TAB — with smart recommendations
       ═══════════════════════════════════════════════════════════ */
    let _chartScores = null;

    async function initChartBuilder() {
        LOADED.chartBuilder = true;
        const xSel = document.getElementById('xSelect');
        const ySel = document.getElementById('ySelect');
        const cols = Object.keys(SCHEMA.columns || {});

        cols.forEach(c => {
            xSel.innerHTML += `<option value="${Proto.esc(c)}">${Proto.esc(c)}</option>`;
            ySel.innerHTML += `<option value="${Proto.esc(c)}">${Proto.esc(c)}</option>`;
        });

        // Fetch chart scores for smart recommendations
        try { _chartScores = await Proto.api(`${BASE}/charts`); } catch (e) { _chartScores = null; }

        // Smart recommendation on X column change
        xSel.addEventListener('change', () => _onXColumnChange());
        document.getElementById('runChartBtn').addEventListener('click', runChart);

        // Add recommendation badge container after controls
        const controls = document.querySelector('.chart-controls');
        if (controls && !document.getElementById('chartRecommendation')) {
            const badge = document.createElement('div');
            badge.id = 'chartRecommendation';
            badge.style.cssText = 'grid-column:1/-1;margin-top:0.5rem;';
            controls.appendChild(badge);
        }
    }

    function _onXColumnChange() {
        const xCol = document.getElementById('xSelect').value;
        const recEl = document.getElementById('chartRecommendation');
        if (!xCol || !_chartScores || !recEl) { if (recEl) recEl.innerHTML = ''; return; }

        const all = [...(_chartScores.showcase || []), ...(_chartScores.recommended || []), ...(_chartScores.available || [])];
        const matches = all.filter(c => c.x_col === xCol).sort((a, b) => b.score - a.score);

        if (matches.length === 0) {
            recEl.innerHTML = '<div style="padding:0.5rem 1rem;background:rgba(245,158,11,0.1);border-radius:8px;font-size:0.8rem;color:var(--accent-amber)">⚠️ No strong recommendations — try Count aggregation.</div>';
            return;
        }
        const best = matches[0];
        const ySel = document.getElementById('ySelect');
        if (best.y_col) { ySel.value = best.y_col; } else { ySel.value = ''; }

        const typeMap = { 'bar_agg': { c: 'bar', a: 'mean' }, 'bar_frequency': { c: 'bar', a: 'count' }, 'scatter': { c: 'line', a: 'mean' }, 'pie': { c: 'pie', a: 'count' }, 'histogram': { c: 'bar', a: 'count' }, 'boxplot': { c: 'bar', a: 'mean' }, 'line_ts': { c: 'line', a: 'mean' }, 'line_count': { c: 'line', a: 'count' }, 'stacked_bar': { c: 'bar', a: 'count' } };
        const m = typeMap[best.chart_type] || { c: 'bar', a: 'count' };
        document.getElementById('chartTypeSelect').value = m.c;
        document.getElementById('aggSelect').value = best.y_col ? m.a : 'count';

        const scoreColor = best.score >= 75 ? '#10b981' : best.score >= 50 ? '#6366f1' : '#f59e0b';
        const reason = best.reason || 'Statistically relevant combination';
        let altHtml = '';
        if (matches.length > 1) {
            altHtml = `<div style="margin-top:0.6rem;display:flex;gap:0.3rem;flex-wrap:wrap;align-items:center"><span style="font-size:0.65rem;color:var(--text-dim)">Also try:</span>` +
                matches.slice(1, 4).map(mt => {
                    const mm = typeMap[mt.chart_type] || { c: 'bar', a: 'count' };
                    return `<span style="cursor:pointer;padding:0.2rem 0.5rem;background:rgba(99,102,241,0.1);border-radius:4px;font-size:0.7rem" onclick="document.getElementById('ySelect').value='${mt.y_col || ''}';document.getElementById('chartTypeSelect').value='${mm.c}';document.getElementById('aggSelect').value='${mt.y_col ? mm.a : 'count'}'">${mt.y_col ? mt.x_col + ' × ' + mt.y_col : mt.x_col} (${mt.score})</span>`;
                }).join(' ') + '</div>';
        }

        let badHtml = '';
        const worst = matches.filter(m => m.relevance_note && m.relevance_note.includes('Low') || m.score < 15);
        if (worst.length > 0) {
            badHtml = `<div style="margin-top:0.8rem;padding-top:0.6rem;border-top:1px dashed rgba(255,255,255,0.1)">
                <div style="font-size:0.65rem;font-weight:700;color:var(--accent-red);margin-bottom:0.3rem">⚠️ NOT RECOMMENDED</div>
                <div style="display:flex;gap:0.4rem;flex-direction:column">
                ${worst.slice(0, 2).map(w => `
                    <div style="display:flex;align-items:center;gap:0.4rem;font-size:0.75rem;color:var(--text-secondary)">
                        <span style="color:var(--text-dim);text-decoration:line-through">${w.y_col ? w.x_col + ' × ' + w.y_col : w.x_col}</span>
                        <span style="font-size:0.65rem;background:rgba(239,68,68,0.1);color:var(--accent-red);padding:0.1rem 0.3rem;border-radius:4px">${Proto.esc(w.relevance_note || 'Negligible relationship')}</span>
                    </div>
                `).join('')}
                </div>
            </div>`;
        }

        recEl.innerHTML = `<div style="padding:0.6rem 1rem;background:rgba(16,185,129,0.08);border:1px solid ${scoreColor}30;border-radius:10px;">
            <div style="display:flex;align-items:center;gap:0.5rem">
                <span style="background:${scoreColor};color:#fff;padding:0.15rem 0.5rem;border-radius:6px;font-size:0.65rem;font-weight:700">💡 RECOMMENDED</span>
                <span style="font-size:0.8rem;font-weight:600">${best.y_col ? best.x_col + ' × ' + best.y_col : best.x_col}</span>
                <span style="font-size:0.7rem;color:var(--text-dim)">Score: ${best.score}/100</span>
            </div>
            <div style="font-size:0.75rem;color:var(--text-secondary);margin-top:0.4rem">${Proto.esc(reason)}</div>
            ${altHtml}
            ${badHtml}
        </div>`;
    }

    async function runChart() {
        const xCol = document.getElementById('xSelect').value;
        const yCol = document.getElementById('ySelect').value;
        const agg = document.getElementById('aggSelect').value;
        const chartType = document.getElementById('chartTypeSelect').value;
        const topK = parseInt(document.getElementById('topKInput').value) || 20;
        const warnEl = document.getElementById('chartWarnings');

        if (!xCol) {
            warnEl.innerHTML = '<div class="warning-badge">⚠️ Select an X axis column</div>';
            return;
        }

        // Validate column combination
        const xInfo = (SCHEMA.columns || {})[xCol];
        const yInfo = yCol ? (SCHEMA.columns || {})[yCol] : null;
        const xType = xInfo ? (xInfo.type || xInfo.inferred_type || '').toLowerCase() : '';
        const yType = yInfo ? (yInfo.type || yInfo.inferred_type || '').toLowerCase() : '';

        // Check invalid combinations
        if (xCol && yCol && xCol === yCol) {
            warnEl.innerHTML = '<div class="warning-badge">⚠️ X and Y columns are the same. Please select different columns.</div>';
            return;
        }
        if (yCol && xType.includes('numeric') && yType.includes('categorical') && agg !== 'count') {
            warnEl.innerHTML = `<div class="warning-badge">⚠️ Cannot compute ${agg}() on categorical column "${yCol}". Try setting X to a categorical column, or change aggregation to Count.</div>`;
            return;
        }
        if (yCol && (yType.includes('categorical') || yType.includes('high_cardinality')) && !['count'].includes(agg)) {
            warnEl.innerHTML = `<div class="warning-badge">⚠️ Column "${yCol}" is categorical — only Count aggregation works. Change aggregation to Count, or pick a numeric Y column.</div>`;
            return;
        }

        warnEl.innerHTML = '';
        try {
            const result = await Proto.post(`${BASE}/aggregate`, {
                x_col: xCol, y_col: yCol || '', agg_func: agg, top_k: topK, sort_order: 'desc',
            });

            if (!result.labels || result.labels.length === 0) {
                warnEl.innerHTML = '<div class="warning-badge">⚠️ This column combination produced no plottable data. Try a different pair.</div>';
                return;
            }

            const title = yCol ? `${agg}(${yCol}) by ${xCol}` : `Count by ${xCol}`;
            ProtoCharts.fromAggregation('mainChart', result, chartType, title);

            // Chart inference
            if (result.labels && result.values) {
                const inference = Proto.generateChartInference(result.labels, result.values, chartType, xCol, yCol, agg);
                document.getElementById('chartMeta').innerHTML =
                    `<div class="chart-inference">💡 ${inference}</div>` +
                    (result.warnings ? result.warnings.map(w => `<div class="warning-badge">⚠️ ${w}</div>`).join('') : '');
            }
        } catch (err) {
            warnEl.innerHTML = `<div class="warning-badge">❌ ${err.message}</div>`;
        }
    }

    /* ═══════════════════════════════════════════════════════════
       AUTO CHARTS GALLERY — with AI inference text
       ═══════════════════════════════════════════════════════════ */
    async function loadGallery() {
        LOADED.gallery = true;
        try {
            const charts = await Proto.api(`${BASE}/charts`);
            renderGallerySection('showcaseGallery', 'showcaseCount', charts.showcase || []);
            renderGallerySection('recommendedGallery', 'recommendedCount', charts.recommended || []);
        } catch (err) {
            console.error('Gallery failed:', err);
        }
    }

    async function renderGallerySection(containerId, countId, items) {
        const el = document.getElementById(containerId);
        const countEl = document.getElementById(countId);
        countEl.textContent = items.length;

        if (items.length === 0) {
            el.innerHTML = '<div class="empty-state">No charts in this category.</div>';
            return;
        }

        el.innerHTML = items.map((c, i) => {
            // Determine relevance badge color
            const note = c.relevance_note || '';
            let badgeColor = 'var(--text-dim)';
            let badgeBg = 'rgba(100,116,139,0.1)';
            if (note.startsWith('🟢')) { badgeColor = 'var(--accent-emerald)'; badgeBg = 'rgba(16,185,129,0.1)'; }
            else if (note.startsWith('🟡')) { badgeColor = 'var(--accent-amber)'; badgeBg = 'rgba(245,158,11,0.1)'; }
            else if (note.startsWith('\u26d4')) { badgeColor = 'var(--accent-red)'; badgeBg = 'rgba(239,68,68,0.12)'; }

            return `<div class="gallery-item">
                <div class="gallery-title">
                    ${Proto.esc(c.x_col)}${c.y_col ? ' vs ' + Proto.esc(c.y_col) : ''} (${c.chart_type})
                    <span class="gallery-score">${c.score}</span>
                </div>
                ${note ? `<div style="font-size:0.7rem;padding:2px 8px;margin:-0.2rem 0 0.3rem;color:${badgeColor};background:${badgeBg};border-radius:6px;display:inline-block">${Proto.esc(note)}</div>` : ''}
                <div class="chart-container chart-container-sm"><canvas id="gallery_${containerId}_${i}"></canvas></div>
                <div class="chart-inference" id="inference_${containerId}_${i}">Loading insight...</div>
                <div class="gallery-item-actions">
                    <button class="gallery-download-btn" data-canvas-id="gallery_${containerId}_${i}" data-chart-name="${Proto.esc(c.x_col)}${c.y_col ? '_vs_' + Proto.esc(c.y_col) : ''}_${c.chart_type}" data-chart-title="${Proto.esc(c.x_col)}${c.y_col ? ' vs ' + Proto.esc(c.y_col) : ''}" data-x-col="${Proto.esc(c.x_col)}" data-y-col="${Proto.esc(c.y_col || '')}" data-agg="${Proto.esc(c.agg_func || 'count')}" data-chart-type="${Proto.esc(c.chart_type)}" title="Download chart as PNG">⬇️ Download</button>
                </div>
                <div class="chart-meta" style="margin-top:0.3rem;font-size:0.75rem;color:var(--text-dim)">${Proto.esc(c.reason || '')}</div>
            </div>`;
        }).join('');

        // Attach download click handlers — render with light background + axes + title
        el.querySelectorAll('.gallery-download-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const canvasId = btn.dataset.canvasId;
                const chartName = btn.dataset.chartName || 'chart';
                const chartTitle = btn.dataset.chartTitle || chartName;
                const srcCanvas = document.getElementById(canvasId);
                if (!srcCanvas) return;

                // Get Chart.js instance to temporarily switch to light theme
                const chartInst = ProtoCharts.instances[canvasId];

                // Save original styles and switch to light theme for export
                let origOptions = null;
                if (chartInst) {
                    origOptions = JSON.parse(JSON.stringify(chartInst.options));
                    const opts = chartInst.options;

                    // Light-theme colors for export
                    const darkText = '#1e293b';
                    const dimText = '#475569';
                    const gridColor = 'rgba(100,116,139,0.15)';

                    // Update scales to use dark text on white background
                    if (opts.scales) {
                        for (const axis of Object.values(opts.scales)) {
                            if (axis.ticks) { axis.ticks.color = dimText; }
                            if (axis.grid) { axis.grid.color = gridColor; }
                            if (axis.title) { axis.title.color = dimText; axis.title.display = true; }
                        }
                    }
                    // Update legend and title
                    if (opts.plugins) {
                        if (opts.plugins.legend && opts.plugins.legend.labels) {
                            opts.plugins.legend.labels.color = dimText;
                        }
                        if (opts.plugins.legend) {
                            opts.plugins.legend.display = true;
                        }
                        if (opts.plugins.title) {
                            opts.plugins.title.display = false;
                        }
                    }
                    // Disable animation for instant re-render
                    opts.animation = false;
                    chartInst.update('none');
                }

                // Create off-screen canvas with white bg + title + footer
                const pad = 40;
                const headerH = 40;
                const footerH = 28;
                const offscreen = document.createElement('canvas');
                offscreen.width = srcCanvas.width + pad * 2;
                offscreen.height = srcCanvas.height + pad + headerH + footerH;
                const ctx = offscreen.getContext('2d');

                // White background
                ctx.fillStyle = '#ffffff';
                ctx.fillRect(0, 0, offscreen.width, offscreen.height);

                // Header title
                ctx.fillStyle = '#1e293b';
                ctx.font = 'bold 16px "Segoe UI", system-ui, sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText(chartTitle, offscreen.width / 2, headerH - 10);

                // Subtitle: axis meaning
                const xCol = btn.dataset.xCol || '';
                const yCol = btn.dataset.yCol || '';
                const aggFunc = btn.dataset.agg || 'count';
                const cType = btn.dataset.chartType || 'bar';
                let subtitle = '';
                if (yCol && aggFunc !== 'count') {
                    subtitle = `${aggFunc.charAt(0).toUpperCase() + aggFunc.slice(1)} of ${yCol} by ${xCol}`;
                } else if (yCol) {
                    subtitle = `X: ${xCol}  ·  Y: ${yCol}`;
                } else {
                    subtitle = `Distribution of ${xCol}`;
                }
                ctx.fillStyle = '#64748b';
                ctx.font = '11px "Segoe UI", system-ui, sans-serif';
                ctx.fillText(subtitle, offscreen.width / 2, headerH + 4);

                // Draw chart canvas
                ctx.drawImage(srcCanvas, pad, headerH + 14);

                // Footer: "Generated by Ekam"
                ctx.fillStyle = '#94a3b8';
                ctx.font = '11px system-ui';
                ctx.textAlign = 'right';
                ctx.fillText('Generated by Ekam', offscreen.width - pad, offscreen.height - 10);

                // Download
                const link = document.createElement('a');
                link.download = `${chartName}.png`;
                link.href = offscreen.toDataURL('image/png');
                link.click();

                // Restore original dark theme options
                if (chartInst && origOptions) {
                    chartInst.options = origOptions;
                    chartInst.options.animation = { duration: 700, easing: 'easeOutQuart' };
                    chartInst.update('none');
                }
            });
        });

        // Load each chart + inference
        for (let i = 0; i < items.length; i++) {
            try {
                const c = items[i];
                const result = await Proto.post(`${BASE}/aggregate`, {
                    x_col: c.x_col, y_col: c.y_col || '', agg_func: c.agg_func || 'mean', top_k: 20, sort_order: c.sort_order || 'desc',
                });

                const canvasId = `gallery_${containerId}_${i}`;
                ProtoCharts.fromAggregation(canvasId, result, c.chart_type || 'bar', '');

                // AI inference text
                const inferenceEl = document.getElementById(`inference_${containerId}_${i}`);
                if (inferenceEl && result.labels && result.values) {
                    const inference = Proto.generateChartInference(
                        result.labels, result.values, c.chart_type, c.x_col, c.y_col, c.agg_func
                    );
                    inferenceEl.innerHTML = inference ? `💡 ${inference}` : '';
                }
            } catch { /* continue rendering others */ }
        }
    }

    /* ═══════════════════════════════════════════════════════════
       FORECAST TAB — with tier info
       ═══════════════════════════════════════════════════════════ */
    async function loadForecast() {
        LOADED.forecast = true;
        try {
            const tsInfo = await Proto.api(`${BASE}/ts_info`);

            if (!tsInfo.is_ts) {
                document.getElementById('forecastNotAvailable').style.display = 'block';
                document.getElementById('forecastReason').textContent = tsInfo.reason || 'Not enough data for forecasting.';
                return;
            }

            document.getElementById('forecastAvailable').style.display = 'block';

            // Show tier info
            const tierEl = document.getElementById('forecastTierInfo');
            if (tierEl && tsInfo.tier_info) {
                const tier = tsInfo.tier || 'basic';
                const tiers = tsInfo.tier_info;
                tierEl.innerHTML = `
                    <h3><span class="icon">📊</span> Available Models (${tsInfo.n_points || 0} data points — ${tier} tier)</h3>
                    <div class="forecast-tiers">
                        ${Object.entries(tiers).map(([t, info]) => {
                    const active = (t === 'basic' || (t === 'intermediate' && (tier === 'intermediate' || tier === 'advanced')) || (t === 'advanced' && tier === 'advanced'));
                    return `<div class="tier-badge ${active ? 'tier-active' : 'tier-locked'}">
                                <strong>${info.min}+ pts</strong>
                                <span>${info.models.join(', ')}</span>
                                ${active ? '✅' : '🔒'}
                            </div>`;
                }).join('')}
                    </div>`;
            }

            // Populate selects
            const dtSel = document.getElementById('forecastDtCol');
            const valSel = document.getElementById('forecastValCol');
            dtSel.innerHTML = `<option value="${tsInfo.datetime_col}">${tsInfo.datetime_col}</option>`;
            (tsInfo.value_cols || []).forEach(c => {
                valSel.innerHTML += `<option value="${c}">${c}</option>`;
            });

            document.getElementById('runForecastBtn').addEventListener('click', runForecast);
            // Trend analysis button
            const trendBtn = document.getElementById('runTrendBtn');
            if (trendBtn) trendBtn.addEventListener('click', runTrendAnalysis);
        } catch (err) {
            console.error('Forecast init failed:', err);
        }
    }

    async function runForecast() {
        const btn = document.getElementById('runForecastBtn');
        const dtCol = document.getElementById('forecastDtCol').value;
        const valCol = document.getElementById('forecastValCol').value;
        const periods = parseInt(document.getElementById('forecastPeriods').value) || 30;
        const frequency = document.getElementById('forecastFrequency')?.value || 'auto';

        btn.disabled = true;
        btn.textContent = 'Running...';

        try {
            const result = await Proto.post(`${BASE}/forecast`, {
                datetime_col: dtCol, value_col: valCol, periods, frequency,
            });

            if (result.error) {
                document.getElementById('forecastMetrics').innerHTML = `<div class="warning-badge">❌ ${result.error}</div>`;
                return;
            }

            // Render forecast chart with optional trend line
            ProtoCharts.forecast('forecastChart', result.historical, result.forecast,
                `${valCol} — Forecast (${result.best_model})`);

            // Add trend line overlay if available
            if (result.trend_line && result.trend_line.values) {
                const chartInst = ProtoCharts.instances['forecastChart'];
                if (chartInst) {
                    const trendData = result.trend_line.values;
                    const n = result.historical.dates.length;
                    // Pad to match combined labels length
                    const allLabels = [...result.historical.dates, ...result.forecast.dates];
                    const trendPadded = trendData.slice(0, allLabels.length);
                    while (trendPadded.length < allLabels.length) trendPadded.push(null);
                    chartInst.data.datasets.push({
                        label: `Trend (${result.trend_line.direction})`,
                        data: trendPadded,
                        borderColor: '#f59e0b',
                        borderWidth: 2,
                        borderDash: [8, 4],
                        fill: false,
                        pointRadius: 0,
                        tension: 0,
                    });
                    chartInst.update();
                }
                // Show trend info
                const trendInfo = document.getElementById('forecastTrendInfo');
                if (trendInfo) {
                    trendInfo.style.display = 'block';
                    trendInfo.innerHTML = `<div style="padding:0.8rem;font-size:0.85rem">
                        <strong>📈 Trend:</strong> ${result.trend_line.description}
                    </div>`;
                }
            }

            // Render residual chart if available
            if (result.residuals && result.residuals.values) {
                const rWrap = document.getElementById('forecastResidualWrap');
                if (rWrap) {
                    rWrap.style.display = 'block';
                    const rVals = result.residuals.values;
                    const rDates = result.residuals.dates;
                    ProtoCharts.create('forecastResidualChart', {
                        type: 'bar',
                        data: {
                            labels: rDates,
                            datasets: [{
                                label: 'Residual',
                                data: rVals,
                                backgroundColor: rVals.map(v => v >= 0 ? 'rgba(52,211,153,0.6)' : 'rgba(248,113,113,0.6)'),
                                borderColor: rVals.map(v => v >= 0 ? '#34d399' : '#f87171'),
                                borderWidth: 1,
                                borderRadius: 3,
                            }]
                        },
                        options: {
                            responsive: true, maintainAspectRatio: false,
                            plugins: { legend: { display: false }, title: { display: false } },
                            scales: {
                                x: { ticks: { color: '#64748b', font: { size: 9 }, maxTicksLimit: 10 }, grid: { color: 'rgba(148,163,184,0.06)' } },
                                y: { ticks: { color: '#64748b' }, grid: { color: 'rgba(148,163,184,0.06)' } },
                            },
                        },
                    });
                }
            }

            // Render model comparison + warnings
            let html = '';
            if (result.warnings && result.warnings.length > 0) {
                html += `<div class="chart-warnings" style="margin-bottom:0.8rem">${result.warnings.map(w => `<div class="warning-badge">⚠️ ${w}</div>`).join('')}</div>`;
            }

            // Meta info
            const meta = result.meta || {};
            html += `<div class="card" style="margin-top:1rem;padding:1rem">
                <div style="display:flex;gap:1.5rem;flex-wrap:wrap;font-size:0.85rem;color:var(--text-secondary)">
                    <span>🏆 Best: <strong style="color:var(--accent-emerald)">${result.best_model}</strong></span>
                    <span>📊 Tier: <strong>${meta.tier}</strong></span>
                    <span>📏 Points: <strong>${meta.n_points}</strong></span>
                    <span>🎚️ Noise: <strong>${meta.noise_level}</strong></span>
                    <span>📅 Freq: <strong>${meta.frequency_label || meta.frequency}</strong></span>
                    ${meta.seasonality_period ? `<span>🔄 Season: <strong>${meta.seasonality_period}</strong></span>` : ''}
                </div>
            </div>`;

            // Model cards
            html += '<div class="forecast-models">';
            for (const [name, m] of Object.entries(result.models || {})) {
                const isBest = name === result.best_model;
                html += `<div class="model-card ${isBest ? 'model-best' : ''}">
                    <div class="model-name">${name} ${isBest ? '🏆' : ''}</div>
                    <div class="model-metric">MAE: <span>${Proto.fmt(m.mae)}</span></div>
                    <div class="model-metric">RMSE: <span>${Proto.fmt(m.rmse)}</span></div>
                    <div class="model-metric">MAPE: <span>${Proto.fmt(m.mape)}%</span></div>
                    <div style="font-size:0.72rem;color:var(--text-dim);margin-top:0.4rem">${m.description || ''}</div>
                </div>`;
            }
            html += '</div>';

            document.getElementById('forecastMetrics').innerHTML = html;
        } catch (err) {
            document.getElementById('forecastMetrics').innerHTML = `<div class="warning-badge">❌ ${err.message}</div>`;
        } finally {
            btn.disabled = false;
            btn.textContent = 'Run Forecast →';
        }
    }

    async function runTrendAnalysis() {
        const dtCol = document.getElementById('forecastDtCol').value;
        const valCol = document.getElementById('forecastValCol').value;
        if (!dtCol || !valCol) return;

        const section = document.getElementById('trendAnalysisSection');
        const content = document.getElementById('trendAnalysisContent');
        section.style.display = 'block';
        content.innerHTML = '<p style="text-align:center;color:var(--text-muted)">Running trend analysis...</p>';

        try {
            const r = await Proto.post(`${BASE}/trend-analysis`, { datetime_col: dtCol, value_col: valCol });
            if (r.error) {
                if (r.error.includes("Not Found") || r.error.includes("422")) {
                    content.innerHTML = `<div class="warning-badge" style="background:rgba(245,158,11,0.1);color:var(--accent-amber);border:1px solid rgba(245,158,11,0.2)">
                        ⚠️ Trend analysis requires a continuous datetime column with sufficient history.
                    </div>`;
                } else {
                    content.innerHTML = `<div class="warning-badge">❌ ${r.error}</div>`;
                }
                return;
            }

            let html = '<div style="padding:1rem">';

            // Linear trend
            if (r.linear_trend) {
                const t = r.linear_trend;
                const tColor = t.direction === 'increasing' ? 'var(--accent-emerald)' : (t.direction === 'decreasing' ? 'var(--accent-red)' : 'var(--text-muted)');
                html += `<div style="margin-bottom:1rem">
                    <h4>📈 Linear Trend</h4>
                    <p>Direction: <strong style="color:${tColor}">${t.direction}</strong> | Strength: <strong>${t.strength}</strong> | R²: <strong>${t.r_squared}</strong></p>
                </div>`;
            }

            // Change points
            if (r.change_points && r.change_points.length > 0) {
                html += '<div style="margin-bottom:1rem"><h4>⚡ Change Points Detected</h4><ul>';
                r.change_points.forEach(cp => {
                    html += `<li><strong>${cp.date}</strong> — ${cp.type} (magnitude: ${cp.magnitude})</li>`;
                });
                html += '</ul></div>';
            }

            // Period comparison
            if (r.period_comparison) {
                html += `<div style="margin-bottom:1rem">
                    <h4>📆 Period-over-Period (${r.period_comparison.frequency})</h4>
                    <p>Avg change: <strong>${r.period_comparison.avg_change}%</strong> | Volatility: <strong>${r.period_comparison.volatility}%</strong></p>
                </div>`;
            }

            // Decomposition info
            if (r.decomposition) {
                html += `<div><h4>🔍 Seasonal Decomposition</h4><p>Seasonal period: <strong>${r.decomposition.period}</strong> time steps</p></div>`;
            }

            html += '</div>';
            content.innerHTML = html;
        } catch (err) {
            content.innerHTML = `<div class="warning-badge">❌ ${err.message}</div>`;
        }
    }

    /* ═══════════════════════════════════════════════════════════
       INTELLIGENCE BRIEF TAB
       ═══════════════════════════════════════════════════════════ */
    async function loadIntelBrief() {
        LOADED.intel = true;
        try {
            const data = await Proto.api(`${BASE}/intel-brief`);
            document.getElementById('intelLoading').style.display = 'none';

            const brief = data.brief || {};
            const anomalies = data.anomalies || {};
            const drivers = data.drivers || {};

            // ── BLUF (Redesigned) ──
            const blufEl = document.getElementById('intelBLUF');
            blufEl.style.display = 'block';

            // Re-design BLUF into a punchy metric-driven summary
            let blufRows = [];
            const readiness = brief.data_readiness || {};
            const pct = readiness.readiness_pct || 0;
            const qGrade = pct >= 90 ? 'A' : pct >= 75 ? 'B' : pct >= 60 ? 'C' : 'F';
            const metrics = brief.key_metrics || [];

            // row count and col count from overview text
            const textMatch = (brief.bluf || '').match(/([0-9,]+) records across ([0-9,]+) fields/);
            if (textMatch) {
                blufRows.push(`<div style="margin-bottom:0.4rem;font-size:1.05rem"><strong>${textMatch[1]}</strong> Total Records (${textMatch[2]} fields analyzed)</div>`);
            } else {
                blufRows.push(`<div style="margin-bottom:0.4rem;font-size:1.05rem">Dataset Summary</div>`);
            }

            blufRows.push(`<div style="margin-bottom:0.3rem">🎯 <strong>${pct}/100</strong> Data Quality (Grade ${qGrade})</div>`);

            metrics.forEach(m => {
                const icon = m.icon || '📈';
                blufRows.push(`<div style="margin-bottom:0.3rem">${icon} <strong>${Proto.esc(String(m.value))}</strong> ${Proto.esc(m.label)} <span style="color:var(--text-dim);font-size:0.85rem">(${Proto.esc(m.context || '')})</span></div>`);
            });

            document.getElementById('blufText').innerHTML = `<div style="padding:0.5rem;line-height:1.5">${blufRows.join('')}</div>`;

            // ── Key Metrics (Legacy, hidden since they are in BLUF now) ──
            const metricsEl = document.getElementById('intelMetrics');
            if (metricsEl) metricsEl.style.display = 'none';

            // ── Data Readiness (Removed per user request, info merged into BLUF) ──
            const rdEl = document.getElementById('intelReadiness');
            if (rdEl) rdEl.style.display = 'none';

            // ── Anomaly Red Flags ──
            const anomSummary = brief.anomaly_summary || {};
            const anomEl = document.getElementById('intelAnomalies');
            anomEl.style.display = 'block';

            const sevColor = anomSummary.severity === 'clean' ? 'var(--accent-emerald)'
                : anomSummary.severity === 'minor' ? 'var(--accent-emerald)'
                    : anomSummary.severity === 'warning' ? 'var(--accent-amber)'
                        : 'var(--accent-red)';

            document.getElementById('anomalyVerdict').innerHTML = `
                <div style="padding:0.8rem 1rem;border-radius:8px;background:rgba(255,255,255,0.03);border-left:4px solid ${sevColor};margin-bottom:1rem">
                    <div style="font-size:0.9rem;font-weight:600;color:${sevColor};margin-bottom:0.3rem">
                        ${anomSummary.severity === 'clean' ? '✅ CLEAN' : anomSummary.severity === 'minor' ? '✅ MINOR' : anomSummary.severity === 'warning' ? '⚠️ WARNING' : '🚨 CRITICAL'}
                        — ${Proto.fmt(anomSummary.total_flags || 0)} flags
                    </div>
                    <div style="color:var(--text-secondary);font-size:0.85rem">${Proto.esc(anomSummary.verdict || '')}</div>
                </div>`;

            // Top findings (ranked by composite score)
            // Limit to exactly the top 5 as requested
            const findings = (anomSummary.top_findings || []).slice(0, 5);
            if (findings.length > 0) {
                document.getElementById('anomalyFindings').innerHTML = `
                    <div style="font-size:0.8rem;text-transform:uppercase;letter-spacing:1px;color:var(--text-dim);margin-bottom:0.6rem;font-weight:600">Top ${findings.length} Most Impactful Anomalies</div>
                    ${findings.map((f, idx) => {
                    const ic = f.impact_label || (f.severity === 'warning' ? '🟡' : f.severity === 'critical' ? '🔴' : '🔵');
                    const impactBg = f.composite_score >= 0.7 ? 'rgba(239,68,68,0.12)' : (f.composite_score >= 0.45 ? 'rgba(245,158,11,0.12)' : 'rgba(59,130,246,0.12)');
                    return `<div style="display:flex;align-items:flex-start;gap:0.6rem;padding:0.6rem 0.8rem;border-bottom:1px solid rgba(255,255,255,0.03);background:${impactBg};border-radius:8px;margin-bottom:0.4rem">
                            <span style="font-weight:700;color:var(--text-dim);min-width:1.5rem">#${idx + 1}</span>
                            <div style="flex:1">
                                <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap">
                                    <strong style="color:var(--text)">${Proto.esc(f.column)}</strong>
                                    <span style="font-size:0.72rem;padding:0.1rem 0.35rem;border-radius:4px;background:rgba(255,255,255,0.06)">${f.type.replace(/_/g, ' ')}</span>
                                    ${f.impact_label ? `<span style="font-size:0.72rem;font-weight:600">${Proto.esc(f.impact_label)}</span>` : ''}
                                </div>
                                <div style="color:var(--text-secondary);font-size:0.85rem;margin-top:0.25rem">${Proto.esc(f.explanation || f.detail)}</div>
                            </div>
                            <span style="margin-left:auto;font-weight:600;color:var(--text-muted);white-space:nowrap">${Proto.fmt(f.count)}</span>
                        </div>`;
                }).join('')}`;
            }

            // ── Key Drivers (Compacted) ──
            const driverTargets = drivers.targets || [];
            if (driverTargets.length > 0) {
                const drvEl = document.getElementById('intelDrivers');
                drvEl.style.display = 'block';

                document.getElementById('driversContent').innerHTML = driverTargets.map(t => {
                    const bars = (t.drivers || []).map(d => {
                        const barColor = d.strength === 'strong' ? 'var(--accent-emerald)'
                            : d.strength === 'notable' ? 'var(--accent-primary)'
                                : d.strength === 'moderate' ? 'var(--accent-amber)'
                                    : 'var(--text-dim)';
                        const arrow = d.relationship === 'positive' ? '↑' : d.relationship === 'negative' ? '↓' : '⇄';
                        return `<div style="margin-bottom:0.4rem;display:flex;align-items:center;gap:0.8rem">
                            <div style="width:120px;font-size:0.8rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${arrow} <strong>${Proto.esc(d.column)}</strong></div>
                            <div style="flex:1;background:rgba(255,255,255,0.05);border-radius:4px;height:6px;overflow:hidden">
                                <div style="height:100%;width:${d.influence_pct}%;background:${barColor};border-radius:4px"></div>
                            </div>
                            <div style="width:40px;text-align:right;font-size:0.75rem;font-weight:700;color:${barColor}">${d.influence_pct}%</div>
                            <div style="flex:2;font-size:0.75rem;color:var(--text-dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${Proto.esc(d.detail)}</div>
                        </div>`;
                    }).join('');

                    return `<div style="margin-bottom:1rem;padding-bottom:1rem;border-bottom:1px solid rgba(255,255,255,0.05)">
                        <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.5rem">
                            <span style="font-size:0.85rem;font-weight:700;color:var(--accent-primary-light);background:var(--bg-card-alt);padding:0.2rem 0.6rem;border-radius:4px">🎯 ${Proto.esc(t.target)}</span>
                            <span style="color:var(--text-secondary);font-size:0.8rem">${_md(t.summary || '').replace(/<[^>]*>?/gm, '')}</span>
                        </div>
                        ${bars}
                    </div>`;
                }).join('');
            }

            // ── Subgroup Comparison ──
            const subgroups = brief.subgroup_comparison || {};
            if (subgroups.available) {
                const sgEl = document.getElementById('intelSubgroups');
                sgEl.style.display = 'block';

                document.getElementById('subgroupSummary').innerHTML = `
                    <div style="color:var(--text-secondary);font-size:0.9rem;margin-bottom:1rem">${_md(subgroups.summary || '')}</div>`;

                const comps = subgroups.comparisons || [];
                if (comps.length > 0) {
                    const groups = subgroups.groups || [];
                    let tableHTML = `<div class="table-wrap"><table class="data-table">
                        <thead><tr>
                            <th>Metric</th>
                            ${groups.map(g => `<th>${Proto.esc(String(g))}</th>`).join('')}
                            <th>Spread</th>
                        </tr></thead><tbody>`;

                    comps.forEach(c => {
                        const sig = c.significant ? ' style="background:rgba(99,102,241,0.08)"' : '';
                        tableHTML += `<tr${sig}>
                            <td><strong>${Proto.esc(c.column)}</strong></td>
                            ${groups.map(g => {
                            const gs = (c.by_group || {})[String(g)];
                            if (!gs) return '<td>—</td>';
                            const diffColor = gs.diff_pct > 10 ? 'var(--accent-emerald)'
                                : gs.diff_pct < -10 ? 'var(--accent-red)' : 'var(--text-secondary)';
                            return `<td>${Proto.fmt(gs.mean)} <span style="font-size:0.7rem;color:${diffColor}">${gs.diff_pct > 0 ? '+' : ''}${gs.diff_pct}%</span></td>`;
                        }).join('')}
                            <td>${c.significant ? '<span style="color:var(--accent-amber);font-weight:700">⚡ ' + c.spread_pct + '%</span>' : c.spread_pct + '%'}</td>
                        </tr>`;
                    });

                    tableHTML += '</tbody></table></div>';
                    document.getElementById('subgroupTable').innerHTML = tableHTML;
                }
            }

            // ── Trends ──
            const trends = brief.trend_summary || {};
            if (trends.available && (trends.trends || []).length > 0) {
                const trEl = document.getElementById('intelTrends');
                trEl.style.display = 'block';

                document.getElementById('trendContent').innerHTML = `
                    <div style="color:var(--text-secondary);font-size:0.9rem;margin-bottom:1rem">${Proto.esc(trends.summary || '')}</div>
                    ${(trends.trends || []).map(t => {
                    const icon = t.direction === 'increasing' ? '📈' : t.direction === 'decreasing' ? '📉' : '➡️';
                    const color = t.direction === 'increasing' ? 'var(--accent-emerald)' : t.direction === 'decreasing' ? 'var(--accent-red)' : 'var(--text-secondary)';
                    return `<div style="display:flex;align-items:center;gap:0.8rem;padding:0.6rem 0;border-bottom:1px solid rgba(255,255,255,0.03)">
                            <span style="font-size:1.3rem">${icon}</span>
                            <div style="flex:1">
                                <strong style="color:var(--text)">${Proto.esc(t.column)}</strong>
                                <div style="font-size:0.8rem;color:var(--text-secondary)">${Proto.esc(t.detail)}</div>
                            </div>
                            <span style="font-weight:700;font-size:1rem;color:${color}">${t.change_pct > 0 ? '+' : ''}${t.change_pct}%</span>
                        </div>`;
                }).join('')}`;
            }

            // ── Top Insights (Moved from Insights Tab) ──
            try {
                const insightsData = await Proto.api(`${BASE}/insights`);
                const insEl = document.getElementById('intelInsights');
                const listEl = document.getElementById('intelInsightsList');

                if (insightsData && insightsData.length > 0) {
                    insEl.style.display = 'block';

                    // Deduplicate
                    const uniqueInsights = [];
                    const seenTexts = new Set();
                    insightsData.forEach(i => {
                        if (i.text && !seenTexts.has(i.text.trim())) {
                            seenTexts.add(i.text.trim());
                            uniqueInsights.push(i);
                        }
                    });

                    // Sort by severity
                    const sevOrder = { critical: 0, warning: 1, info: 2 };
                    uniqueInsights.sort((a, b) => (sevOrder[a.severity] ?? 3) - (sevOrder[b.severity] ?? 3));
                    const top5 = uniqueInsights.slice(0, 5);

                    if (top5.length > 0) {
                        let html = '';
                        top5.forEach((ins, idx) => {
                            const sevColor = ins.severity === 'critical' ? 'var(--accent-red)' : ins.severity === 'warning' ? 'var(--accent-amber)' : 'var(--accent-emerald)';
                            const sevIcon = ins.severity === 'critical' ? '🔴' : ins.severity === 'warning' ? '⚠️' : '💡';
                            html += `<div style="display:flex;align-items:flex-start;gap:0.8rem;padding:0.6rem 0;border-bottom:1px solid rgba(255,255,255,0.03)">
                                <span style="font-weight:700;color:${sevColor};background:${sevColor}20;padding:2px 6px;border-radius:4px;font-size:0.75rem;min-width:18px;text-align:center;">${idx + 1}</span>
                                <span style="font-size:1.1rem;margin-top:-2px">${sevIcon}</span>
                                <div style="flex:1;color:var(--text);font-size:0.9rem">${Proto.esc(ins.text)}</div>
                            </div>`;
                        });
                        listEl.innerHTML = html;
                    }
                }
            } catch (err) {
                console.warn('Failed to load insights for Intel Brief:', err);
            }

        } catch (e) {
            console.error('Intel brief failed:', e);
            document.getElementById('intelLoading').innerHTML = `
                <div class="empty-state">
                    <span style="font-size:2rem">⚠️</span>
                    <p>Failed to generate intelligence brief.</p>
                    <p style="color:var(--text-dim);font-size:0.85rem">${e.message || 'Unknown error'}</p>
                </div>`;
        }
    }

    /** Minimal bold markdown: **text** → <strong>text</strong> */
    function _md(text) {
        return String(text || '').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    }



    /* ═══════════════════════════════════════════════════════════
       DASHBOARD TAB — Premium Dynamic PDF-Exportable Report
       8 rotating color palettes, light background, professional layout
       ═══════════════════════════════════════════════════════════ */

    const PALETTES = [
        { name: 'Ocean Breeze', primary: '#0066FF', secondary: '#00C9A7', accent1: '#845EC2', accent2: '#FF6F91', accent3: '#FFC75F', bg: '#f0f4ff', headerGrad: 'linear-gradient(135deg,#0066FF,#00C9A7)' },
        { name: 'Sunset Glow', primary: '#FF6B6B', secondary: '#FFA07A', accent1: '#845EC2', accent2: '#00B8D4', accent3: '#FFD93D', bg: '#fff5f5', headerGrad: 'linear-gradient(135deg,#FF6B6B,#FFA07A)' },
        { name: 'Forest Luxe', primary: '#2D6A4F', secondary: '#40916C', accent1: '#E85D04', accent2: '#0077B6', accent3: '#F4A261', bg: '#f0fdf4', headerGrad: 'linear-gradient(135deg,#2D6A4F,#52B788)' },
        { name: 'Royal Purple', primary: '#6C63FF', secondary: '#B39DDB', accent1: '#00BFA5', accent2: '#FF7043', accent3: '#FFD54F', bg: '#f5f3ff', headerGrad: 'linear-gradient(135deg,#6C63FF,#B39DDB)' },
        { name: 'Nordic Ice', primary: '#1E88E5', secondary: '#42A5F5', accent1: '#26A69A', accent2: '#EF5350', accent3: '#FFA726', bg: '#eff6ff', headerGrad: 'linear-gradient(135deg,#1E88E5,#64B5F6)' },
        { name: 'Berry Blush', primary: '#C2185B', secondary: '#EC407A', accent1: '#7E57C2', accent2: '#26C6DA', accent3: '#FFB74D', bg: '#fdf2f8', headerGrad: 'linear-gradient(135deg,#C2185B,#F06292)' },
        { name: 'Teal Copper', primary: '#00897B', secondary: '#4DB6AC', accent1: '#D84315', accent2: '#5C6BC0', accent3: '#FFB300', bg: '#f0fdfa', headerGrad: 'linear-gradient(135deg,#00897B,#80CBC4)' },
        { name: 'Slate Gold', primary: '#37474F', secondary: '#607D8B', accent1: '#FF8F00', accent2: '#00ACC1', accent3: '#AB47BC', bg: '#f8fafc', headerGrad: 'linear-gradient(135deg,#37474F,#78909C)' },
    ];

    const LAYOUT_VARIANTS = ['standard', 'kpi_focus', 'chart_heavy', 'compact'];

    function pickPalette() { return PALETTES[Math.floor(Math.random() * PALETTES.length)]; }
    function pickLayout() { return LAYOUT_VARIANTS[Math.floor(Math.random() * LAYOUT_VARIANTS.length)]; }

    async function loadDashboard() {
        // Always regenerate for dynamic experience
        LOADED.dashboard = true;
        const tabEl = document.getElementById('tab-dashboard');
        tabEl.innerHTML = '<div class="pdf-dash-loading"><div class="pdf-dash-spinner"></div><p>Generating your dashboard...</p></div>';

        try {
            const [dashboard, quality, stats, corr, overview, charts, insights, intelBrief] = await Promise.all([
                Proto.api(`${BASE}/dashboard`),
                Proto.api(`${BASE}/quality`),
                Proto.api(`${BASE}/stats`),
                Proto.api(`${BASE}/correlations`),
                Proto.api(`${BASE}/overview`),
                Proto.api(`${BASE}/charts`),
                Proto.api(`${BASE}/insights`),
                Proto.api(`${BASE}/intel_brief`).catch(() => ({})),
            ]);
            renderPremiumDashboard(tabEl, dashboard, quality, stats, corr, overview, charts, insights, intelBrief);
        } catch (err) {
            console.error('Dashboard failed:', err);
            tabEl.innerHTML = '<div class="empty-state">Dashboard generation failed. Please try again.</div>';
        }
    }

    function renderPremiumDashboard(container, dashboard, quality, stats, corr, overview, charts, allInsights, intelBrief) {
        // ── Null-safe data extraction (handle all edge cases) ──
        dashboard = dashboard || {};
        quality = quality || { score: 0, grade: '?', breakdown: {} };
        stats = stats || {};
        corr = corr || {};
        overview = overview || {};
        charts = charts || {};
        allInsights = allInsights || [];

        const P = pickPalette();
        const layoutVariant = pickLayout();
        const ov = overview.overview || {};
        const rowCount = ov.rows || 0;
        const colCount = ov.cols || 0;
        const sep = overview.separated || {};
        const nNum = (sep.numeric || []).length;
        const nCat = (sep.categorical || []).length;
        const nDt = (sep.datetime || []).length;
        const datasetName = document.querySelector('.dash-title h1')?.textContent?.replace('📊 ', '') || 'Dataset';
        const now = new Date();
        const dateStr = now.toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
        const timeStr = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
        const chartColors = [P.primary, P.accent1, P.secondary, P.accent2, P.accent3, '#94a3b8', '#64748b'];
        const colsInfo = overview.columns || {};

        // Dashboard builder items (safe)
        const dbItems = Array.isArray(dashboard.items) ? dashboard.items : [];
        const dbKpis = dbItems.filter(i => i && i.category === 'kpi');
        const dbCharts = dbItems.filter(i => i && i.category === 'chart');
        const dbInsights = dbItems.filter(i => i && i.category === 'insight');
        const dbCorrelations = dbItems.filter(i => i && i.category === 'correlation');
        const dbQuality = dbItems.filter(i => i && i.category === 'quality' && i.data);
        const dbDistributions = dbItems.filter(i => i && i.category === 'distribution' && i.data);

        let html = `<div class="pdf-dash" style="--pd-primary:${P.primary};--pd-secondary:${P.secondary};--pd-accent1:${P.accent1};--pd-accent2:${P.accent2};--pd-accent3:${P.accent3};--pd-bg:${P.bg};">`;

        // ── Export button ──
        html += `<div class="pdf-dash-toolbar no-print">
            <button class="pdf-export-btn" onclick="window.print()">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9V2h12v7M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
                Export PDF
            </button>
            <span class="pdf-palette-tag" style="background:${P.primary}15;color:${P.primary};border:1px solid ${P.primary}30">${P.name}</span>
        </div>`;

        // ── Gradient Header Banner ──
        html += `<div class="pdf-dash-header" style="background:${P.headerGrad}">
            <div class="pdf-dash-header-inner">
                <div class="pdf-dash-logo">EKAM</div>
                <h1 class="pdf-dash-title">${Proto.esc(datasetName)}</h1>
                <p class="pdf-dash-subtitle">Data Analysis Report • Generated ${dateStr} at ${timeStr}</p>
                <div class="pdf-dash-header-stats">
                    <span>${Proto.fmt(rowCount)} records</span><span>•</span>
                    <span>${colCount} variables</span><span>•</span>
                    <span>${nNum} numeric, ${nCat} categorical${nDt > 0 ? ', ' + nDt + ' datetime' : ''}</span>
                </div>
            </div>
        </div>`;

        // ── Summary text ──
        const summaryText = dashboard.summary_text || `This dataset contains ${Proto.fmt(rowCount)} records across ${colCount} columns (${nNum} numeric, ${nCat} categorical${nDt > 0 ? ', ' + nDt + ' datetime' : ''}).`;
        html += `<div class="pdf-dash-summary"><p>${summaryText}</p></div>`;

        // ── KPI Cards — Up to 12 metrics, first two are Records & Columns ──
        const kpiData = [
            { value: Proto.fmt(rowCount), label: 'Total Records', color: P.primary, icon: '📋', sub: 'Number of rows in the dataset' },
            { value: String(colCount), label: 'Total Columns', color: P.secondary, icon: '📊', sub: 'Number of data fields' },
        ];

        // Pull scored KPIs from dashboard_builder — descriptive labels for non-domain readers
        dbKpis.forEach(k => {
            const d = k.data;
            if (d && d.value !== undefined) {
                // Build a human-readable descriptive label
                let readableLabel = d.label || '';
                if (d.unit === ' groups') {
                    // Categorical: "Gender Groups" → "Gender — 2 categories"
                    readableLabel = readableLabel + ' — ' + d.value + ' categories';
                } else {
                    // Numeric: "math score" → "Avg Math Score"
                    readableLabel = 'Avg ' + readableLabel.replace(/_/g, ' ');
                }
                // Capitalize first letter of each word
                readableLabel = readableLabel.replace(/\b\w/g, c => c.toUpperCase());

                kpiData.push({
                    value: d.formatted || Proto.fmt(d.value),
                    label: readableLabel,
                    color: P.primary,
                    icon: d.icon || '📊',
                    sub: d.relevance_reason || d.sub || '',
                });
            }
        });

        // Cap at 12 — only show what's genuinely meaningful
        const maxKpis = Math.min(kpiData.length, 12);
        const showKpis = kpiData.slice(0, maxKpis);

        if (showKpis.length > 0) {
            // Grid: 6 per row (or fewer if less than 6)
            const cols = Math.min(showKpis.length, 6);
            html += `<div class="pdf-dash-kpis" style="grid-template-columns: repeat(${cols}, 1fr);">`;
            showKpis.forEach((k, i) => {
                const borderColor = chartColors[i % chartColors.length] || P.primary;
                html += `<div class="pdf-kpi-card" style="border-top:4px solid ${borderColor}">
                    <div class="pdf-kpi-icon">${k.icon}</div>
                    <div class="pdf-kpi-value">${k.value}</div>
                    <div class="pdf-kpi-label">${Proto.esc(k.label)}</div>
                    ${k.sub ? `<div style="font-size:0.6rem;color:#94a3b8;margin-top:0.2rem;line-height:1.3">${Proto.esc(k.sub)}</div>` : ''}
                </div>`;
            });
            html += '</div>';
        }

        // ── Quality Gauge + Column Overview ──
        html += '<div class="pdf-dash-row">';
        html += `<div class="pdf-dash-card">
            <div class="pdf-card-header" style="color:${P.primary}">Data Health Overview</div>
            <div style="height:220px;position:relative;margin:0.5rem auto 1rem"><canvas id="pdfQualitySpider"></canvas></div>
            <div class="pdf-quality-breakdown">`;
        const bDetails = quality.breakdown_details || {};
        const bKeys = Object.keys(bDetails);
        if (bKeys.length > 0) {
            for (const key of bKeys) {
                const d = bDetails[key];
                const pct = Math.min(100, (d.score / Math.max(1, d.max)) * 100);
                const statusColors = { Excellent: '#10b981', Good: '#3b82f6', Fair: '#f59e0b', Poor: '#f97316', Critical: '#ef4444' };
                const barColor = statusColors[d.status] || '#94a3b8';
                const rv = d.real_values || {};
                const realText = rv.affected !== undefined ? `${Proto.fmt(rv.affected)}/${Proto.fmt(rv.total)} (${rv.pct}%)` : '';
                html += `<div class="pdf-q-bar" style="margin-bottom:0.5rem">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:2px">
                        <span class="pdf-q-label" style="font-weight:600;font-size:0.78rem">${d.label}</span>
                        <span style="font-size:0.68rem;font-weight:600;color:${barColor};background:${barColor}12;padding:1px 8px;border-radius:10px">${d.status}</span>
                    </div>
                    <div class="pdf-q-track"><div class="pdf-q-fill" style="width:${pct}%;background:${barColor}"></div></div>
                    <div style="font-size:0.68rem;color:#94a3b8;margin-top:1px">${d.detail}${realText ? ' — <strong>' + realText + '</strong>' : ''}</div>
                </div>`;
            }
        } else if (quality.breakdown) {
            const maxScores = { missing: 25, duplicates: 15, type_consistency: 20, outliers: 15, cardinality: 10, date_continuity: 15 };
            for (const [k, v] of Object.entries(quality.breakdown)) {
                const max = maxScores[k] || 15;
                const pct = Math.min(100, (v / max) * 100);
                html += `<div class="pdf-q-bar">
                    <span class="pdf-q-label">${k.replace(/_/g, ' ')}</span>
                    <div class="pdf-q-track"><div class="pdf-q-fill" style="width:${pct}%;background:${pct >= 80 ? '#10b981' : pct >= 50 ? '#f59e0b' : '#ef4444'}"></div></div>
                    <span class="pdf-q-val">${pct.toFixed(0)}%</span>
                </div>`;
            }
        }
        html += '</div></div>';

        // Column table (compact)
        html += `<div class="pdf-dash-card">
            <div class="pdf-card-header" style="color:${P.primary}">Column Overview</div>
            <table class="pdf-table"><thead><tr><th>Column</th><th>Type</th><th>Unique</th><th>Key Insight</th></tr></thead><tbody>`;
        const colNames = Object.keys(colsInfo);
        colNames.slice(0, 12).forEach((col, idx) => {
            const info = colsInfo[col] || {};
            const dtype = info.type || 'unknown';
            let keyStat = '—';
            const numS = (stats.numeric || {})[col];
            const catS = (stats.categorical || {})[col];
            if (numS && !numS.error) keyStat = `μ=${Proto.fmt(numS.mean)}`;
            else if (catS && !catS.error) keyStat = `Top: ${catS.mode || '—'}`;
            html += `<tr${idx % 2 === 1 ? ' class="pdf-tr-alt"' : ''}>
                <td><strong>${Proto.esc(col)}</strong></td>
                <td><span class="pdf-type-tag" style="background:${chartColors[idx % chartColors.length]}18;color:${chartColors[idx % chartColors.length]}">${dtype}</span></td>
                <td>${Proto.fmt(info.unique_count || 0)}</td>
                <td style="font-size:0.78rem;color:#64748b">${keyStat}</td>
            </tr>`;
        });
        html += '</tbody></table></div></div>';

        // ── Data Type Distribution + Data Completeness (new row) ──
        html += '<div class="pdf-dash-row">';
        // Data type pie
        html += `<div class="pdf-dash-card">
            <div class="pdf-card-header" style="color:${P.primary}">Data Type Distribution</div>
            <canvas id="pdfTypePie" width="160" height="160" style="display:block;margin:0.3rem auto"></canvas>
            <div style="display:flex;flex-wrap:wrap;gap:0.4rem 1rem;justify-content:center;margin-top:0.5rem;font-size:0.75rem;color:#64748b">
                ${nNum > 0 ? `<span style="display:flex;align-items:center;gap:4px"><span style="width:8px;height:8px;border-radius:50%;background:${P.primary}"></span>${nNum} numeric</span>` : ''}
                ${nCat > 0 ? `<span style="display:flex;align-items:center;gap:4px"><span style="width:8px;height:8px;border-radius:50%;background:${P.accent1}"></span>${nCat} categorical</span>` : ''}
                ${nDt > 0 ? `<span style="display:flex;align-items:center;gap:4px"><span style="width:8px;height:8px;border-radius:50%;background:${P.accent3}"></span>${nDt} datetime</span>` : ''}
            </div>
        </div>`;

        // Data completeness
        const completenessData = [];
        let nConst = 0, nBinary = 0, nLowCard = 0, nHighCard = 0;

        for (const [col, info] of Object.entries(colsInfo)) {
            const nn = info.non_null_count || 0;
            const pct = rowCount > 0 ? (nn / rowCount * 100) : 100;
            completenessData.push({ col, pct });

            // Count cardinality semantics for the footer
            const u = info.unique_count || 0;
            if (u <= 1) nConst++;
            else if (u === 2) nBinary++;
            else if (u <= 15) nLowCard++;
            else nHighCard++;
        }

        html += `<div class="pdf-dash-card" style="display:flex;flex-direction:column;">
            <div class="pdf-card-header" style="color:${P.primary}">Data Completeness</div>
            <div style="flex:1;">`;

        const incomplete = completenessData.filter(d => d.pct < 100).sort((a, b) => a.pct - b.pct);
        const perfect = completenessData.filter(d => d.pct === 100).sort((a, b) => a.col.localeCompare(b.col));

        let displayItems = [...incomplete];
        let aggregatedPerfectCount = 0;

        if (displayItems.length < 8) {
            const spacesLeft = 8 - displayItems.length;
            displayItems = displayItems.concat(perfect.slice(0, spacesLeft));
            aggregatedPerfectCount = perfect.length - spacesLeft;
        } else {
            aggregatedPerfectCount = perfect.length;
            displayItems = displayItems.slice(0, 8); // hard cap at 8 rows of missing data
        }

        displayItems.forEach(d => {
            const color = d.pct >= 90 ? '#10b981' : d.pct >= 70 ? '#f59e0b' : '#ef4444';
            html += `<div class="pdf-q-bar">
                <span class="pdf-q-label" style="min-width:100px">${Proto.esc(d.col)}</span>
                <div class="pdf-q-track"><div class="pdf-q-fill" style="width:${d.pct}%;background:${color}"></div></div>
                <span class="pdf-q-val" style="color:${color}">${d.pct.toFixed(1)}%</span>
            </div>`;
        });

        if (aggregatedPerfectCount > 0) {
            html += `<div class="pdf-q-bar" style="margin-top:0.4rem;padding-top:0.4rem;border-top:1px dashed #e2e8f0;opacity:0.8">
                <span class="pdf-q-label" style="min-width:100px;font-style:italic">+ ${aggregatedPerfectCount} more column${aggregatedPerfectCount > 1 ? 's' : ''}</span>
                <div class="pdf-q-track"><div class="pdf-q-fill" style="width:100%;background:#10b981"></div></div>
                <span class="pdf-q-val" style="color:#10b981">100.0%</span>
            </div>`;
        }

        html += `</div>
            <div style="margin-top:1rem;padding-top:0.8rem;border-top:1px solid #e2e8f0;display:flex;flex-wrap:wrap;gap:0.4rem 0.8rem;font-size:0.75rem;color:#64748b;justify-content:center;">
                <span style="font-weight:600;color:#1e293b">Variables:</span>
                ${nConst > 0 ? `<span><strong style="color:#ef4444">${nConst}</strong> Constant</span>` : ''}
                ${nBinary > 0 ? `<span><strong>${nBinary}</strong> Binary</span>` : ''}
                ${nLowCard > 0 ? `<span><strong>${nLowCard}</strong> Low-Cardinality</span>` : ''}
                ${nHighCard > 0 ? `<span><strong>${nHighCard}</strong> High-Cardinality</span>` : ''}
            </div>
        </div></div>`;

        // ── KEY VISUALIZATIONS — Smart chart types + deduplication ──
        const allChartItems = [];
        const seenXCols = new Set();
        // Gather from dashboard_builder + showcase, dedup by x_col
        dbCharts.forEach(c => {
            if (c.data && !seenXCols.has(c.data.x_col)) {
                seenXCols.add(c.data.x_col);
                allChartItems.push(c.data);
            }
        });
        (charts.showcase || []).forEach(sc => {
            if (!seenXCols.has(sc.x_col)) {
                seenXCols.add(sc.x_col);
                allChartItems.push(sc);
            }
        });
        // Also add recommended charts that aren't duplicates
        (charts.recommended || []).forEach(rc => {
            if (!seenXCols.has(rc.x_col)) {
                seenXCols.add(rc.x_col);
                allChartItems.push(rc);
            }
        });
        const renderCharts = allChartItems.slice(0, 12);

        // ── Diversity-aware chart type assignment ──
        // Analyze each chart's ideal type, then enforce variety across the dashboard
        function assignChartTypes(chartList) {
            const typeBudget = { bar: 2, doughnut: 1, pie: 1, polarArea: 1, line: 1 };
            const assignments = [];

            // First pass: determine ideal type per chart
            const ideals = chartList.map(c => {
                const xInfo = colsInfo[c.x_col] || {};
                const xType = (xInfo.type || '').toLowerCase();
                const unique = xInfo.unique_count || 0;
                const hasYCol = !!c.y_col;

                if (xType.includes('datetime') || xType.includes('date')) return { ideal: 'line', fallbacks: ['bar'] };
                if (unique <= 4) return { ideal: 'pie', fallbacks: ['doughnut', 'polarArea', 'bar'] };
                if (unique <= 7) return { ideal: 'doughnut', fallbacks: ['polarArea', 'bar', 'pie'] };
                if (unique <= 12) return { ideal: 'bar', fallbacks: ['polarArea', 'doughnut'] };
                return { ideal: 'bar', fallbacks: ['line'] };
            });

            // Second pass: assign with diversity constraints
            ideals.forEach((spec, i) => {
                let chosen = spec.ideal;
                if ((typeBudget[chosen] || 0) <= 0) {
                    // Budget exhausted for ideal type, try fallbacks
                    chosen = spec.fallbacks.find(t => (typeBudget[t] || 0) > 0) || 'bar';
                }
                // Decrement budget (bar gets extra allowance if nothing else fits)
                if (typeBudget[chosen] !== undefined) typeBudget[chosen]--;
                assignments.push(chosen);
            });
            return assignments;
        }

        const chartTypeAssignments = assignChartTypes(renderCharts);

        if (renderCharts.length > 0) {
            html += `<div class="pdf-section-title" style="color:${P.primary}">Key Visualizations</div>`;
            // Adaptive grid: 2-col if ≤6 charts, 3-col if >6
            const gridCols = renderCharts.length > 6 ? 'repeat(3, 1fr)' : 'repeat(2, 1fr)';
            html += `<div class="pdf-charts-grid" style="display: grid; grid-template-columns: ${gridCols}; gap: 1.5rem; margin-bottom: 2rem;">`;
            renderCharts.forEach((c, i) => {
                const cType = chartTypeAssignments[i];
                // Only full-width for line charts when in 2-col mode
                const isFullWidth = renderCharts.length <= 6 && (cType === 'line' || c.x_col.length > 25);
                const colSpan = isFullWidth ? 'grid-column: 1 / -1;' : '';

                html += `<div class="pdf-dash-card pdf-chart-card" data-chart-type="${cType}" style="${colSpan}">
                    <div class="pdf-card-header" style="color:${P.primary}">${Proto.esc(c.x_col)}${c.y_col ? ' vs ' + Proto.esc(c.y_col) : ''}</div>
                    <div class="pdf-chart-wrap"><canvas id="pdfChart${i}"></canvas></div>
                    <div class="pdf-chart-inference" id="pdfInf${i}"></div>
                </div>`;
            });
            html += '</div>';
        }

        // ── Categorical Breakdowns (mini donuts for top categorical columns) ──
        const catEntries = Object.entries(stats.categorical || {}).filter(([k, v]) => v && !v.error && v.top_values && v.top_values.length > 1);
        if (catEntries.length > 0) {
            const showCats = catEntries.slice(0, 3);
            html += `<div class="pdf-section-title" style="color:${P.primary}">Categorical Breakdowns</div>`;
            html += '<div class="pdf-dash-row" style="grid-template-columns:repeat(3,1fr)">';
            showCats.forEach(([col, s], i) => {
                const topVals = (s.top_values || []).slice(0, 5);
                html += `<div class="pdf-dash-card">
                    <div class="pdf-card-header" style="color:${chartColors[i % chartColors.length]};font-size:0.82rem">${Proto.esc(col)}</div>
                    <canvas id="pdfCatDonut${i}" width="140" height="140" style="display:block;margin:0 auto"></canvas>
                    <div style="font-size:0.7rem;color:#94a3b8;text-align:center;margin-top:0.3rem">${s.unique_count || 0} unique values</div>
                </div>`;
            });
            html += '</div>';
        }

        // ── Correlations + Insights ──
        const topPairs = (corr.top_pairs || []).slice(0, 8);
        const topInsights = [];
        const seenInsightTexts = new Set();

        // Combine raw insights with deduplication
        (allInsights || []).forEach(ai => {
            if (ai.text && !seenInsightTexts.has(ai.text)) {
                seenInsightTexts.add(ai.text);
                topInsights.push(ai);
            }
        });
        // Also merge dashboard_builder insights that are unique
        dbInsights.forEach(di => {
            if (di.data && di.data.text && !seenInsightTexts.has(di.data.text)) {
                seenInsightTexts.add(di.data.text);
                topInsights.push(di.data);
            }
        });
        const showInsights = topInsights.slice(0, 6);

        if (topPairs.length > 0 || showInsights.length > 0) {
            html += '<div class="pdf-dash-row">';
            if (topPairs.length > 0) {
                html += `<div class="pdf-dash-card">
                    <div class="pdf-card-header" style="color:${P.primary}">Top Correlations</div>`;
                topPairs.forEach(p => {
                    const barW = Math.abs(p.pearson) * 100;
                    const barColor = p.pearson >= 0 ? '#10b981' : '#ef4444';
                    html += `<div class="pdf-corr-row">
                        <span class="pdf-corr-pair">${Proto.esc(p.col_a)} ↔ ${Proto.esc(p.col_b)}</span>
                        <div class="pdf-corr-bar-wrap"><div class="pdf-corr-bar" style="width:${barW}%;background:${barColor}"></div></div>
                        <span class="pdf-corr-val" style="color:${barColor}">${p.pearson.toFixed(3)}</span>
                    </div>`;
                });
                html += '</div>';
            }
            if (showInsights.length > 0) {
                html += `<div class="pdf-dash-card">
                    <div class="pdf-card-header" style="color:${P.primary}">Key Insights</div>`;
                showInsights.forEach(ins => {
                    const sev = ins.severity || 'info';
                    const sevColor = sev === 'warning' ? '#f59e0b' : sev === 'critical' ? '#ef4444' : P.secondary;
                    const sevIcon = sev === 'warning' ? '⚠️' : sev === 'critical' ? '🔴' : 'ℹ️';
                    html += `<div class="pdf-insight-row">
                        <span class="pdf-insight-badge" style="background:${sevColor}15;color:${sevColor}">${sevIcon}</span>
                        <span class="pdf-insight-text">${ins.text}</span>
                    </div>`;
                });
                html += '</div>';
            }
            html += '</div>';
        }

        // ── Quality Breakdown section removed per user request ──

        // ── Notable Distributions (from dashboard_builder) ──
        if (dbDistributions.length > 0) {
            html += `<div class="pdf-section-title" style="color:${P.primary}">Notable Distributions</div>`;
            html += '<div class="pdf-dash-row">';
            dbDistributions.forEach((d, i) => {
                const dd = d.data;
                const range = dd.max - dd.min;
                const meanPct = range > 0 ? ((dd.mean - dd.min) / range * 100) : 50;
                html += `<div class="pdf-dash-card" style="border-left:4px solid ${chartColors[i % chartColors.length]}">
                    <div class="pdf-card-header" style="color:${chartColors[i % chartColors.length]}">${Proto.esc(dd.column)}</div>
                    <div style="display:flex;gap:1.5rem;align-items:center">
                        <div>
                            <div class="pdf-stat-val">${Proto.fmt(dd.mean)}</div>
                            <div class="pdf-stat-sub">Mean</div>
                        </div>
                        <div>
                            <div class="pdf-stat-val" style="font-size:1.1rem">${Proto.fmt(dd.median)}</div>
                            <div class="pdf-stat-sub">Median</div>
                        </div>
                        <div>
                            <div class="pdf-stat-val" style="font-size:1.1rem">${dd.outlier_count || 0}</div>
                            <div class="pdf-stat-sub">Outliers</div>
                        </div>
                    </div>
                    <div class="pdf-stat-bar" style="margin-top:0.5rem"><div class="pdf-stat-bar-fill" style="width:${meanPct}%;background:${chartColors[i % chartColors.length]}"></div></div>
                    <div style="display:flex;justify-content:space-between;font-size:0.68rem;color:#94a3b8"><span>${Proto.fmt(dd.min)}</span><span>${Proto.fmt(dd.max)}</span></div>
                    <div class="pdf-stat-meta">${Proto.describeSkew(dd.skewness)} • ${Proto.fmt(dd.outlier_pct)}% outliers</div>
                </div>`;
            });
            html += '</div>';
        }

        // ── Numeric Summary ──
        const numEntries = Object.entries(stats.numeric || {}).filter(([k, v]) => v && !v.error);
        if (numEntries.length > 0) {
            // If ≤15 columns, show all; otherwise pick top 15 by std/range (most variant)
            let showStats;
            if (numEntries.length <= 15) {
                showStats = numEntries;
            } else {
                // Rank by coefficient of variation (std/mean) — higher = more informative
                const ranked = numEntries.map(([col, s]) => {
                    const cv = (s.mean && s.mean !== 0) ? Math.abs(s.std / s.mean) : 0;
                    return { entry: [col, s], cv };
                }).sort((a, b) => b.cv - a.cv);
                showStats = ranked.slice(0, 15).map(r => r.entry);
            }
            html += `<div class="pdf-section-title" style="color:${P.primary}">Numeric Summary</div>`;
            html += '<div class="pdf-stats-grid" style="grid-template-columns: repeat(5, 1fr);">';
            showStats.forEach(([col, s], i) => {
                const range = s.max - s.min;
                const meanPct = range > 0 ? ((s.mean - s.min) / range * 100) : 50;
                html += `<div class="pdf-stat-card" style="border-left:4px solid ${chartColors[i % chartColors.length]}">
                    <div class="pdf-stat-name">${Proto.esc(col)}</div>
                    <div class="pdf-stat-val">${Proto.fmt(s.mean)}</div>
                    <div class="pdf-stat-sub">Range: ${Proto.fmt(s.min)} — ${Proto.fmt(s.max)}</div>
                    <div class="pdf-stat-bar"><div class="pdf-stat-bar-fill" style="width:${meanPct}%;background:${chartColors[i % chartColors.length]}"></div></div>
                    <div class="pdf-stat-meta">${Proto.describeSkew(s.skewness)} • ${s.outlier_count || 0} outliers</div>
                </div>`;
            });
            html += '</div>';
        }

        // ── TOP ANOMALIES (human-readable) ──
        const iBrief = intelBrief || {};
        const anomSummary = iBrief.anomaly_summary || {};
        const topFindings = anomSummary.top_findings || [];
        if (topFindings.length > 0) {
            html += `<div class="pdf-section-title" style="color:${P.primary}">Key Data Anomalies</div>`;
            html += '<div class="pdf-dash-row"><div class="pdf-dash-card" style="width:100%">';
            html += `<div style="margin-bottom:0.6rem;font-size:0.78rem;color:#475569">${anomSummary.verdict || ''}</div>`;
            topFindings.forEach((f, i) => {
                const sevColor = f.severity === 'critical' ? '#ef4444' : f.severity === 'warning' ? '#f59e0b' : '#64748b';
                const impactIcon = (f.impact_label || '').includes('High') ? '\ud83d\udd34' : (f.impact_label || '').includes('Medium') ? '\ud83d\udfe0' : '\ud83d\udfe1';
                html += `<div style="margin-bottom:0.7rem;padding:0.6rem 0.8rem;border-radius:8px;background:${sevColor}08;border-left:3px solid ${sevColor}">`;
                html += `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.3rem">`;
                html += `<span style="font-weight:600;font-size:0.78rem;color:#1e293b">${impactIcon} ${Proto.esc(f.column)} — ${Proto.esc(f.type.replace(/_/g, ' '))}</span>`;
                html += `<span style="font-size:0.65rem;padding:2px 8px;border-radius:10px;background:${sevColor}15;color:${sevColor}">${f.severity}</span></div>`;
                html += `<div style="font-size:0.72rem;color:#334155;line-height:1.5">${Proto.esc(f.explanation || '')}</div>`;
                html += '</div>';
            });
            html += '</div></div>';
        }

        // ── DATA TRENDS ──
        const trendSummary = iBrief.trend_summary || {};
        const trends = trendSummary.trends || [];
        if (trends.length > 0) {
            // Deduplicate — skip trend columns already shown in anomalies
            const anomCols = new Set(topFindings.map(f => f.column));
            const uniqueTrends = trends.filter(t => !anomCols.has(t.column));
            if (uniqueTrends.length > 0) {
                html += `<div class="pdf-section-title" style="color:${P.primary}">Data Trends</div>`;
                html += '<div class="pdf-dash-row" style="grid-template-columns: repeat(auto-fill, minmax(280px, 1fr))">';
                uniqueTrends.forEach((t, i) => {
                    const arrow = t.direction === 'increasing' ? '↑' : t.direction === 'decreasing' ? '↓' : '→';
                    const color = t.direction === 'increasing' ? '#10b981' : t.direction === 'decreasing' ? '#ef4444' : '#94a3b8';
                    html += `<div class="pdf-dash-card" style="border-top:3px solid ${color}">`;
                    html += `<div style="display:flex;justify-content:space-between;align-items:center">`;
                    html += `<span class="pdf-card-header" style="color:${color};margin:0">${Proto.esc(t.column)}</span>`;
                    html += `<span style="font-size:1.3rem;font-weight:700;color:${color}">${arrow} ${Math.abs(t.change_pct)}%</span></div>`;
                    html += `<div style="display:flex;gap:1.5rem;margin-top:0.5rem;font-size:0.75rem;color:#475569">`;
                    html += `<div><span style="color:#94a3b8">1st half avg</span><div style="font-weight:600">${Proto.fmt(t.first_half_avg)}</div></div>`;
                    html += `<div><span style="color:#94a3b8">2nd half avg</span><div style="font-weight:600">${Proto.fmt(t.second_half_avg)}</div></div></div>`;
                    html += `<div style="font-size:0.68rem;color:#94a3b8;margin-top:0.4rem">${t.basis === 'row_order' ? 'Based on data ordering' : 'Time-based trend'}</div>`;
                    html += '</div>';
                });
                html += '</div>';
            }
        }

        // ── Footer ──
        html += `<div class="pdf-dash-footer">
            <div>Generated by <strong>Ekam</strong></div>
            <div>${dateStr} • ${Proto.fmt(rowCount)} records • ${colCount} columns</div>
        </div></div>`;
        container.innerHTML = html;

        // ── Render Data Health Spider Chart ──
        setTimeout(() => {
            const canvas = document.getElementById('pdfQualitySpider');
            if (canvas && window.Chart) {
                const bDetails = quality.breakdown_details || {};
                const labels = [];
                const dataPts = [];
                const keys = ['missing', 'duplicates', 'outliers', 'type_consistency', 'cardinality'];
                for (const k of keys) {
                    if (bDetails[k]) {
                        labels.push(bDetails[k].label);
                        const pct = Math.min(100, (bDetails[k].score / Math.max(1, bDetails[k].max)) * 100);
                        dataPts.push(pct);
                    }
                }

                new Chart(canvas, {
                    type: 'radar',
                    data: {
                        labels: labels,
                        datasets: [{
                            label: 'Health %',
                            data: dataPts,
                            backgroundColor: 'rgba(99, 102, 241, 0.25)',
                            borderColor: '#6366f1',
                            borderWidth: 2.5,
                            pointBackgroundColor: '#fff',
                            pointBorderColor: '#6366f1',
                            pointHoverBackgroundColor: '#6366f1',
                            pointHoverBorderColor: '#fff',
                            pointRadius: 4,
                            pointHoverRadius: 6,
                            fill: true
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        layout: { padding: 8 },
                        scales: {
                            r: {
                                min: 0,
                                max: 100,
                                ticks: {
                                    display: true,
                                    stepSize: 25,
                                    backdropColor: 'transparent',
                                    color: '#cbd5e1',
                                    font: { size: 8 }
                                },
                                angleLines: { color: 'rgba(100, 116, 139, 0.15)', lineWidth: 1 },
                                grid: { color: 'rgba(100, 116, 139, 0.15)', lineWidth: 1, circular: true },
                                pointLabels: {
                                    font: { size: 10, family: 'Inter, system-ui, sans-serif', weight: '700' },
                                    color: '#1e293b',
                                    padding: 12
                                }
                            }
                        },
                        plugins: {
                            legend: { display: false },
                            tooltip: {
                                backgroundColor: 'rgba(15, 23, 42, 0.9)',
                                titleFont: { size: 12, family: 'Inter' },
                                bodyFont: { size: 13, family: 'Inter', weight: 'bold' },
                                padding: 10,
                                cornerRadius: 8
                            }
                        }
                    }
                });
            }
        }, 300);

        // ── Render data type distribution pie ──
        setTimeout(() => {
            const tc = document.getElementById('pdfTypePie');
            if (tc) {
                const tCtx = tc.getContext('2d');
                const typeData = [];
                if (nNum > 0) typeData.push({ val: nNum, col: P.primary });
                if (nCat > 0) typeData.push({ val: nCat, col: P.accent1 });
                if (nDt > 0) typeData.push({ val: nDt, col: P.accent3 });
                const total = typeData.reduce((a, b) => a + b.val, 0);
                const cx = 80, cy = 80, r = 55, lw = 20;
                tCtx.clearRect(0, 0, 160, 160);
                let startAngle = -Math.PI / 2;
                typeData.forEach(d => {
                    const sweep = (d.val / total) * Math.PI * 2;
                    tCtx.beginPath();
                    tCtx.arc(cx, cy, r, startAngle, startAngle + sweep);
                    tCtx.strokeStyle = d.col;
                    tCtx.lineWidth = lw;
                    tCtx.lineCap = 'butt';
                    tCtx.stroke();
                    startAngle += sweep;
                });
                tCtx.fillStyle = '#1e293b';
                tCtx.font = 'bold 22px system-ui';
                tCtx.textAlign = 'center';
                tCtx.fillText(total, cx, cy + 4);
                tCtx.fillStyle = '#94a3b8';
                tCtx.font = '10px system-ui';
                tCtx.fillText('columns', cx, cy + 18);
            }
        }, 120);

        // ── Render categorical mini-donuts ──
        setTimeout(() => {
            if (catEntries.length > 0) {
                catEntries.slice(0, 3).forEach(([col, s], i) => {
                    const canvas = document.getElementById(`pdfCatDonut${i}`);
                    if (!canvas) return;
                    const ctx = canvas.getContext('2d');
                    const topVals = (s.top_values || []).slice(0, 5);
                    const total = topVals.reduce((a, b) => a + (b.count || b.pct || 0), 0);
                    const cx = 70, cy = 70, r = 48, lw = 16;
                    const colors = [P.primary, P.secondary, P.accent1, P.accent2, P.accent3];
                    ctx.clearRect(0, 0, 140, 140);
                    let startAngle = -Math.PI / 2;
                    topVals.forEach((tv, j) => {
                        const val = tv.count || tv.pct || 0;
                        const sweep = total > 0 ? (val / total) * Math.PI * 2 : 0;
                        ctx.beginPath();
                        ctx.arc(cx, cy, r, startAngle, startAngle + sweep);
                        ctx.strokeStyle = colors[j % colors.length];
                        ctx.lineWidth = lw;
                        ctx.lineCap = 'butt';
                        ctx.stroke();
                        startAngle += sweep;
                    });
                    // Center: top value
                    if (topVals.length > 0) {
                        const topName = String(topVals[0].value || '');
                        ctx.fillStyle = '#1e293b';
                        ctx.font = 'bold 11px system-ui';
                        ctx.textAlign = 'center';
                        ctx.fillText(topName.length > 10 ? topName.slice(0, 9) + '…' : topName, cx, cy + 2);
                        ctx.fillStyle = '#94a3b8';
                        ctx.font = '9px system-ui';
                        ctx.fillText(`${Proto.fmt(topVals[0].pct || 0)}%`, cx, cy + 14);
                    }
                });
            }
        }, 150);

        // ── Render all charts with smart chart types ──
        renderCharts.forEach(async (c, i) => {
            try {
                const result = await Proto.post(`${BASE}/aggregate`, {
                    x_col: c.x_col, y_col: c.y_col || '', agg_func: c.agg_func || 'mean', top_k: 15, sort_order: 'desc',
                });
                const canvasId = `pdfChart${i}`;
                const canvasEl = document.getElementById(canvasId);
                if (!canvasEl || !result.labels) return;

                const bgColors = result.labels.map((_, idx) => chartColors[idx % chartColors.length] + 'cc');
                const borderColors = result.labels.map((_, idx) => chartColors[idx % chartColors.length]);
                // Use smart chart type from data attribute
                const cardEl = canvasEl.closest('.pdf-chart-card');
                const chartType = cardEl ? (cardEl.dataset.chartType || 'bar') : 'bar';
                const isCircular = ['pie', 'doughnut', 'polarArea'].includes(chartType);

                ProtoCharts.destroy(canvasId);
                new Chart(canvasEl, {
                    type: chartType,
                    data: {
                        labels: result.labels,
                        datasets: [{
                            data: result.values,
                            backgroundColor: bgColors,
                            borderColor: isCircular ? '#fff' : borderColors,
                            borderWidth: isCircular ? 2 : 1,
                            borderRadius: chartType === 'bar' ? 6 : 0,
                            tension: chartType === 'line' ? 0.4 : 0,
                            fill: chartType === 'line' ? { target: 'origin', above: chartColors[0] + '15' } : false,
                            pointBackgroundColor: chartType === 'line' ? P.primary : undefined,
                            pointRadius: chartType === 'line' ? 3 : undefined,
                        }],
                    },
                    options: {
                        responsive: true, maintainAspectRatio: false,
                        animation: { duration: 800, easing: 'easeOutQuart' },
                        plugins: {
                            legend: { display: isCircular, position: 'bottom', labels: { color: '#475569', font: { size: 10 }, padding: 6, boxWidth: 12 } },
                            title: { display: false },
                            tooltip: { backgroundColor: '#1e293b', titleColor: '#f1f5f9', bodyColor: '#cbd5e1', cornerRadius: 8, padding: 10 },
                        },
                        scales: isCircular ? {} : {
                            x: { ticks: { color: '#64748b', font: { size: 9 }, maxRotation: 45 }, grid: { color: '#f1f5f9' } },
                            y: { ticks: { color: '#64748b', font: { size: 9 } }, grid: { color: '#f1f5f9' } },
                        },
                    },
                });

                const infEl = document.getElementById(`pdfInf${i}`);
                if (infEl && result.labels && result.values) {
                    const inf = Proto.generateChartInference(result.labels, result.values, chartType, c.x_col, c.y_col, c.agg_func);
                    infEl.innerHTML = inf ? `💡 ${inf}` : '';
                }
            } catch { /* continue */ }
        });
    }


    // ═══════════════════════════════════════════════════════════════
    // AI ANALYST CHAT PANEL & FULL-PAGE TAB (Dual-answer implementation)
    // ═══════════════════════════════════════════════════════════════
    (function initAnalyst() {
        const dsId = document.querySelector('.page-dashboard')?.dataset?.datasetId;
        if (!dsId) return;

        const BASE = `/api/dataset/${dsId}`;
        const conversationHistory = [];
        let llmWarmupDone = false;

        // --- Chat Panel Elements ---
        const chatFab = document.getElementById('chatFab');
        const chatPanel = document.getElementById('chatPanel');
        const chatCloseBtn = document.getElementById('chatClose');
        const chatInput = document.getElementById('chatInput');
        const chatSendBtn = document.getElementById('chatSend');
        const chatMessagesEl = document.getElementById('chatMessages');
        const chatStatusEl = document.getElementById('chatStatus');
        const chatSuggestionsEl = document.getElementById('chatSuggestions');

        // --- Full-page Tab Elements ---
        const analystMessagesEl = document.getElementById('analystMessages');
        const analystInputEl = document.getElementById('analystInput');
        const analystSendBtn = document.getElementById('analystSend');
        const analystExamplesEl = document.getElementById('analystExamples');
        const analystStatusTextEl = document.getElementById('analystTabStatusText');
        const analystStatusWrap = document.getElementById('analystTabStatus');

        // --- Shared Elements ---
        const tabBtns = document.querySelectorAll('.response-tab-btn');

        if (!chatFab || !chatPanel || !analystMessagesEl || !analystInputEl) return;

        // --- Utility Functions ---
        function addMessage(targetEl, text, type, source = null, trust = null) {
            const div = document.createElement('div');
            div.className = `chat-msg chat-msg-${type}`;
            const bubble = document.createElement('div');
            bubble.className = 'chat-bubble';

            let rendered = Proto.esc(text)
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/^• /gm, '<br>• ')
                .replace(/\n/g, '<br>');
            bubble.innerHTML = rendered;
            div.appendChild(bubble);

            if (source || trust) {
                const tag = document.createElement('div');
                tag.className = 'chat-source-tag';
                if (source) {
                    tag.textContent = source === 'llm' ? '🤖 AI Generated' : source === 'template' ? '📋 Pre-computed' : '🛡️ Guardrail';
                }
                if (trust) {
                    tag.innerHTML += ` <span class="trust-badge trust-${trust.toLowerCase()}">${trust}</span>`;
                }
                bubble.appendChild(tag);
            }

            targetEl.appendChild(div);
            targetEl.scrollTop = targetEl.scrollHeight;
            return div;
        }

        function addTyping(targetEl, id) {
            const div = document.createElement('div');
            div.className = 'chat-msg chat-msg-bot';
            div.id = id;
            div.innerHTML = '<div class="chat-typing"><span></span><span></span><span></span></div>';
            targetEl.appendChild(div);
            targetEl.scrollTop = targetEl.scrollHeight;
        }

        function removeTyping(id) {
            document.getElementById(id)?.remove();
        }

        function updateStatus(mode, modelName) {
            const statusText = mode === 'llm' ? `${modelName} active` : 'template mode';
            const bgColor = mode === 'llm' ? 'rgba(16,185,129,0.15)' : 'rgba(245,158,11,0.15)';
            const textColor = mode === 'llm' ? 'var(--accent-emerald)' : 'var(--accent-amber)';

            if (chatStatusEl) {
                chatStatusEl.textContent = statusText;
                chatStatusEl.style.background = bgColor;
                chatStatusEl.style.color = textColor;
            }
            if (analystStatusTextEl) analystStatusTextEl.textContent = statusText;
            if (analystStatusWrap) {
                analystStatusWrap.style.background = bgColor;
                analystStatusWrap.style.color = textColor;
            }
        }

        async function checkLlmStatus() {
            try {
                const r = await fetch(`${BASE}/ask/status`);
                const s = await r.json();
                updateStatus(s.mode, s.model_name);
                llmWarmupDone = true;
            } catch (e) {
                console.error("Failed to check LLM status:", e);
                updateStatus('error', 'N/A');
            }
        }

        // --- Chat Panel Logic ---
        chatFab.addEventListener('click', () => {
            const isOpen = chatPanel.style.display !== 'none';
            chatPanel.style.display = isOpen ? 'none' : 'flex';
            if (!isOpen) {
                chatInput.focus();
                if (!llmWarmupDone) checkLlmStatus();
            }
        });

        chatCloseBtn.addEventListener('click', () => { chatPanel.style.display = 'none'; });

        chatSuggestionsEl?.addEventListener('click', (e) => {
            if (e.target.classList.contains('chat-chip')) {
                chatInput.value = e.target.textContent;
                sendChatMessage();
            }
        });

        chatInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendChatMessage();
            }
        });
        chatSendBtn.addEventListener('click', sendChatMessage);

        async function sendChatMessage() {
            const q = chatInput.value.trim();
            if (!q) return;

            if (chatSuggestionsEl) chatSuggestionsEl.style.display = 'none';

            addMessage(chatMessagesEl, q, 'user');
            chatInput.value = '';
            chatSendBtn.disabled = true;
            addTyping(chatMessagesEl, 'chatTypingIndicator');

            try {
                const resp = await fetch(`${BASE}/ask`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        question: q,
                        conversation_history: conversationHistory.slice(-6),
                    }),
                });
                const data = await resp.json();
                removeTyping('chatTypingIndicator');

                const answer = data.answer || 'Sorry, I couldn\'t process that.';
                const source = data.source || 'unknown';

                addMessage(chatMessagesEl, answer, 'bot', source);

                conversationHistory.push({ role: 'user', content: q });
                conversationHistory.push({ role: 'assistant', content: answer });

            } catch (err) {
                removeTyping('chatTypingIndicator');
                addMessage(chatMessagesEl, '⚠️ Failed to get a response. Please try again.', 'bot');
            }

            chatSendBtn.disabled = false;
            chatInput.focus();
        }

        // --- Full-page Tab Logic ---
        let currentAnalystResponse = null;

        // Check status when tab becomes visible
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                if (btn.dataset.tab === 'analyst') {
                    if (!llmWarmupDone) checkLlmStatus();
                    setTimeout(() => analystInputEl.focus(), 100);
                }
            });
        });

        analystExamplesEl?.addEventListener('click', (e) => {
            const card = e.target.closest('.analyst-example-card');
            if (card?.dataset?.q) {
                analystInputEl.value = card.dataset.q;
                sendAnalystQuestion();
            }
        });

        analystInputEl.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendAnalystQuestion(); }
        });
        analystSendBtn.addEventListener('click', sendAnalystQuestion);

        function _renderMd(raw) {
            return Proto.esc(raw)
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/^• /gm, '<br>• ')
                .replace(/\n\n/g, '<br><br>')
                .replace(/\n/g, '<br>');
        }

        function addAnalystMsg(text, type) {
            const div = document.createElement('div');
            div.className = `chat-msg chat-msg-${type}`;
            const bubble = document.createElement('div');
            bubble.className = 'chat-bubble';
            bubble.innerHTML = _renderMd(text);
            div.appendChild(bubble);
            analystMessagesEl.appendChild(div);
            analystMessagesEl.scrollTop = analystMessagesEl.scrollHeight;
            return div;
        }

        function addAnalystResponse(data) {
            const answerText = data.answer || 'No answer generated.';
            const isGuardrail = !data.in_scope;
            const src = data.source || 'unknown';

            // Source badge logic
            let badgeIcon = '🧠';
            let badgeText = 'AI Analysis';
            if (src === 'computed') { badgeIcon = '🔢'; badgeText = 'Computed'; }
            else if (src === 'mistral_narrator') { badgeIcon = '🧠'; badgeText = 'AI Analysis'; }
            else if (src === 'template') { badgeIcon = '📋'; badgeText = 'Template'; }
            else if (src === 'guardrail') { badgeIcon = '🛡️'; badgeText = 'Guardrail'; }

            const div = document.createElement('div');
            div.className = 'chat-msg chat-msg-bot';

            if (isGuardrail) {
                div.innerHTML = `<div class="chat-bubble">🛡️ ${_renderMd(answerText)}</div>`;
            } else {
                div.innerHTML = `
                    <div class="chat-bubble unified-bubble">
                        ${_renderMd(answerText)}
                    </div>
                    <div class="chat-source-tag">${badgeIcon} ${badgeText}</div>
                `;
            }

            analystMessagesEl.appendChild(div);
            analystMessagesEl.scrollTop = analystMessagesEl.scrollHeight;
        }

        const analystHistory = [];

        async function sendAnalystQuestion() {
            const q = analystInputEl.value.trim();
            if (!q) return;
            if (analystExamplesEl) analystExamplesEl.style.display = 'none';

            addAnalystMsg(q, 'user');
            analystInputEl.value = '';
            analystSendBtn.disabled = true;

            const typingId = 'analystTyping_' + Date.now();
            const typingEl = document.createElement('div');
            typingEl.className = 'chat-msg chat-msg-bot';
            typingEl.id = typingId;
            typingEl.innerHTML = '<div class="chat-typing"><span></span><span></span><span></span></div>';
            analystMessagesEl.appendChild(typingEl);
            analystMessagesEl.scrollTop = analystMessagesEl.scrollHeight;

            // Track which tab is active at time of send
            const sentFromTab = document.querySelector('.tab-btn.active')?.dataset?.tab || 'analyst';

            try {
                const resp = await fetch(`${BASE}/ask`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ question: q, conversation_history: analystHistory.slice(-6) }),
                });
                const data = await resp.json();
                document.getElementById(typingId)?.remove();

                addAnalystResponse(data);

                // ── Toast notification if user switched to another tab while waiting ──
                const currentTab = document.querySelector('.tab-btn.active')?.dataset?.tab;
                if (currentTab && currentTab !== 'analyst') {
                    const isError = (data.source || '').includes('error');
                    _toast.show(
                        isError ? 'AI answered — check the result' : 'AI Answer Ready — click to view',
                        isError ? 'warning' : 'success',
                        8000,
                        () => {
                            // Navigate back to AI tab on toast click
                            document.querySelector('.tab-btn[data-tab="analyst"]')?.click();
                        }
                    );
                }

                const finalAns = data.answer || '';
                analystHistory.push({ role: 'user', content: q });
                analystHistory.push({ role: 'assistant', content: finalAns });
            } catch (err) {
                document.getElementById(typingId)?.remove();
                addAnalystMsg('⚠️ Failed to get a response. Please try again.', 'bot');
                _toast.show('AI request failed — please try again', 'error', 5000);
            }

            analystSendBtn.disabled = false;
            analystInputEl.focus();
        }
    })();

})();
