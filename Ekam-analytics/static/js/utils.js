/**
 * Ekam — Shared Utilities
 */
const Proto = {
    async api(url, opts = {}) {
        const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
        if (!r.ok) { const e = await r.json().catch(() => ({ detail: 'Request failed' })); throw new Error(e.detail || 'API error'); }
        return r.json();
    },

    async post(url, body) {
        return this.api(url, { method: 'POST', body: JSON.stringify(body) });
    },

    /** HTML table */
    createTable(headers, rows, maxRows = 100) {
        const d = rows.slice(0, maxRows);
        let h = '<div class="table-wrap"><table><thead><tr>';
        headers.forEach(c => h += `<th>${this.esc(c)}</th>`);
        h += '</tr></thead><tbody>';
        d.forEach(row => { h += '<tr>'; row.forEach(v => h += `<td>${this.esc(String(v ?? '—'))}</td>`); h += '</tr>'; });
        h += '</tbody></table></div>';
        if (rows.length > maxRows) h += `<p style="color:var(--text-dim);font-size:0.75rem;margin-top:0.4rem;">Showing ${maxRows} of ${rows.length} rows</p>`;
        return h;
    },

    esc(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; },

    /** Human-friendly number formatting */
    fmt(n, decimals = 2) {
        if (n === null || n === undefined || isNaN(n)) return '—';
        const num = Number(n);
        if (Math.abs(num) >= 1e9) return (num / 1e9).toFixed(1) + 'B';
        if (Math.abs(num) >= 1e6) return (num / 1e6).toFixed(1) + 'M';
        if (Math.abs(num) >= 1e4) return (num / 1e3).toFixed(1) + 'K';
        return num.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: decimals });
    },

    /** Raw number format (no abbreviation) */
    fmtRaw(n, decimals = 2) {
        if (n === null || n === undefined || isNaN(n)) return '—';
        return Number(n).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: decimals });
    },

    fmtBytes(b) {
        if (b < 1024) return b + ' B';
        if (b < 1024 * 1024) return (b / 1024).toFixed(1) + ' KB';
        return (b / (1024 * 1024)).toFixed(1) + ' MB';
    },

    /** Describe skewness in plain English */
    describeSkew(skew) {
        if (skew === null || skew === undefined) return '—';
        const v = Math.abs(skew);
        if (v < 0.5) return 'Balanced';
        if (v < 1) return skew > 0 ? 'Slightly bunched left' : 'Slightly bunched right';
        return skew > 0 ? 'Most values are low, few very high' : 'Most values are high, few very low';
    },

    /** Describe kurtosis in plain English */
    describeKurtosis(k) {
        if (k === null || k === undefined) return '—';
        if (k < -0.5) return 'Very consistent, few surprises';
        if (k < 1) return 'Normal spread';
        if (k < 3) return 'Some extreme values';
        return 'Frequent extreme values';
    },

    /** Describe CV in plain English */
    describeCV(cv) {
        if (cv === null || cv === undefined || isNaN(cv)) return '—';
        const v = Math.abs(cv);
        if (v < 0.15) return 'Very consistent';
        if (v < 0.5) return 'Moderate variation';
        if (v < 1) return 'Highly variable';
        return 'Extremely variable';
    },

    /** Type badge HTML */
    typeBadge(type) {
        const cls = { numeric: 'type-numeric', categorical: 'type-categorical', datetime: 'type-datetime', boolean: 'type-boolean', high_cardinality_categorical: 'type-categorical', text: 'type-text', id: 'type-id' };
        const labels = { numeric: '123', categorical: 'ABC', datetime: '📅', boolean: '✓/✗', high_cardinality_categorical: 'ABC+', text: 'TXT', id: '#ID' };
        return `<span class="type-badge ${cls[type] || ''}">${labels[type] || type}</span>`;
    },

    /** Generate plain-English chart inference */
    generateChartInference(labels, values, chartType, xCol, yCol, aggFunc) {
        if (!labels || !values || labels.length === 0) return '';
        const maxIdx = values.indexOf(Math.max(...values));
        const minIdx = values.indexOf(Math.min(...values));
        const maxVal = values[maxIdx];
        const minVal = values[minIdx];
        const avg = values.reduce((a, b) => a + b, 0) / values.length;
        const maxLabel = labels[maxIdx];
        const minLabel = labels[minIdx];

        let text = '';
        const metric = yCol ? `${aggFunc || 'average'} ${yCol}` : 'count';

        if (chartType === 'pie' || chartType === 'doughnut') {
            const total = values.reduce((a, b) => a + b, 0);
            const topPct = ((maxVal / total) * 100).toFixed(1);
            text = `"${maxLabel}" dominates with ${topPct}% of the total. `;
            if (labels.length <= 5) {
                text += `There are ${labels.length} categories in total.`;
            } else {
                const top3Sum = [...values].sort((a, b) => b - a).slice(0, 3).reduce((a, b) => a + b, 0);
                text += `Top 3 categories account for ${((top3Sum / total) * 100).toFixed(0)}% of all values.`;
            }
        } else {
            text = `"${maxLabel}" has the highest ${metric} (${this.fmt(maxVal)})`;
            if (maxLabel !== minLabel) {
                text += `, while "${minLabel}" has the lowest (${this.fmt(minVal)})`;
                const ratio = minVal > 0 ? (maxVal / minVal).toFixed(1) : 'N/A';
                if (ratio !== 'N/A' && ratio > 1.5) text += ` — a ${ratio}× difference`;
            }
            text += '. ';
            if (values.length > 3) {
                const stdDev = Math.sqrt(values.reduce((s, v) => s + (v - avg) ** 2, 0) / values.length);
                const cv = avg > 0 ? stdDev / avg : 0;
                if (cv < 0.2) text += 'Values are fairly consistent across categories.';
                else if (cv < 0.5) text += 'There\'s moderate variation between categories.';
                else text += 'There\'s significant variation — some categories stand out clearly.';
            }
        }
        return text;
    },

    /** Color palette — vibrant, carefully curated */
    palette: [
        '#6366f1', '#8b5cf6', '#38bdf8', '#34d399', '#fbbf24',
        '#fb7185', '#22d3ee', '#f472b6', '#a78bfa', '#fb923c',
        '#4ade80', '#e879f9', '#2dd4bf', '#818cf8', '#f97316',
        '#c084fc', '#facc15', '#67e8f9', '#a3e635', '#f43f5e',
    ],

    colors(n) {
        const r = [];
        for (let i = 0; i < n; i++) r.push(this.palette[i % this.palette.length]);
        return r;
    },

    colorsAlpha(n, alpha = 0.6) {
        return this.colors(n).map(c => {
            const r = parseInt(c.slice(1, 3), 16);
            const g = parseInt(c.slice(3, 5), 16);
            const b = parseInt(c.slice(5, 7), 16);
            return `rgba(${r},${g},${b},${alpha})`;
        });
    },

    /** Stored data for export */
    _exportData: {},

    /** Export data as CSV download */
    exportCSV(key) {
        const data = this._exportData[key];
        if (!data) { alert('No data available for export.'); return; }
        const { headers, rows } = data;
        const csv = [headers.join(','), ...rows.map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(','))].join('\n');
        const blob = new Blob([csv], { type: 'text/csv' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url; a.download = `${key}.csv`; a.click();
        URL.revokeObjectURL(url);
    },

    /** Export data as JSON download */
    exportJSON(key) {
        const data = this._exportData[key];
        if (!data) { alert('No data available for export.'); return; }
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url; a.download = `${key}.json`; a.click();
        URL.revokeObjectURL(url);
    },
};
