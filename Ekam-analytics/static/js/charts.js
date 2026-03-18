/**
 * Prototype — Chart.js Wrapper
 * All charts use maintainAspectRatio: false + fixed container heights.
 */
const ProtoCharts = {
    instances: {},

    destroy(id) {
        if (this.instances[id]) { this.instances[id].destroy(); delete this.instances[id]; }
    },

    create(id, config) {
        this.destroy(id);
        const ctx = document.getElementById(id);
        if (!ctx) return null;
        const chart = new Chart(ctx, config);
        this.instances[id] = chart;
        return chart;
    },

    /* ── Dark theme defaults ─────────────────────────────── */
    _darkTheme(title) {
        return {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 700, easing: 'easeOutQuart' },
            plugins: {
                legend: { display: false },
                title: {
                    display: !!title,
                    text: title,
                    color: '#f1f5f9',
                    font: { size: 13, weight: '600', family: "'Segoe UI', system-ui, sans-serif" },
                    padding: { bottom: 12 },
                },
                tooltip: {
                    backgroundColor: 'rgba(15,23,42,0.95)',
                    titleColor: '#f1f5f9',
                    bodyColor: '#94a3b8',
                    borderColor: 'rgba(148,163,184,0.12)',
                    borderWidth: 1,
                    cornerRadius: 10,
                    padding: 12,
                    titleFont: { weight: '600' },
                    displayColors: true,
                    boxPadding: 4,
                },
            },
            scales: {
                x: this._axis(),
                y: { ...this._axis(), beginAtZero: true },
            },
        };
    },

    _axis() {
        return {
            grid: { color: 'rgba(148,163,184,0.06)', drawBorder: false },
            ticks: { color: '#64748b', font: { size: 11 }, maxTicksLimit: 12, maxRotation: 35 },
            border: { display: false },
        };
    },

    /* ── Chart Types ─────────────────────────────────────── */
    bar(id, labels, values, title) {
        const n = labels.length;
        return this.create(id, {
            type: 'bar',
            data: {
                labels,
                datasets: [{
                    label: title,
                    data: values,
                    backgroundColor: Proto.colorsAlpha(n, 0.75),
                    borderColor: Proto.colors(n),
                    borderWidth: 1.5,
                    borderRadius: 6,
                    borderSkipped: false,
                    maxBarThickness: 50,
                }]
            },
            options: this._darkTheme(title),
        });
    },

    horizontalBar(id, labels, values, title) {
        const n = labels.length;
        return this.create(id, {
            type: 'bar',
            data: {
                labels,
                datasets: [{
                    label: title,
                    data: values,
                    backgroundColor: Proto.colorsAlpha(n, 0.75),
                    borderColor: Proto.colors(n),
                    borderWidth: 1,
                    borderRadius: 5,
                    borderSkipped: false,
                }]
            },
            options: {
                ...this._darkTheme(title),
                indexAxis: 'y',
            },
        });
    },

    /** Divergent horizontal bar (for correlations: green positive, red negative) */
    divergentBar(id, labels, values, title) {
        const colors = values.map(v => v >= 0 ? 'rgba(52,211,153,0.75)' : 'rgba(248,113,113,0.75)');
        const borders = values.map(v => v >= 0 ? '#34d399' : '#f87171');
        return this.create(id, {
            type: 'bar',
            data: {
                labels,
                datasets: [{
                    label: title,
                    data: values,
                    backgroundColor: colors,
                    borderColor: borders,
                    borderWidth: 1,
                    borderRadius: 5,
                    borderSkipped: false,
                }]
            },
            options: {
                ...this._darkTheme(title),
                indexAxis: 'y',
                scales: {
                    x: { ...this._axis(), min: -1, max: 1 },
                    y: this._axis(),
                },
            },
        });
    },

    line(id, labels, values, title) {
        return this.create(id, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: title,
                    data: values,
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99,102,241,0.08)',
                    fill: true,
                    tension: 0.35,
                    pointRadius: values.length > 40 ? 0 : 3,
                    pointHoverRadius: 5,
                    pointBackgroundColor: '#6366f1',
                    borderWidth: 2.5,
                }]
            },
            options: this._darkTheme(title),
        });
    },

    scatter(id, xData, yData, title, xLabel, yLabel) {
        const data = xData.map((x, i) => ({ x, y: yData[i] }));
        return this.create(id, {
            type: 'scatter',
            data: {
                datasets: [{
                    label: title,
                    data,
                    backgroundColor: 'rgba(99,102,241,0.5)',
                    borderColor: 'rgba(99,102,241,0.8)',
                    pointRadius: data.length > 300 ? 2 : 4,
                    pointHoverRadius: 6,
                }]
            },
            options: {
                ...this._darkTheme(title),
                scales: {
                    x: { ...this._axis(), title: { display: true, text: xLabel, color: '#94a3b8', font: { size: 11 } } },
                    y: { ...this._axis(), title: { display: true, text: yLabel, color: '#94a3b8', font: { size: 11 } } },
                },
            },
        });
    },

    pie(id, labels, values, title, type = 'doughnut') {
        return this.create(id, {
            type,
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: Proto.colorsAlpha(labels.length, 0.8),
                    borderColor: '#0f172a',
                    borderWidth: 2.5,
                    hoverOffset: 6,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: type === 'doughnut' ? '60%' : 0,
                plugins: {
                    legend: {
                        position: 'right',
                        labels: { color: '#94a3b8', padding: 10, font: { size: 11 }, usePointStyle: true, pointStyle: 'circle' },
                    },
                    title: { display: !!title, text: title, color: '#f1f5f9', font: { size: 13, weight: '600' } },
                    tooltip: {
                        backgroundColor: 'rgba(15,23,42,0.95)',
                        titleColor: '#f1f5f9',
                        bodyColor: '#94a3b8',
                        borderColor: 'rgba(148,163,184,0.12)',
                        borderWidth: 1,
                        cornerRadius: 10,
                        padding: 12,
                    },
                },
            },
        });
    },

    forecast(id, historical, forecast, title) {
        const allDates = [...historical.dates, ...forecast.dates];
        const histData = [...historical.values, ...new Array(forecast.dates.length).fill(null)];
        const foreData = [...new Array(historical.dates.length).fill(null), ...forecast.values];
        const upper = forecast.upper ? [...new Array(historical.dates.length).fill(null), ...forecast.upper] : null;
        const lower = forecast.lower ? [...new Array(historical.dates.length).fill(null), ...forecast.lower] : null;

        const datasets = [
            {
                label: 'Historical',
                data: histData,
                borderColor: '#6366f1',
                backgroundColor: 'rgba(99,102,241,0.05)',
                fill: false, tension: 0.25,
                pointRadius: histData.length > 80 ? 0 : 2, borderWidth: 2.5,
            },
            {
                label: 'Forecast',
                data: foreData,
                borderColor: '#34d399',
                fill: false, tension: 0.25,
                pointRadius: 3, borderWidth: 2.5, borderDash: [6, 3],
            },
        ];
        if (upper) datasets.push({ label: 'Upper CI', data: upper, borderColor: 'rgba(52,211,153,0.25)', backgroundColor: 'rgba(52,211,153,0.04)', fill: '+1', pointRadius: 0, borderWidth: 1, borderDash: [3, 3] });
        if (lower) datasets.push({ label: 'Lower CI', data: lower, borderColor: 'rgba(52,211,153,0.25)', fill: false, pointRadius: 0, borderWidth: 1, borderDash: [3, 3] });

        return this.create(id, {
            type: 'line',
            data: { labels: allDates, datasets },
            options: {
                ...this._darkTheme(title),
                plugins: {
                    ...this._darkTheme(title).plugins,
                    legend: { display: true, labels: { color: '#94a3b8', usePointStyle: true, pointStyle: 'line' } },
                },
            },
        });
    },

    fromAggregation(id, result, chartType, title) {
        const labels = result.labels || [];
        const values = result.values || [];
        if (chartType === 'pie' || chartType === 'doughnut') return this.pie(id, labels, values, title, chartType);
        if (chartType === 'polarArea') {
            return this.create(id, {
                type: 'polarArea',
                data: { labels, datasets: [{ data: values, backgroundColor: Proto.colorsAlpha(labels.length, 0.7) }] },
                options: { responsive: true, maintainAspectRatio: false, plugins: { title: { display: true, text: title, color: '#f1f5f9' }, legend: { position: 'right', labels: { color: '#94a3b8' } } } },
            });
        }
        if (chartType === 'line') return this.line(id, labels, values, title);
        return this.bar(id, labels, values, title);
    },
};
