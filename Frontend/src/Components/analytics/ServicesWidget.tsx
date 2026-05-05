"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import axios from "axios";
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend, BarChart, Bar, XAxis, YAxis, CartesianGrid } from "recharts";
import { useIsVisible } from "@/Hooks/useIsVisible";
import { getAnalyticsServices } from "@/lib/constants";

const SERVICE_DISPLAY_NAMES: Record<string, string> = {
  soc_simple: "SOC",
  doc_generator: "SOC for Procurement",
  milbot: "MIL Bot",
};

const getServiceDisplayName = (service: string) => {
  return SERVICE_DISPLAY_NAMES[service] ?? service;
};

export function ServicesWidget() {
  const [filter, setFilter] = useState("today");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [viewMode, setViewMode] = useState<"numerical" | "graphical">("numerical");
  const [metric, setMetric] = useState<"requests" | "avg_response_time">("requests");
  interface ServiceMetric {
    service: string;
    requests: number;
    avg_response_time: number;
  }

  interface GraphicalData {
    [date: string]: {
      [service: string]: {
        requests: number;
        avg_response_time: number;
      };
    };
  }

  const [data, setData] = useState<{ numerical_data: ServiceMetric[]; graphical_data: GraphicalData }>({
    numerical_data: [],
    graphical_data: {}
  });
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 }, false);
  const lastFetchedKey = useRef<string | null>(null);
  const [animateChart, setAnimateChart] = useState(false);

  const colors = ["#2D4A1F", "#5D7A2E", "#8B9D5E", "#B8860B", "#DAA520", "#4B7B8C", "#6B9FAB", "#8B0000", "#4B0082"];

  const fetchServices = useCallback(async () => {
    setLoading(true);
    try {
      if (filter === "custom" && (!startDate || !endDate)) { setLoading(false); return; }
      let url = `${getAnalyticsServices}?filter=${filter}`;
      if (filter === "custom") url += `&start_date=${startDate}&end_date=${endDate}`;
      const res = await axios.get(url, { withCredentials: true });
      setData({ numerical_data: res.data.numerical_data || [], graphical_data: res.data.graphical_data || {} });
    } catch (err) {
      console.error("Failed to fetch services", err);
    } finally {
      setLoading(false);
    }
  }, [filter, startDate, endDate]);

  useEffect(() => {
    if (isVisible) {
      const currentKey = `${filter}|${startDate}|${endDate}`;
      if (lastFetchedKey.current !== currentKey) {
        lastFetchedKey.current = currentKey;
        fetchServices();
      }
      setAnimateChart(true);
    } else {
      setAnimateChart(false);
    }
  }, [filter, startDate, endDate, isVisible, fetchServices]);

  const aggregatedData = (() => {
    const totals: Record<string, { sum: number, count: number }> = {};
    
    // Use numerical_data if available as it's already aggregated by backend
    if (data.numerical_data && data.numerical_data.length > 0) {
      return data.numerical_data.map(item => ({
        name: getServiceDisplayName(item.service),
        value: metric === "requests" ? item.requests : item.avg_response_time
      })).sort((a, b) => b.value - a.value);
    }

    // Fallback or graphical detailed aggregation
    Object.values(data.graphical_data).forEach((dayObj) => {
      Object.entries(dayObj).forEach(([service, metrics]) => {
        if (!totals[service]) totals[service] = { sum: 0, count: 0 };
        if (typeof metrics === 'object') {
          totals[service].sum += (metric === "requests" ? metrics.requests : metrics.avg_response_time * metrics.requests);
          totals[service].count += metrics.requests;
        } else {
          // Legacy support
          totals[service].sum += Number(metrics);
          totals[service].count += 1;
        }
      });
    });

    return Object.entries(totals)
      .map(([service, stats]) => ({
        name: getServiceDisplayName(service),
        value: metric === "requests" ? stats.sum : (stats.count > 0 ? stats.sum / stats.count : 0)
      }))
      .sort((a, b) => b.value - a.value);
  })();

  const totalMetricValue = aggregatedData.reduce((sum, item) => sum + item.value, 0);

  interface TooltipPayload {
    name: string;
    value: number;
  }

  interface TooltipProps {
    active?: boolean;
    payload?: Array<{ payload: TooltipPayload }>;
  }

  const CustomTooltip = ({ active, payload }: TooltipProps) => {
    if (active && payload && payload.length) {
      const { name, value } = payload[0].payload;
      const unit = metric === "requests" ? "queries" : "sec avg";
      return (
        <div className="bg-white border border-gray-100 shadow-lg rounded-lg px-3 py-2 text-xs">
          <p className="font-bold text-army-forest">{name}</p>
          <p className="text-gray-600">
            {metric === "requests" ? value.toLocaleString() : value.toFixed(3)} {unit}
          </p>
          {metric === "requests" && totalMetricValue > 0 && (
            <p className="text-army-steel font-semibold">
              {((value / totalMetricValue) * 100).toFixed(1)}% of total
            </p>
          )}
        </div>
      );
    }
    return null;
  };

  interface LegendEntry {
    color: string;
    value: string;
  }

  interface LegendProps {
    payload?: LegendEntry[];
  }

  const CustomLegend = ({ payload }: LegendProps) => (
    <div className="flex flex-wrap gap-x-4 gap-y-1 justify-center mt-4 max-h-[60px] overflow-y-auto pr-1 custom-scrollbar">
      {(payload || []).map((entry, idx) => (
        <div key={idx} className="flex items-center gap-1.5 text-[11px] text-army-forest font-medium">
          <span className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: entry.color }} />
          {entry.value}
        </div>
      ))}
    </div>
  );

  return (
    <div ref={ref} className="w-full min-h-[400px] p-6 rounded-2xl shadow-lg flex flex-col border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="flex justify-between items-start mb-5">
        <div>
          <h3 className="text-lg font-bold text-army-forest tracking-widest uppercase">Service Utilization</h3>
          <p className="text-xs text-army-steel mt-0.5">Distribution of queries across services</p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {/* Row 1: Date Filter + Metric Toggle */}
          <div className="flex items-center gap-2">

            <div className="flex rounded-lg overflow-hidden border border-army-olive/20 text-[10px] h-[32px]">
              <button 
                onClick={() => setMetric("requests")} 
                className={`px-3 py-1 font-bold transition-all ${metric === "requests" ? "bg-army-olive text-white" : "bg-gray-50 text-army-steel hover:bg-gray-100"}`}
              >
                QUERIES
              </button>
              <button 
                onClick={() => setMetric("avg_response_time")} 
                className={`px-3 py-1 font-bold transition-all ${metric === "avg_response_time" ? "bg-army-olive text-white" : "bg-gray-50 text-army-steel hover:bg-gray-100"}`}
              >
                RESP. TIME
              </button>
            </div>

            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="text-xs p-1.5 border border-army-olive/30 rounded-lg bg-white text-army-forest font-semibold focus:outline-none h-[32px]"
            >
              <option value="today">Today</option>
              <option value="current_week">Current Week</option>
              <option value="last_week">Last Week</option>
              <option value="current_month">Current Month</option>
              <option value="last_month">Last Month</option>
              <option value="custom">Custom Range</option>
            </select>
          </div>

          {/* Row 2: Custom Date Inputs (if active) */}
          {filter === "custom" && (
            <div className="flex gap-1 mb-1">
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="text-xs border border-army-olive/30 p-1.5 rounded-lg text-army-forest focus:outline-none h-[30px]" />
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="text-xs border border-army-olive/30 p-1.5 rounded-lg text-army-forest focus:outline-none h-[30px]" />
            </div>
          )}

          {/* Row 3: View Mode Toggle */}
          <div className="flex rounded-lg overflow-hidden border border-army-olive/20 text-[10px] h-[32px]">
            <button 
              onClick={() => setViewMode("numerical")} 
              className={`px-3 py-1.5 font-bold tracking-tighter transition-all ${viewMode === "numerical" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}
            >
              NUMERICAL
            </button>
            <button 
              onClick={() => setViewMode("graphical")} 
              className={`px-3 py-1.5 font-bold tracking-tighter transition-all ${viewMode === "graphical" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}
            >
              GRAPHICAL
            </button>
          </div>
        </div>
      </div>

      <div className="flex-1 min-h-[280px] flex flex-col justify-center">
        {loading ? (
          <div className="text-center text-army-steel text-sm animate-pulse">Loading...</div>
        ) : viewMode === "numerical" ? (
          [...data.numerical_data].sort((a, b) => b.requests - a.requests).length === 0 ? (
            <div className="text-center text-sm italic text-gray-400 mt-8">No service activity for this period.</div>
          ) : (
            <div className="overflow-y-auto max-h-[200px] pr-2 custom-scrollbar border-t border-gray-50 pt-2">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-xs text-army-steel uppercase tracking-wider border-b border-gray-100">
                    <th className="pb-2 text-left font-semibold">Service</th>
                    <th className="pb-2 text-right font-semibold">{metric === "requests" ? "Queries" : "Avg. Response"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {[...data.numerical_data].sort((a, b) => (metric === "requests" ? b.requests - a.requests : b.avg_response_time - a.avg_response_time)).map((row, idx) => (
                    <tr key={idx} className="hover:bg-gray-50/50 transition-colors">
                      <td className="py-2.5 flex items-center gap-2">
                        <span className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: colors[idx % colors.length] }} />
                        <span className="font-semibold text-army-forest">{getServiceDisplayName(row.service)}</span>
                      </td>
                      <td className="py-2.5 text-right tabular-nums font-bold text-army-forest">
                        {metric === "requests" ? row.requests.toLocaleString() : `${row.avg_response_time.toFixed(3)}s`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : (
          aggregatedData.length === 0 ? (
            <div className="text-center text-sm italic text-gray-400 mt-8">No timeline data available.</div>
          ) : metric === "requests" ? (
            animateChart ? (
            <div className="w-full h-[320px] animate-chart-enter">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={aggregatedData}
                  cx="50%"
                  cy="45%"
                  innerRadius={60}
                  outerRadius={100}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {aggregatedData.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                  ))}
                </Pie>
                <Tooltip content={<CustomTooltip />} />
                <Legend content={<CustomLegend />} />
              </PieChart>
            </ResponsiveContainer>
            </div>
            ) : null
          ) : animateChart ? (
            <div className="w-full h-[320px] animate-chart-enter">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={aggregatedData} layout="vertical" margin={{ left: 40, right: 40 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={true} vertical={false} stroke="#f0f0f0" />
                <XAxis type="number" hide />
                <YAxis dataKey="name" type="category" width={100} tick={{ fontSize: 10, fontWeight: 700, fill: "#2D4A1F" }} axisLine={false} tickLine={false} />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: '#f8f9fa' }} />
                <Bar dataKey="value" radius={[0, 4, 4, 0]} barSize={20} animationDuration={1500}>
                  {aggregatedData.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            </div>
          ) : null
        )}
      </div>
    </div>
  );
}
