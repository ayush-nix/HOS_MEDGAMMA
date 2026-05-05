"use client";
"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import axios from "axios";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { useIsVisible } from "@/Hooks/useIsVisible";
import { getTopActiveUsers } from "@/lib/constants";

interface TopUserData {
  user_id: string;
  value: number;
  display_value: string;
  metric: "time" | "queries";
}

export function TopActiveUsersWidget() {
  const [filter, setFilter] = useState("today");
  const [sortBy, setSortBy] = useState<"queries" | "time">("queries");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [viewMode, setViewMode] = useState<"numerical" | "graphical">("numerical");
  const [data, setData] = useState<TopUserData[]>([]);
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 }, false);
  const lastFetchedKey = useRef<string | null>(null);
  const [animateChart, setAnimateChart] = useState(false);

  const colors = ["#2D4A1F", "#5D7A2E", "#8B9D5E", "#B8860B", "#DAA520"];

  const fetchTopUsers = useCallback(async () => {
    setLoading(true);
    try {
      if (filter === "custom" && (!startDate || !endDate)) { setLoading(false); return; }
      let url = `${getTopActiveUsers}?filter=${filter}&sort_by=${sortBy}`;
      if (filter === "custom") url += `&start_date=${startDate}&end_date=${endDate}`;
      const res = await axios.get(url, { withCredentials: true });
      setData(res.data.data || []);
    } catch (err) {
      console.error("Failed to fetch top active users", err);
    } finally {
      setLoading(false);
    }
  }, [filter, sortBy, startDate, endDate]);

  useEffect(() => {
    if (isVisible) {
      const currentKey = `${filter}|${sortBy}|${startDate}|${endDate}`;
      if (lastFetchedKey.current !== currentKey) {
        lastFetchedKey.current = currentKey;
        fetchTopUsers();
      }
      setAnimateChart(true);
    } else {
      setAnimateChart(false);
    }
  }, [filter, sortBy, startDate, endDate, isVisible, fetchTopUsers]);

  interface TooltipProps {
    active?: boolean;
    payload?: Array<{ payload: TopUserData }>;
  }

  const CustomTooltip = ({ active, payload }: TooltipProps) => {
    if (active && payload && payload.length) {
      const row = payload[0].payload;
      return (
        <div className="bg-white border border-gray-100 shadow-lg rounded-lg px-3 py-2 text-xs">
          <p className="font-bold text-army-forest">{row.user_id}</p>
          <p className="text-gray-600">{row.display_value}</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div ref={ref} className="w-full min-h-[350px] p-6 rounded-2xl shadow-lg flex flex-col border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="flex justify-between items-start mb-5">
        <div>
          <h3 className="text-lg font-bold text-army-forest tracking-widest uppercase">Top Users</h3>
          <p className="text-xs text-army-steel mt-0.5">
            {sortBy === "queries" ? "Users with most queries" : "Users with highest session duration"}
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {/* Row 1: Queries/Time toggle + Filter */}
          <div className="flex items-center gap-2">
            <div className="flex rounded-lg overflow-hidden border border-army-olive/20 text-xs">
              <button onClick={() => setSortBy("queries")} className={`px-3 py-1.5 font-semibold transition-all ${sortBy === "queries" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}>QUERIES</button>
              <button onClick={() => setSortBy("time")} className={`px-3 py-1.5 font-semibold transition-all ${sortBy === "time" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}>TIME</button>
            </div>
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="text-xs p-1.5 border border-army-olive/30 rounded-lg bg-white text-army-forest font-semibold focus:outline-none focus:ring-2 focus:ring-army-olive/30"
            >
              <option value="today">Today</option>
              <option value="current_week">Current Week</option>
              <option value="last_week">Last Week</option>
              <option value="current_month">Current Month</option>
              <option value="last_month">Last Month</option>
              <option value="custom">Custom Range</option>
            </select>
          </div>
          {filter === "custom" && (
            <div className="flex gap-1">
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="text-xs border border-army-olive/30 p-1 rounded text-army-forest focus:outline-none" />
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="text-xs border border-army-olive/30 p-1 rounded text-army-forest focus:outline-none" />
            </div>
          )}
          {/* Row 3: Numerical/Graphical toggle */}
          <div className="flex rounded-lg overflow-hidden border border-army-olive/20 text-xs">
            <button onClick={() => setViewMode("numerical")} className={`px-3 py-1.5 font-semibold transition-all ${viewMode === "numerical" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}>NUMERICAL</button>
            <button onClick={() => setViewMode("graphical")} className={`px-3 py-1.5 font-semibold transition-all ${viewMode === "graphical" ? "bg-army-forest text-white" : "text-army-steel hover:bg-gray-50"}`}>GRAPHICAL</button>
          </div>
        </div>
      </div>

      <div className="flex-1 flex flex-col justify-center min-h-[220px]">
        {loading ? (
          <div className="text-center text-army-steel text-sm animate-pulse">Loading...</div>
        ) : data.length === 0 ? (
          <div className="text-center text-army-steel text-sm italic">No activity for this period.</div>
        ) : viewMode === "numerical" ? (
          <div className="overflow-auto max-h-[220px] pr-2 custom-scrollbar">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white/95 backdrop-blur-sm">
                <tr className="text-xs text-army-steel uppercase tracking-wider border-b border-gray-100">
                  <th className="pb-2 text-left font-semibold">User ID</th>
                  <th className="pb-2 text-right font-semibold">{sortBy === "queries" ? "Query Count" : "Active Hours"}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {data.slice(0, 5).map((row, idx) => (
                  <tr key={idx} className="hover:bg-gray-50/50 transition-colors">
                    <td className="py-2.5 flex items-center gap-2 min-w-0">
                      <span className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: colors[idx % colors.length] }} />
                      <span className="font-semibold text-army-forest truncate max-w-[200px]" title={row.user_id}>{row.user_id}</span>
                    </td>
                    <td className="py-2.5 text-right tabular-nums font-bold text-army-forest">{row.display_value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : animateChart ? (
          <div className="w-full h-[230px] animate-chart-enter">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data.slice(0, 5)}
              layout="vertical"
              margin={{ top: 5, right: 30, left: 10, bottom: 5 }}
              barSize={20}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" horizontal={false} />
              <XAxis type="number" hide />
              <YAxis
                type="category"
                dataKey="user_id"
                tick={{ fill: "#2D4A1F", fontSize: 10, fontWeight: 600 }}
                tickLine={false}
                axisLine={false}
                width={150}
                tickFormatter={(value) => value.length > 20 ? value.substring(0, 18) + '...' : value}
              />
              <Tooltip content={<CustomTooltip />} cursor={{ fill: "#f8fafc" }} />
              <Bar dataKey="value" radius={[0, 4, 4, 0]} animationDuration={1500}>
                {data.slice(0, 5).map((_, index) => (
                  <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          </div>
        ) : null}
      </div>
    </div>
  );
}
