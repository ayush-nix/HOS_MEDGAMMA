"use client";

import React from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { MessageSquare, Shield, Logs, Bot, Wrench, AlertTriangle, CheckCircle2, LayoutGrid } from "lucide-react";
import { Button } from "@/Components/UI/Button";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { useUserStore } from "@/lib/stores/userStore";
import { useRouter } from "next/navigation";
import { useEffect, useState, useCallback } from "react";
import axios from "axios";
import { maintenanceStatus, maintenanceConfigure } from "@/lib/constants";

const AdminPage = () => {
  const { role } = useUserStore();
  const router = useRouter();

  // ── Maintenance Mode State ─────────────────────────────────────────────────
  const [maintenanceEnabled, setMaintenanceEnabled] = useState(false);
  const [maintenanceMessage, setMaintenanceMessage] = useState(
    "We are currently performing scheduled maintenance. Please check back shortly."
  );
  const [maintenanceUpdatedBy, setMaintenanceUpdatedBy] = useState<string | null>(null);
  const [maintenanceUpdatedAt, setMaintenanceUpdatedAt] = useState<string | null>(null);
  const [maintenanceLoading, setMaintenanceLoading] = useState(true);
  const [maintenanceSaving, setMaintenanceSaving] = useState(false);
  const [confirmVisible, setConfirmVisible] = useState(false);
  const [maintenanceError, setMaintenanceError] = useState<string | null>(null);

  const fetchMaintenanceStatus = useCallback(async () => {
    try {
      const res = await axios.get(maintenanceStatus, { withCredentials: true });
      setMaintenanceEnabled(res.data.maintenance_mode ?? false);
      setMaintenanceMessage(
        res.data.message ||
          "We are currently performing scheduled maintenance. Please check back shortly."
      );
      setMaintenanceUpdatedBy(res.data.updated_by ?? null);
      setMaintenanceUpdatedAt(res.data.updated_at ?? null);
    } catch {
      // Keep previous state on error
    } finally {
      setMaintenanceLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMaintenanceStatus();
  }, [fetchMaintenanceStatus]);

  const applyMaintenanceChange = async (enable: boolean) => {
    setMaintenanceSaving(true);
    setMaintenanceError(null);
    setConfirmVisible(false);
    try {
      const res = await axios.post(
        maintenanceConfigure,
        { maintenance_mode: enable, message: maintenanceMessage },
        { withCredentials: true }
      );
      setMaintenanceEnabled(res.data.maintenance_mode);
      setMaintenanceUpdatedBy(res.data.updated_by ?? null);
      setMaintenanceUpdatedAt(res.data.updated_at ?? null);
    } catch (err: unknown) {
      const message =
        axios.isAxiosError(err) && err.response?.data?.detail
          ? err.response.data.detail
          : "Failed to update maintenance mode. Please try again.";
      setMaintenanceError(message);
    } finally {
      setMaintenanceSaving(false);
    }
  };
  // ──────────────────────────────────────────────────────────────────────────

  // Redirect non-admin users
  useEffect(() => {
    if (role && role !== "admin") {
      router.push("/dashboard");
    }
  }, [role, router]);

  const adminTools = [
    {
      icon: <Shield className="h-5 w-5" />,
      title: "मंथन Admin",
      description: "Military Bots Admin Panel.",
      features: [
        "Mil bot",
        "Choose category to query",
        "Check history",
        "Law, Finance, Strategy",
      ],
      path: "/sop-admin",
    },
    {
      icon: <MessageSquare className="h-5 w-5" />,
      title: "Chat Admin",
      description: "Upload documents for chat administration.",
      features: [
        "Upload PDF documents",
        "Admin only access",
        "Bulk file upload",
        "Document management",
      ],
      path: "/chat-admin",
    },
    {
      icon: <MessageSquare className="h-5 w-5" />,
      title: "Messages Admin",
      description: "Manage the new updates or information for the users.",
      features: [
        "View existing messages",
        "Create new message entries",
        "Edit message text and metadata",
        "Delete obsolete messages",
      ],
      path: "/messages-admin",
    },
    {
      icon: <MessageSquare className="h-5 w-5" />,
      title: "Feedback data",
      description: "Upload documents for chat administration.",
      features: [
        "Check the feedback",
        "Give access to the user's perspective",
        "Export the results to CSV",
        "Filter services as you like",
      ],
      path: "/feedback",
    },
    {
      icon: <Logs className="h-5 w-5" />,
      title: "Logs",
      description:
        "Monitor all services and users with filtering, export, and real-time insights.",
      features: [
        "Track usage and activity by user and service",
        "Filter logs by date, service, or user",
        "Download filtered logs as CSV",
        "View the logs of the users",
      ],
      path: "/logs",
    },
    {
      icon: <Bot className="h-5 w-5" />,
      title: "AIaaS Admin",
      description: "Review and approve AI as a Service requests from users.",
      features: [
        "View all AIaaS requests",
        "Approve with feature selection",
        "Reject with admin notes",
        "Filter by status",
      ],
      path: "/aiaas-admin",
    },
    {
      icon: <LayoutGrid className="h-5 w-5" />,
      title: "Analytics Dashboard",
      description: "System-wide analytics, service usage and user growth.",
      features: [
        "Service Popularity",
        "User Growth Trends",
        "Website Hits",
        "Personal and User Usage",
      ],
      path: "/system-analytics",
    },
  ];

  const formattedMaintenanceTime = maintenanceUpdatedAt
    ? new Date(maintenanceUpdatedAt).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        dateStyle: "medium",
        timeStyle: "short",
      })
    : null;

  if (role !== "admin") {
    return null;
  }

  return (
    <DashboardLayout
      title="ADMIN PANEL"
      description="Administrative tools for system management and monitoring."
    >
      <div className="space-y-8">

        {/* ── Maintenance Mode Control ──────────────────────────────────────── */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
        >
          <div
            className={`rounded-2xl border p-6 transition-colors duration-300 shadow-sm ${
              maintenanceEnabled
                ? "border-red-500/40 bg-red-500/5"
                : "border-border bg-card"
            }`}
          >
            {/* Header row */}
            <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
              <div className="flex items-center gap-3">
                <div
                  className={`h-10 w-10 rounded-xl flex items-center justify-center ${
                    maintenanceEnabled
                      ? "bg-red-500 text-white"
                      : "bg-army-olive/10 text-army-olive"
                  }`}
                >
                  <Wrench className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-foreground leading-tight">
                    Maintenance Mode
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    Blocks all regular users from accessing the application
                  </p>
                </div>
              </div>

              {/* Status badge */}
              {!maintenanceLoading && (
                <motion.span
                  key={String(maintenanceEnabled)}
                  initial={{ scale: 0.9, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  className={`flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-full border ${
                    maintenanceEnabled
                      ? "bg-red-500/10 text-red-500 border-red-500/30"
                      : "bg-emerald-500/10 text-emerald-600 border-emerald-500/30"
                  }`}
                >
                  {maintenanceEnabled ? (
                    <AlertTriangle className="h-3.5 w-3.5" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  )}
                  {maintenanceEnabled ? "ACTIVE" : "INACTIVE"}
                </motion.span>
              )}
            </div>

            {/* Message textarea */}
            <div className="mb-4">
              <label className="block text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">
                Message shown to users
              </label>
              <textarea
                rows={2}
                value={maintenanceMessage}
                onChange={(e) => setMaintenanceMessage(e.target.value)}
                disabled={maintenanceSaving}
                placeholder="Enter the message users will see on the maintenance page…"
                className="w-full rounded-xl border border-input bg-background text-sm px-3 py-2.5 resize-none focus:outline-none focus:ring-2 focus:ring-army-olive/30 disabled:opacity-60 placeholder:text-muted-foreground/70"
              />
            </div>

            {/* Meta info */}
            {(maintenanceUpdatedBy || formattedMaintenanceTime) && (
              <div className="flex flex-wrap gap-x-4 gap-y-0.5 mb-4 text-xs text-muted-foreground">
                {maintenanceUpdatedBy && (
                  <span>
                    Last updated by{" "}
                    <span className="font-semibold text-foreground">
                      {maintenanceUpdatedBy}
                    </span>
                  </span>
                )}
                {formattedMaintenanceTime && (
                  <span>{formattedMaintenanceTime} IST</span>
                )}
              </div>
            )}

            {/* Error */}
            <AnimatePresence>
              {maintenanceError && (
                <motion.p
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="text-xs text-red-500 mb-3"
                >
                  {maintenanceError}
                </motion.p>
              )}
            </AnimatePresence>

            {/* Confirm prompt or toggle button */}
            <AnimatePresence mode="wait">
              {confirmVisible ? (
                <motion.div
                  key="confirm"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  className={`rounded-xl border p-3 flex flex-col sm:flex-row items-start sm:items-center gap-3 ${
                    maintenanceEnabled
                      ? "border-emerald-500/30 bg-emerald-500/5"
                      : "border-red-500/30 bg-red-500/5"
                  }`}
                >
                  <p className="text-sm font-medium text-foreground flex-1">
                    {maintenanceEnabled
                      ? "Disable maintenance mode? All users will regain access immediately."
                      : "Enable maintenance mode? All regular users will be blocked immediately."}
                  </p>
                  <div className="flex gap-2 shrink-0">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setConfirmVisible(false)}
                      className="text-xs h-8"
                    >
                      Cancel
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => applyMaintenanceChange(!maintenanceEnabled)}
                      className={`text-xs h-8 text-white ${
                        maintenanceEnabled
                          ? "bg-emerald-600 hover:bg-emerald-700"
                          : "bg-red-600 hover:bg-red-700"
                      }`}
                    >
                      Confirm
                    </Button>
                  </div>
                </motion.div>
              ) : (
                <motion.div
                  key="toggle"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                >
                  <Button
                    onClick={() => setConfirmVisible(true)}
                    disabled={maintenanceSaving || maintenanceLoading}
                    className={`h-9 text-sm font-semibold text-white transition-colors ${
                      maintenanceEnabled
                        ? "bg-emerald-600 hover:bg-emerald-700"
                        : "bg-red-600 hover:bg-red-700"
                    }`}
                  >
                    {maintenanceSaving
                      ? "Saving…"
                      : maintenanceEnabled
                      ? "Disable Maintenance Mode"
                      : "Enable Maintenance Mode"}
                  </Button>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </motion.div>
        {/* ─────────────────────────────────────────────────────────────────── */}

        <div className="flex items-center gap-3">
          <h3 className="text-xl font-semibold text-foreground">
            Admin Tools
          </h3>
          <span className="text-xs font-medium text-muted-foreground bg-muted px-2.5 py-1 rounded-full">
            {adminTools.length} tools
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {adminTools.map((tool, index) => (
            <motion.div
              key={tool.path}
              initial={{ opacity: 0, y: 20, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ delay: index * 0.1, duration: 0.4 }}
              whileHover={{ y: -4 }}
              className="h-full"
            >
              <Card
                className="group border bg-card hover:shadow-md transition-all duration-200 overflow-hidden h-full min-h-[260px] flex flex-col rounded-2xl"
              >
                <CardHeader className="p-5 pb-4 space-y-3">
                  <div className="flex items-start gap-3">
                    <div className="flex-shrink-0 h-10 w-10 rounded-lg bg-army-olive/10 text-army-olive flex items-center justify-center">
                      {React.cloneElement(tool.icon, {
                        className: "h-5 w-5",
                      })}
                    </div>

                    <div className="flex-1 min-w-0 space-y-1">
                      <CardTitle className="text-lg font-semibold text-foreground leading-tight">
                        {tool.title}
                      </CardTitle>
                    </div>
                  </div>

                  <CardDescription className="text-sm text-muted-foreground leading-snug">
                    {tool.description}
                  </CardDescription>
                </CardHeader>

                <CardContent className="px-5 pb-5 pt-0 mt-auto space-y-4">
                  <div className="space-y-2">
                    {tool.features.slice(0, 3).map((feature: string) => (
                      <div key={feature} className="text-xs text-muted-foreground flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-army-olive/60" />
                        <span className="truncate">{feature}</span>
                      </div>
                    ))}
                  </div>
                  <motion.div className="w-full" whileTap={{ scale: 0.99 }}>
                    <Button
                      asChild
                      className="w-full h-10 bg-army-olive hover:bg-army-olive/90 text-white font-medium text-sm rounded-lg"
                    >
                      <Link
                        href={tool.path}
                        className="flex items-center justify-center gap-2 group"
                      >
                        <span>Launch</span>
                        <motion.div
                          className="flex items-center"
                          initial={{ x: 0 }}
                          whileHover={{ x: 3 }}
                          transition={{
                            type: "spring",
                            stiffness: 500,
                          }}
                        >
                          <svg
                            xmlns="http://www.w3.org/2000/svg"
                            width="16"
                            height="16"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="2.5"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          >
                            <path d="M5 12h14" />
                            <path d="m12 5 7 7-7 7" />
                          </svg>
                        </motion.div>
                      </Link>
                    </Button>
                  </motion.div>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default AdminPage;
