"use client";

import React from "react";
import {
  Card,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { MessageSquare, Shield, Logs } from "lucide-react";
import { Button } from "@/Components/UI/Button";
import Link from "next/link";
import { motion } from "framer-motion";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { useUserStore } from "@/lib/stores/userStore";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

const AdminPage = () => {
  const { role } = useUserStore();
  const router = useRouter();

  // Redirect non-admin users
  useEffect(() => {
    if (role && role !== "admin") {
      router.push("/dashboard");
    }
  }, [role, router]);

  const adminTools = [
    {
      icon: <Shield className="h-10 w-10 text-army-copper" />,
      title: "मंथन Admin",
      description: "Military Bots Admin Panel.",
      features: [
        "Mil bot",
        "Choose category to query",
        "Check history",
        "Law, Finance, Strategy",
      ],
      path: "/sop-admin",
      color: "army-card border-army-copper/30",
    },
    {
      icon: <MessageSquare className="h-10 w-10 text-army-olive" />,
      title: "Chat Admin",
      description: "Upload documents for chat administration.",
      features: [
        "Upload PDF documents",
        "Admin only access",
        "Bulk file upload",
        "Document management",
      ],
      path: "/chat-admin",
      color: "army-card border-army-olive/30",
    },
    {
      icon: <MessageSquare className="h-10 w-10 text-army-olive" />,
      title: "Messages Admin",
      description: "Manage the new updates or information for the users.",
      features: [
        "View existing messages",
        "Create new message entries",
        "Edit message text and metadata",
        "Delete obsolete messages",
      ],
      path: "/messages-admin",
      color: "army-card border-army-olive/30",
    },
      {
      icon: <MessageSquare className="h-10 w-10 text-army-olive" />,
      title: "Feedback data",
      description: "Upload documents for chat administration.",
      features: [
        "Check the feedback",
        "Give access to the user's perspective",
        "Export the results to CSV",
        "Filter services as you like",
      ],
      path: "/feedback",
      color: "army-card border-army-olive/30",
    },
    {
      icon: <Logs className="h-10 w-10 text-army-olive" />,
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
      color: "army-card border-army-tan/30",
    },
  ];

  if (role !== "admin") {
    return null;
  }

  return (
    <DashboardLayout
      title="ADMIN PANEL"
      description="Administrative tools for system management and monitoring."
    >
      <div className="space-y-6">
        <div className="flex items-center gap-3">
          <h3 className="text-lg font-bold text-army-olive dark:text-black">
            Admin Tools
          </h3>
          <span className="text-sm font-semibold text-army-olive dark:text-black bg-army-olive/10 dark:bg-army-olive/40 px-2.5 py-1 rounded-md">
            {adminTools.length} tools
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {adminTools.map((tool, index) => (
            <motion.div
              key={index}
              initial={{ opacity: 0, y: 20, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ delay: index * 0.1, duration: 0.4 }}
              whileHover={{ y: -5, scale: 1.02 }}
              className="h-full"
            >
              <Card
                className={`group ${tool.color} border-2 hover:shadow-xl transition-all duration-300 overflow-hidden h-full relative min-h-[280px] flex flex-col bg-gradient-to-br from-army-olive/5 to-army-olive/10 dark:from-army-forest/40 dark:to-army-forest/60`}
              >
                <div className="absolute top-0 left-0 w-full h-1 rank-stripes opacity-60 z-10" />

                <CardHeader className="relative z-20 p-4 space-y-3">
                  <motion.div
                    className="relative flex items-start gap-3"
                    whileHover={{ scale: 1.01 }}
                    transition={{ type: "spring", stiffness: 400 }}
                  >
                    <motion.div
                      className="relative flex-shrink-0 w-12 h-12 army-badge rounded-lg flex items-center justify-center shadow-lg border border-army-olive/30"
                      whileHover={{ scale: 1.15 }}
                    >
                      {React.cloneElement(tool.icon, {
                        className: "h-6 w-6 text-white drop-shadow-lg",
                      })}
                    </motion.div>

                    <div className="flex-1 min-w-0 space-y-1">
                      <CardTitle className="text-xl font-bold text-army-olive dark:text-black font-serif leading-tight">
                        {tool.title}
                      </CardTitle>
                      <motion.div
                        className="w-12 h-0.5 bg-gradient-to-r from-army-arcade-yellow to-army-gold rounded-full shadow-sm"
                        initial={{ width: 0, opacity: 0 }}
                        animate={{ width: 48, opacity: 1 }}
                        transition={{
                          delay: 0.3 + index * 0.1,
                          duration: 0.6,
                        }}
                      />
                    </div>
                  </motion.div>

                  <CardDescription className="relative text-sm text-army-olive/80 dark:text-black/80 leading-snug font-medium">
                    {tool.description}
                  </CardDescription>

                  {tool.features && (
                    <div className="relative space-y-2 bg-army-olive/10 dark:bg-army-olive/20 text-army-olive dark:text-black font-medium text-sm rounded-lg w-max px-3 py-2">
                      <h4 className="text-xs font-bold text-army-olive/70 dark:text-black/70 uppercase tracking-wider">
                        Key Features
                      </h4>
                      <div className="grid grid-cols-1 gap-y-1.5">
                        {tool.features
                          .slice(0, 4)
                          .map((feature: string, idx: number) => (
                            <motion.div
                              key={idx}
                              className="flex items-center gap-2 group"
                              initial={{ opacity: 0, x: -5 }}
                              animate={{ opacity: 1, x: 0 }}
                              transition={{ delay: 0.1 * idx }}
                            >
                              <div className="w-1 h-1 bg-gradient-to-r from-army-arcade-yellow to-army-gold rounded-full flex-shrink-0 group-hover:scale-150 transition-transform" />
                              <span className="text-xs text-army-olive/80 dark:text-black/80 font-medium truncate whitespace-nowrap">
                                {feature}
                              </span>
                            </motion.div>
                          ))}
                      </div>
                    </div>
                  )}
                </CardHeader>

                <CardFooter className="relative z-20 p-4 pt-0 mt-auto">
                  <motion.div
                    className="w-full relative"
                    whileHover={{ scale: 1.01 }}
                    whileTap={{ scale: 0.99 }}
                    transition={{ type: "spring", stiffness: 400 }}
                  >
                    <Button
                      asChild
                      className="w-full h-10 bg-army-olive hover:bg-army-olive/90 text-white font-medium text-sm shadow-sm hover:shadow-md transition-all duration-200 rounded-lg"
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
                </CardFooter>
              </Card>
            </motion.div>
          ))}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default AdminPage;
