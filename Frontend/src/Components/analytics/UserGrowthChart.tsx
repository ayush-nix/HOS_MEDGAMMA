"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import axios from "axios";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useIsVisible } from "@/Hooks/useIsVisible";
import { getUserGrowthTrend } from "@/lib/constants";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function UserGrowthChart() {
  const [filter, setFilter] = useState("current_week");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  interface UserGrowthData {
    date: string;
    cumulative: number;
  }

  const [data, setData] = useState<UserGrowthData[]>([]);
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 }, false);
  const lastFetchedKey = useRef<string | null>(null);
  const [animateChart, setAnimateChart] = useState(false);

  const fetchGrowth = useCallback(async () => {
    setLoading(true);
    try {
      if (filter === "custom" && (!startDate || !endDate)) { setLoading(false); return; }
      let url = `${getUserGrowthTrend}?filter=${filter}`;
      if (filter === "custom") url += `&start_date=${startDate}&end_date=${endDate}`;
      const res = await axios.get(url, { withCredentials: true });
      setData(res.data.data || []);
    } catch (err) {
      console.error("Failed to fetch user growth", err);
    } finally {
      setLoading(false);
    }
  }, [filter, startDate, endDate]);

  useEffect(() => {
    if (isVisible) {
      const currentKey = `${filter}|${startDate}|${endDate}`;
      if (lastFetchedKey.current !== currentKey) {
        lastFetchedKey.current = currentKey;
        fetchGrowth();
      }
      setAnimateChart(true);
    } else {
      setAnimateChart(false);
    }
  }, [filter, startDate, endDate, isVisible, fetchGrowth]);

  const isWeekFilter = filter === "current_week" || filter === "last_week";

  const daysBetween = (() => {
    if (data.length < 2) return 0;
    const first = new Date(data[0].date + "T00:00:00");
    const last = new Date(data[data.length - 1].date + "T00:00:00");
    return Math.round((last.getTime() - first.getTime()) / 86400000);
  })();

  const isLongRange = (!isWeekFilter) && daysBetween > 10;

  // Smart Y-axis scaling
  const yAxisDomain = (() => {
    if (data.length === 0) return [0, 100] as [number, number];
    const values = data.map(d => d.cumulative || 0);
    const maxValue = Math.max(...values);
    
    if (maxValue === 0) return [0, 100] as [number, number];
    
    // For better visualization, set a minimum range
    const minRange = Math.max(maxValue * 0.1, 10);
    const topValue = Math.ceil((maxValue + minRange) / 100) * 100;
    
    return [0, topValue] as [number, number];
  })();

  interface XTickProps {
    x?: number;
    y?: number;
    payload?: { value?: string };
    index?: number;
  }

  const CustomXTick = ({ x = 0, y = 0, payload, index = 0 }: XTickProps) => {
    const dateStr = payload?.value || '';
    if (!dateStr) return null;
    const d = new Date(dateStr + "T00:00:00");
    const total = data.length;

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
    if (!l || typeof l !== 'string') return "";
    const d = new Date(l + "T00:00:00");
    return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  };

  return (
    <div ref={ref} className="w-full h-full min-h-[350px] p-6 rounded-2xl shadow-lg flex flex-col relative overflow-hidden border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="mb-4 flex justify-between items-start">
        <div>
          <h3 className="text-xl font-bold text-army-forest tracking-wider uppercase">User Growth Trend</h3>
          <p className="text-sm text-army-steel">Total cumulative registrations</p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="text-xs p-1.5 border border-army-olive/30 rounded-lg bg-white text-army-forest font-semibold focus:outline-none focus:ring-2 focus:ring-army-olive/30"
          >
            <option value="current_week">Current Week</option>
            <option value="last_week">Last Week</option>
            <option value="current_month">Current Month</option>
            <option value="last_month">Last Month</option>
            <option value="custom">Custom Range</option>
          </select>
          {filter === "custom" && (
            <div className="flex gap-1">
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="text-xs border border-army-olive/30 p-1 rounded text-army-forest focus:outline-none" />
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="text-xs border border-army-olive/30 p-1 rounded text-army-forest focus:outline-none" />
            </div>
          )}
        </div>
      </div>

      <div className="flex-1 w-full mt-2">
        {loading ? (
          <div className="flex items-center justify-center h-full text-army-steel animate-pulse">Loading growth data...</div>
        ) : data.length === 0 ? (
          <div className="flex items-center justify-center h-full text-army-steel">No user growth data available.</div>
        ) : animateChart ? (
          <div className="w-full h-[240px] animate-chart-enter">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={data}
              margin={{ top: 10, right: 10, left: -20, bottom: isWeekFilter ? 20 : 0 }}
            >
              <defs>
                <linearGradient id="colorCumulative" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#5D7A2E" stopOpacity={0.6} />
                  <stop offset="95%" stopColor="#5D7A2E" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis 
                dataKey="date" 
                tick={<CustomXTick />}
                axisLine={false}
                tickLine={false}
                height={isWeekFilter ? 40 : 20}
              />
              <YAxis 
                tick={{ fill: "#64748b", fontSize: 10, fontWeight: 500 }}
                axisLine={false}
                tickLine={false}
                allowDecimals={false}
                domain={yAxisDomain}
                tickFormatter={(value) => {
                  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
                  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
                  return value.toString();
                }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#ffffff",
                  borderColor: "#e2e8f0",
                  borderRadius: "12px",
                  color: "#1e293b",
                  boxShadow: "0 10px 15px -3px rgba(0, 0, 0, 0.1)",
                  fontSize: "12px"
                }}
                labelFormatter={tooltipLabelFormatter}
                itemStyle={{ color: "#2D4A1F", fontWeight: 600 }}
              />
              <Area
                type="monotone"
                dataKey="cumulative"
                name="Total Users"
                stroke="#5D7A2E"
                strokeWidth={3}
                fillOpacity={1}
                fill="url(#colorCumulative)"
                animationDuration={1500}
                animationBegin={100}
              />
            </AreaChart>
          </ResponsiveContainer>
          </div>
        ) : null}
      </div>
    </div>
  );
}
