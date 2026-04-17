"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import axios from "axios";
import { BarChart, Bar, CartesianGrid, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";

import { useIsVisible } from "@/Hooks/useIsVisible";
import { getPersonalAnalytics } from "@/lib/constants";

const SERVICE_DISPLAY_NAMES: Record<string, string> = {
  soc_simple: "SOC",
  doc_generator: "SOC for Procurement",
};

const getServiceDisplayName = (service: string) => {
  return SERVICE_DISPLAY_NAMES[service] ?? service;
};

export function PersonalWidget() {
  interface ServiceData {
  service: string;
  requests: number;
}

interface PersonalData {
  services_pie: ServiceData[];
  total_active_seconds: number;
}

const [data, setData] = useState<PersonalData>({
    services_pie: [],
    total_active_seconds: 0
  });
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 }, false);
  const dataFetched = useRef(false);
  const [animateChart, setAnimateChart] = useState(false);

  const colors = ["#2D4A1F", "#5D7A2E", "#8B9D5E", "#B8860B", "#DAA520", "#C4A35A", "#4B7B8C", "#6B9FAB", "#2C5364"];

  const fetchPersonal = useCallback(async () => {
    setLoading(true);
    try {
      const res = await axios.get(getPersonalAnalytics, { withCredentials: true });
      const raw: ServiceData[] = res.data.services_pie || [];
      raw.sort((a, b) => b.requests - a.requests);
      const mappedRaw = raw.map((item) => ({
        ...item,
        service: getServiceDisplayName(item.service),
      }));
      setData({ services_pie: mappedRaw, total_active_seconds: res.data.total_active_seconds || 0 });
      dataFetched.current = true;
    } catch (err) {
      console.error("Failed to fetch personal stats", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isVisible) {
      if (!dataFetched.current) fetchPersonal();
      setAnimateChart(true);
    } else {
      setAnimateChart(false);
    }
  }, [isVisible, fetchPersonal]);

  const formatUptime = (totalSeconds: number) => {
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    if (hours > 0) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
  };

  const totalQueries = data.services_pie.reduce((sum, s) => sum + s.requests, 0);

  // Smart Y-axis scaling
  const yAxisDomain = (() => {
    if (data.services_pie.length === 0) return [0, 10] as [number, number];
    const values = data.services_pie.map(d => d.requests || 0);
    const maxValue = Math.max(...values);
    
    if (maxValue === 0) return [0, 10] as [number, number];
    
    // For better visualization, set a minimum range
    const minRange = Math.max(maxValue * 0.1, 2);
    const topValue = Math.ceil((maxValue + minRange) / 5) * 5;
    
    return [0, topValue] as [number, number];
  })();

  // Custom tick component for X-axis with truncated names and tooltip
  const CustomXAxisTick = (props: { x?: number; y?: number; payload?: { value?: string } }) => {
    const { x = 0, y = 0, payload } = props;
    const text = payload?.value || '';
    const maxLength = 12;
    const displayText = text.length > maxLength ? text.substring(0, maxLength) + '...' : text;
    
    return (
      <g transform={`translate(${x},${y})`}>
        <title>{text}</title>
        <text
          x={0}
          y={0}
          dy={10}
          textAnchor="middle"
          fill="#2D4A1F"
          fontSize={9}
          fontWeight={600}
        >
          {displayText}
        </text>
      </g>
    );
  };

  interface TooltipPayload {
    payload: ServiceData;
  }

  interface TooltipProps {
    active?: boolean;
    payload?: TooltipPayload[];
  }

  const CustomTooltip = ({ active, payload }: TooltipProps) => {
    if (active && payload && payload.length) {
      const row = payload[0].payload;
      return (
        <div className="bg-white border border-gray-100 shadow-lg rounded-lg px-3 py-2 text-xs min-w-[130px]">
          <p className="font-bold text-army-forest mb-1">{row.service}</p>
          <p className="text-gray-600">{row.requests.toLocaleString()} queries</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div ref={ref} className="w-full min-h-[400px] p-6 rounded-2xl shadow-lg border border-[#B8860B]/30 bg-white/95 backdrop-blur-md">
      <div className="mb-5">
        <h3 className="text-lg font-bold text-army-forest tracking-widest uppercase">My Personal Usage</h3>
        <p className="text-xs text-army-steel mt-0.5">Your activity footprint across the platform</p>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-64 text-army-steel animate-pulse text-sm">Analysing your activity...</div>
      ) : (
        <div className={data.services_pie.length > 2 ? 'grid grid-cols-1 md:grid-cols-4 gap-6' : 'grid grid-cols-1 md:grid-cols-2 gap-6'}>
          {/* Left: Total Time + Total Queries stat cards - takes 1/4 when services > 2, else 1/2 */}
          <div className={data.services_pie.length > 2 ? 'flex flex-col gap-4 md:col-span-1' : 'flex flex-col gap-4'}>
            <div className="bg-gradient-to-br from-army-forest/5 to-army-forest/10 rounded-xl p-5 border border-army-forest/10 text-center">
              <div className="text-xs text-army-steel font-semibold uppercase tracking-widest mb-1">Total Time Logged In</div>
              <div className="text-3xl font-black text-army-forest mt-1">{formatUptime(data.total_active_seconds)}</div>
            </div>
            <div className="bg-gradient-to-br from-[#B8860B]/5 to-[#B8860B]/10 rounded-xl p-5 border border-[#B8860B]/10 text-center">
              <div className="text-xs text-army-steel font-semibold uppercase tracking-widest mb-1">Total Queries Sent</div>
              <div className="text-3xl font-black text-[#B8860B]">
                {totalQueries.toLocaleString()}
              </div>
            </div>
          </div>

          {/* Right: Bar chart of queries by service - takes 3/4 when services > 2, else 1/2 */}
          <div className={data.services_pie.length > 2 ? 'flex flex-col md:col-span-3' : 'flex flex-col'}>
            <div className="text-xs text-army-steel font-semibold uppercase tracking-widest mb-3">Query Distribution</div>
            {data.services_pie.length === 0 ? (
              <div className="flex items-center justify-center h-full text-sm italic text-gray-400">No queries sent yet.</div>
            ) : animateChart ? (
              <div className="w-full h-[260px] animate-chart-enter">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={data.services_pie}
                  margin={{ top: 5, right: 10, left: -20, bottom: 60 }}
                  barSize={24}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#eee" />
                  <XAxis
                    dataKey="service"
                    tick={<CustomXAxisTick />}
                    axisLine={false}
                    tickLine={false}
                    interval={0}
                    height={40}
                  />
                  <YAxis
                    type="number"
                    tick={{ fill: '#94a3b8', fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                    domain={yAxisDomain}
                    tickFormatter={(value: number) => {
                      if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
                      if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
                      return value.toString();
                    }}
                  />
                  <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(45, 74, 31, 0.05)' }} />
                  <Bar dataKey="requests" radius={[6, 6, 0, 0]} animationDuration={1500}>
                    {data.services_pie.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={colors[index % colors.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
