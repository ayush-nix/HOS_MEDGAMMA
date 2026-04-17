"use client";

import { useEffect, useState } from "react";
import axios from "axios";
import { UserGrowthChart } from "@/Components/analytics/UserGrowthChart";
// import { LatestFeedbackList } from "@/Components/analytics/LatestFeedbackList";
import { SummaryCards } from "@/Components/analytics/SummaryCards";
import { HitsWidget } from "@/Components/analytics/HitsWidget";
import { RegistrationsWidget } from "@/Components/analytics/RegistrationsWidget";
import { TopActiveUsersWidget } from "@/Components/analytics/TopActiveUsersWidget";
import { ServicesWidget } from "@/Components/analytics/ServicesWidget";
import { ActiveUsersWidget } from "@/Components/analytics/ActiveUsersWidget";
import { PersonalWidget } from "@/Components/analytics/PersonalWidget";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import ProcessingOverlay from "@/Components/UI/ProcessingOverlay";
import { toast } from "@/Hooks/useToast";
import { getAnalyticsDashboard, getTotalActiveUsers } from "@/lib/constants";

// We can import the base API URL if configured, but relative paths work seamlessly through the Next.js proxy/Nginx.

export default function AnalyticsDashboardPage() {
  const [data, setData] = useState({
    // userGrowth: [],
    // servicePopularity: [],
    totalQueries: 0,
    // inferenceSpeed: [],
    // latestFeedback: [],
    // topUsers: [],
    // uptimeStats: [],
    totalUsers: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let isMounted = true;
    
    const fetchAnalytics = async () => {
      try {
        setLoading(true);
        // Fetch custom dashboard aggregations
        const [analyticsRes, totalRes] = await Promise.all([
          axios.get(getAnalyticsDashboard, { withCredentials: true }),
          axios.get(getTotalActiveUsers, { withCredentials: true })
        ]);

        if (isMounted) {
          const totalUsersValue =
            typeof totalRes.data === "number"
              ? totalRes.data
              : (totalRes.data?.count ?? totalRes.data?.total ?? 0);

          setData({
            // userGrowth: analyticsRes.data.user_growth || [],
            // servicePopularity: analyticsRes.data.service_popularity || [],
            totalQueries: analyticsRes.data.total_queries || 0,
            // inferenceSpeed: analyticsRes.data.inference_speed || [],
            // latestFeedback: analyticsRes.data.latest_feedback || [],
            // topUsers: analyticsRes.data.top_users || [],
            // uptimeStats: analyticsRes.data.uptime_stats || [],
            totalUsers: Number(totalUsersValue) || 0,
          });
        }
      } catch (_err) {
        if (isMounted) {
          console.error("Analytics fetch error:", _err);
          toast({ 
            title: "Failed to load Analytics Data", 
            description: "Could not establish connection to the analytics engine.",
            variant: "destructive" 
          });
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };
    
    fetchAnalytics();
    
    return () => { isMounted = false; };
  }, []);

  return (
    <DashboardLayout
      title="SYSTEM ANALYTICS"
      description="Real-time performance metrics, AI service utilization, and user growth activity."
    >
      <ProcessingOverlay isVisible={loading} title="Loading Analytics" description="Extracting live database metrics..." />
      
      <div className={`space-y-6 transition-opacity duration-500 ${loading ? 'opacity-0' : 'opacity-100'}`}>
        {/* KPI Cards */}
        <SummaryCards totalUsers={data.totalUsers} totalQueries={data.totalQueries} />

        {/* Dynamic Interactive Widgets */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <HitsWidget />
          <RegistrationsWidget />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <ServicesWidget />
          <ActiveUsersWidget />
        </div>

        <div className="grid grid-cols-1 gap-6">
          <PersonalWidget />
        </div>

        {/* Legacy Legacy Retained Sections */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <UserGrowthChart />
          <TopActiveUsersWidget />
        </div>

        {/* <div className="grid grid-cols-1 pb-10">
          <LatestFeedbackList data={data.latestFeedback} />
        </div> */}
      </div>
    </DashboardLayout>
  );
}
