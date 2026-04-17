"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import axios from "axios";
import { AreaChart, Area, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useIsVisible } from "@/Hooks/useIsVisible";
import { getAnalyticsRegistrations } from "@/lib/constants";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function RegistrationsWidget() {
  const [filter, setFilter] = useState("current_week");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [viewMode, setViewMode] = useState<"numerical" | "graphical">("graphical");
  interface GraphicalDataItem {
    date: string;
    count: number;
  }

  const [data, setData] = useState<{ numerical_total: number; graphical_data: GraphicalDataItem[] }>({
    numerical_total: 0,
    graphical_data: []
  });
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 }, false);
  const lastFetchedKey = useRef<string | null>(null);
  const [animateChart, setAnimateChart] = useState(false);

  const fetchRegs = useCallback(async () => {
    setLoading(true);
    try {
      if (filter === "custom" && (!startDate || !endDate)) { setLoading(false); return; }
      let url = `${getAnalyticsRegistrations}?filter=${filter}`;
      if (filter === "custom") url += `&start_date=${startDate}&end_date=${endDate}`;
      const res = await axios.get(url, { withCredentials: true });
      setData({ numerical_total: res.data.numerical_total || 0, graphical_data: res.data.graphical_data || [] });
    } catch (err) {
      console.error("Failed to fetch registrations", err);
    } finally {
      setLoading(false);
    }
  }, [filter, startDate, endDate]);

  useEffect(() => {
    if (isVisible) {
      const currentKey = `${filter}|${startDate}|${endDate}`;
      if (lastFetchedKey.current !== currentKey) {
        lastFetchedKey.current = currentKey;
        fetchRegs();
      }
      setAnimateChart(true);
    } else {
      setAnimateChart(false);
    }
  }, [filter, startDate, endDate, isVisible, fetchRegs]);

  const isWeekFilter = filter === "current_week" || filter === "last_week";

  const daysBetween = (() => {
    if (data.graphical_data.length < 2) return 0;
    const first = new Date(data.graphical_data[0].date + "T00:00:00");
    const last = new Date(data.graphical_data[data.graphical_data.length - 1].date + "T00:00:00");
    return Math.round((last.getTime() - first.getTime()) / 86400000);
  })();

  const isLongRange = (!isWeekFilter) && daysBetween > 10;

  // Smart Y-axis scaling
  const yAxisDomain = (() => {
    if (data.graphical_data.length === 0) return [0, 10] as [number, number];
    const values = data.graphical_data.map(d => d.count || 0);
    const maxValue = Math.max(...values);
    
    if (maxValue === 0) return [0, 10] as [number, number];
    
    // For better visualization, set a minimum range
    const minRange = Math.max(maxValue * 0.1, 5);
    const topValue = Math.ceil((maxValue + minRange) / 10) * 10;
    
    return [0, topValue] as [number, number];
  })();

  const CustomXTick = ({ x = 0, y = 0, payload, index = 0 }: { x?: number; y?: number; payload?: { value?: string }; index?: number }) => {
    const dateStr = payload?.value || '';
    if (!dateStr) return null;
    const d = new Date(dateStr + "T00:00:00");
    const total = data.graphical_data.length;

    if (isLongRange) {
      if (index !== 0 && index !== total - 1) return null;
      const label = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
      return (
        <g transform={`translate(${x},${y})`}>
          <text x={0} y={0} dy={12} textAnchor="middle" fill="#2D4A1F" fontSize={10} fontWeight={600}>{label}</text>
        </g>
      );
    }

    if (isWeekFilter) {
      const day = WEEKDAYS[d.getDay()];
      const dm = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
      return (
        <g transform={`translate(${x},${y})`}>
          <text x={0} y={0} dy={12} textAnchor="middle" fill="#2D4A1F" fontSize={10} fontWeight={600}>{day}</text>
          <text x={0} y={0} dy={24} textAnchor="middle" fill="#5D7A2E" fontSize={9} fontWeight={500}>{`(${dm})`}</text>
        </g>
      );
    }

    const label = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
    return (
      <g transform={`translate(${x},${y})`}>
        <text x={0} y={0} dy={12} textAnchor="middle" fill="#2D4A1F" fontSize={10} fontWeight={600}>{label}</text>
      </g>
    );
  };

  const tooltipLabelFormatter = (l: unknown) => {
    if (!l) return "";
    const d = new Date(l + "T00:00:00");
    if (isWeekFilter) {
      const day = WEEKDAYS[d.getDay()];
      return `${day}, ${d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}`;
    }
    return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  };

  return (
    <div ref={ref} className="w-full min-h-[350px] p-6 rounded-2xl shadow-lg flex flex-col border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="flex justify-between items-start mb-5">
        <div>
          <h3 className="text-lg font-bold text-[#B8860B] tracking-widest uppercase">New Registrations</h3>
          <p className="text-xs text-army-steel mt-0.5">Users registered in this period</p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="text-xs p-1.5 border border-[#B8860B]/30 rounded-lg bg-white text-[#B8860B] font-semibold focus:outline-none focus:ring-2 focus:ring-[#B8860B]/30"
          >
            <option value="today">Today</option>
            <option value="current_week">Current Week</option>
            <option value="last_week">Last Week</option>
            <option value="current_month">Current Month</option>
            <option value="last_month">Last Month</option>
            <option value="custom">Custom Range</option>
          </select>
          {filter === "custom" && (
            <div className="flex gap-1">
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="text-xs border border-[#B8860B]/30 p-1 rounded text-[#B8860B] focus:outline-none" />
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="text-xs border border-[#B8860B]/30 p-1 rounded text-[#B8860B] focus:outline-none" />
            </div>
          )}
          <div className="flex rounded-lg overflow-hidden border border-[#B8860B]/20 text-xs">
            <button onClick={() => setViewMode("numerical")} className={`px-3 py-1.5 font-semibold transition-all ${viewMode === "numerical" ? "bg-[#B8860B] text-white" : "text-army-steel hover:bg-gray-50"}`}>NUMERICAL</button>
            <button onClick={() => setViewMode("graphical")} className={`px-3 py-1.5 font-semibold transition-all ${viewMode === "graphical" ? "bg-[#B8860B] text-white" : "text-army-steel hover:bg-gray-50"}`}>GRAPHICAL</button>
          </div>
        </div>
      </div>

      <div className="flex-1 flex flex-col justify-center items-center min-h-[220px]">
        {loading ? (
          <div className="text-army-steel text-sm animate-pulse">Loading...</div>
        ) : viewMode === "numerical" ? (
          <div className="text-center py-4">
            <div className="text-8xl font-black text-[#B8860B] tracking-tight">{data.numerical_total.toLocaleString()}</div>
            <div className="text-xs text-army-steel font-semibold uppercase tracking-widest mt-3">Total Registrations</div>
          </div>
        ) : data.graphical_data.length === 0 ? (
          <div className="text-army-steel text-sm italic">No data for this period.</div>
        ) : animateChart ? (
          <div className="w-full h-[230px] animate-chart-enter">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data.graphical_data} margin={{ top: 5, right: 5, left: -15, bottom: isWeekFilter ? 20 : 10 }}>
              <defs>
                <linearGradient id="regsGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#B8860B" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#B8860B" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" vertical={false} />
              <XAxis
                dataKey="date"
                tick={<CustomXTick />}
                tickLine={false}
                axisLine={false}
                height={isWeekFilter ? 40 : 20}
              />
              <YAxis 
                tick={{ fill: "#94a3b8", fontSize: 10 }} 
                tickLine={false} 
                axisLine={false} 
                allowDecimals={false}
                domain={yAxisDomain}
                tickFormatter={(value) => {
                  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
                  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
                  return value.toString();
                }}
              />
              <Tooltip
                formatter={(v: unknown) => [v as number, "Registrations"]}
                labelFormatter={tooltipLabelFormatter}
                contentStyle={{ borderRadius: "8px", border: "1px solid #e2e8f0", fontSize: "12px", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.05)" }}
              />
              <Area type="monotone" dataKey="count" stroke="#B8860B" strokeWidth={2.5} fill="url(#regsGrad)" dot={false} activeDot={{ r: 4, fill: "#B8860B" }} animationDuration={1500} animationBegin={100} />
            </AreaChart>
          </ResponsiveContainer>
          </div>
        ) : null}
      </div>
    </div>
  );
}
