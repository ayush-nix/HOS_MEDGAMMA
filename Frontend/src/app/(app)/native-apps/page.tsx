
'use client'
import React, { useState } from "react";
import { motion } from "framer-motion";
import {
  Card,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import Image from "next/image";
import {
  Download,
  Monitor,
  // Shield,
  FileText,
  MessageSquare,
  Mic,
  ChevronLeft,
  ChevronRight,
  Shield,
  Newspaper,
} from "lucide-react";
import { downloadApplication } from "@/lib/constants";
import axios from "axios";

const ImageBackground = ({ imageSrc }: { imageSrc: string }) => {
  return (
    <div className="absolute inset-0 overflow-hidden rounded-lg">
      <Image
        src={imageSrc}
        alt="App background"
        fill
        className="object-cover"
        loading="lazy"
        sizes="(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 33vw"
      />
      <div className="absolute inset-0 bg-black/40" />
    </div>
  );
};

const NativeAppsPage = () => {
  const [currentPage, setCurrentPage] = useState(0);
  const [isDownloading, setIsDownloading] = useState(false);
  const appsPerPage = 6;

  const windowsApps = [
    {
      id: 1,
      name: "Chitra AI",
      description:
        "Complete desktop application with LLM based image generations.",
      icon: <Shield className="w-8 h-8" />,
      version: "2.1.0",
      features: [
        "Image Generation",
        "Offline Mode",
        "Gives you the best images for your prompt",
        "Secure",
      ],
      imageSrc: "/Images/chitra-ai.png",
      color: "army-card border-army-olive/30",
      developerInfo: "Developed by AARIC, Assistance – Bangalore 6399",
    },
    {
      id: 2,
      name: "Document Query",
      description:
        "Specialized application for document analysis, and querying from the document.",
      icon: <FileText className="w-8 h-8" />,
      features: ["PDF Analysis", "Querying", "Chat", "Document Processing"],
      imageSrc: "/Images/doc-query.png",
      color: "army-card border-army-forest/30",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 3,
      name: "Psychological Assessment",
      description:
        "A tool to help you assess the psychological status of a colleague with help of AI.",
      icon: <MessageSquare className="w-8 h-8" />,
   
      features: [
        "AI Chat",
        "Admin Management",
        "Report Generation",
        "Psychological Bot",
      ],
      imageSrc: "/Images/psychological-assessment.png",
      color: "army-card border-army-copper/30",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 4,
      name: "Medical Assessment",
      description:
        "A tool to help you assess the medical status with help of AI.",
      icon: <Mic className="w-8 h-8" />,

      features: [
        "Medical Assessment",
        "Admin Management",
        "Report Generation",
        "Supports Hindi, English",
      ],
      imageSrc: "/Images/medical-assessment.png",
      color: "army-card border-army-gold/30",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 5,
      name: "News Aggregator",
      description:
        "News Aggregator helps you to stay updated with the latest news and events.",
      icon: <Newspaper className="w-8 h-8" />,
      features: ["News Aggregator", "Latest News", "Events", "Updates"],
      imageSrc: "/Images/virtual-clerk.png",
      color: "army-card border-army-burgundy/30",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    // {
    //   id: 7,
    //   name: "AI File Organiser",
    //   description:
    //     "An AI based tool that helps in file organising and tracking.",
    //   icon: <Mic className="w-8 h-8" />,
    //   version: "2.0.5",
    //   size: "112 MB",
    //   features: ["File Organising", "File Tracking", "Monitoring", "AI Based"],
    //   imageSrc: "/Images/ai-file-organiser.png",
    //   color: "army-card border-army-steel/30",
    // },
    // {
    //   id: 8,
    //   name: "X Face",
    //   description: "Facial recognition system.",
    //   icon: <Shield className="w-8 h-8" />,
    //   version: "2.1.0",
    //   size: "156 MB",
    //   features: [
    //     "AI recognition",
    //     "Offline Mode",
    //     "Image Processing",
    //     "Attendence System",
    //   ],
    //   imageSrc: "/Images/chitra-ai.png",
    //   color: "army-card border-army-olive/30",
    // },
    // {
    //   id: 9,
    //   name: "Avekshan",
    //   description: "Monitoring system of CCTV cameras.",
    //   icon: <Shield className="w-8 h-8" />,
    //   version: "2.1.0",
    //   size: "156 MB",
    //   features: [
    //     "Monitoring System",
    //     "CCTV footage AI processing",
    //     "Live feed",
    //     "Secure",
    //   ],
    //   imageSrc: "/Images/virtual-clerk.png",
    //   color: "army-card border-army-olive/30",
    // },
    // {
    //   id: 10,
    //   name: "RDDS",
    //   description: "Remote Drone Detection System.",
    //   icon: <Shield className="w-8 h-8" />,
    //   version: "2.1.0",
    //   size: "156 MB",
    //   features: ["Drone Detection", "Offline Mode", "Analysis", "Secure"],
    //   imageSrc: "/Images/doc-query.png",
    //   color: "army-card border-army-olive/30",
    // },
    // {
    //   id: 11,
    //   name: "VTS",
    //   description: "Vehicle Tracking System.",
    //   icon: <Shield className="w-8 h-8" />,
    //   version: "2.1.0",
    //   size: "156 MB",
    //   features: ["Identification", "Tracking", "Analysis", "Secure"],
    //   imageSrc: "/Images/chitra-ai.png",
    //   color: "army-card border-army-olive/30",
    // },
  ];

  const downloadApp = async (appName: string) => {
    setIsDownloading(true);
    try {
      const formData = new FormData();
      formData.append("app", appName);

      const response = await axios.post(downloadApplication, formData, {
        responseType: "blob",
        withCredentials: true,
      });

      const url = window.URL.createObjectURL(response.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${appName}.tar`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error("Download error:", error);
      alert(`Failed to download ${appName}. Please try again.`);
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <DashboardLayout
      title="NATIVE APPLICATIONS"
      description="Download desktop applications for Windows to access all features offline."
    >
      {/* Download Loader Overlay */}
      {isDownloading && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.9 }}
            className="bg-white rounded-lg p-8 shadow-2xl flex flex-col items-center gap-4 max-w-md mx-4"
          >
            <div className="relative">
              <motion.div
                className="w-16 h-16 border-4 border-army-olive/30 border-t-army-olive rounded-full"
                animate={{ rotate: 360 }}
                transition={{
                  duration: 1,
                  repeat: Infinity,
                  ease: "linear",
                }}
              />
              <Download className="w-6 h-6 text-army-olive absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2" />
            </div>
            <div className="text-center space-y-2">
              <h3 className="text-xl font-bold text-army-olive font-serif">
                Downloading Application
              </h3>
              <p className="text-sm text-army-steel">
                Please wait while we prepare your download...
              </p>
            </div>
          </motion.div>
        </div>
      )}

      <div className="space-y-4">
        {/* Header Section */}
        <motion.div
          className="bg-white/90 backdrop-blur-sm rounded-lg p-6 border border-army-olive/20 shadow-lg"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <motion.div
            initial={{ x: -20, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            transition={{ delay: 0.2 }}
          >
            <div className="flex items-center ">
              <Monitor className="w-6 h-6 text-army-olive" />
              <h1 className="text-3xl font-bold text-army-olive font-serif">
                Native Applications
              </h1>
            </div>
            <div className="space-y-2">
              <p className="text-army-steel text-lg">
                Download our desktop applications to access all features with
                enhanced performance and offline capabilities.
              </p>
            </div>
          </motion.div>
        </motion.div>

        {/* Applications Grid */}
        <div className="space-y-6">
          {/* Pagination Controls */}
          {Math.ceil(windowsApps.length / appsPerPage) > 1 && (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <h3 className="text-lg font-bold text-army-olive">
                  Available Applications
                </h3>
                <span className="text-sm font-semibold text-army-olive bg-army-olive/10 px-2.5 py-1 rounded-md">
                  {windowsApps.length} apps
                </span>
              </div>

              <div className="flex items-center gap-3">
                <Button
                  variant="default"
                  size="icon"
                  onClick={() => setCurrentPage(Math.max(0, currentPage - 1))}
                  disabled={currentPage === 0}
                  className="bg-army-olive hover:bg-army-olive/90 text-white shadow-lg hover:shadow-xl transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed h-10 w-10"
                >
                  <ChevronLeft className="h-5 w-5" />
                </Button>

                <div className="flex items-center gap-2 px-4 py-2 bg-white/90 rounded-lg shadow-md border border-army-olive/20">
                  {Array.from({
                    length: Math.ceil(windowsApps.length / appsPerPage),
                  }).map((_, index) => (
                    <button
                      key={index}
                      onClick={() => setCurrentPage(index)}
                      className={`w-3 h-3 rounded-full transition-all duration-200 ${
                        index === currentPage
                          ? "bg-army-olive scale-150 shadow-lg"
                          : "bg-gray-400 hover:bg-army-olive/60 hover:scale-125"
                      }`}
                    />
                  ))}
                </div>

                <Button
                  variant="default"
                  size="icon"
                  onClick={() =>
                    setCurrentPage(
                      Math.min(
                        Math.ceil(windowsApps.length / appsPerPage) - 1,
                        currentPage + 1
                      )
                    )
                  }
                  disabled={
                    currentPage >=
                    Math.ceil(windowsApps.length / appsPerPage) - 1
                  }
                  className="bg-army-olive hover:bg-army-olive/90 text-white shadow-lg hover:shadow-xl transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed h-10 w-10"
                >
                  <ChevronRight className="h-5 w-5" />
                </Button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
            {windowsApps
              .slice(currentPage * appsPerPage, (currentPage + 1) * appsPerPage)
              .map((app, index) => (
                <motion.div
                  key={app.id}
                  initial={{ opacity: 0, y: 20, scale: 0.95 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ delay: index * 0.1, duration: 0.4 }}
                  whileHover={{ y: -5, scale: 1.02 }}
                  className="h-full"
                >
                  <Card
                    className={`group ${app.color} border-2 hover:shadow-xl transition-all duration-300 overflow-hidden h-full relative`}
                  >
                    <ImageBackground imageSrc={app.imageSrc} />

                    <div className="absolute top-0 left-0 w-full h-1 rank-stripes opacity-60 z-10" />

                    <CardHeader className="relative z-20 p-4 space-y-3">
                      <div className="absolute inset-0 bg-gradient-to-br from-black/50 via-black/30 to-black/20  rounded-t-lg" />
                      <div className="absolute inset-0 bg-white/5 rounded-t-lg" />
                      <motion.div
                        className="relative flex items-start gap-3"
                        whileHover={{ scale: 1.01 }}
                        transition={{ type: "spring", stiffness: 400 }}
                      >
                        <motion.div
                          className="relative flex-shrink-0 w-10 h-10 army-badge rounded-lg flex items-center justify-center shadow-lg border border-white/20"
                          animate={{ rotate: [0, 2, -2, 0] }}
                          transition={{
                            duration: 10,
                            repeat: Infinity,
                            ease: "easeInOut",
                          }}
                          whileHover={{ scale: 1.15 }}
                        >
                          {React.cloneElement(app.icon, {
                            className: "h-5 w-5 text-white drop-shadow-lg",
                          })}
                          <div className="absolute inset-0 bg-gradient-to-br from-white/15 to-transparent rounded-lg" />
                        </motion.div>

                        <div className="flex-1 min-w-0 space-y-1">
                          <div className="flex items-center justify-between">
                            <CardTitle className="text-lg font-bold text-white font-serif drop-shadow-[0_2px_4px_rgba(0,0,0,0.8)] leading-tight truncate text-shadow-lg">
                              {app.name}
                            </CardTitle>
                    
                          </div>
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

                      <CardDescription className="relative text-sm text-gray-100 leading-snug drop-shadow-[0_1px_3px_rgba(0,0,0,0.8)] font-medium line-clamp-2">
                        {app.description}
                      </CardDescription>

                      {app.features && (
                        <div className="relative space-y-2 bg-white/15 text-white font-medium text-sm shadow-sm hover:shadow-md transition-all duration-200 border border-white/30 hover:border-white/50 backdrop-blur-[2px] rounded-lg w-full px-3 py-2 hover:backdrop-blur">
                          <h4 className="text-xs font-bold text-white/90 uppercase tracking-wider drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]">
                            Key Features
                          </h4>
                          <div className="grid grid-cols-2 gap-x-3 gap-y-1">
                            {app.features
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
                                  <span className="text-xs text-gray-200 drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)] font-medium truncate group-hover:text-white transition-colors">
                                    {feature}
                                  </span>
                                </motion.div>
                              ))}
                          </div>
                          {app.features.length > 4 && (
                            <div className="text-xs text-army-arcade-yellow/80 font-medium mt-1">
                              +{app.features.length - 4} more features
                            </div>
                          )}
                        </div>
                      )}

                      <div className="relative flex items-center justify-between text-xs text-gray-300 drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]">
                        <div className="flex items-center gap-2">
                          <Monitor className="w-3 h-3" />
                          <span>Windows</span>
                        </div>
                        <span>v{app.version}</span>
                      </div>
                    </CardHeader>

                    <CardFooter className="relative z-20 p-4 pt-0 mt-auto space-y-2">
                      <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/20 to-transparent rounded-b-lg" />
                      <div className="absolute inset-0 bg-white/5 rounded-b-lg" />

                      <div className="relative text-sm text-yellow-300 drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)] leading-snug">
                        {app.developerInfo ?? (
                          <>
                            Developed by <span className="font-semibold text-lg">PMO CIDSS</span>, Assistance – New Delhi 39936
                          </>
                        )}
                      </div>

                      <motion.div
                        className="w-full relative"
                        whileHover={{ scale: 1.01 }}
                        whileTap={{ scale: 0.99 }}
                        transition={{ type: "spring", stiffness: 400 }}
                      >
                        <Button
                          onClick={() => downloadApp(app.name)}
                          className="w-full h-10 bg-white/10 hover:bg-white/20 text-white font-medium text-sm shadow-sm hover:shadow-md transition-all duration-200 border border-white/30 hover:border-white/50 backdrop-blur-md rounded-lg"
                        >
                          <div className="flex items-center justify-center gap-2 group">
                            <Download className="h-4 w-4 drop-shadow-lg" />
                            <span className="drop-shadow-lg">Download</span>
                            <motion.div
                              className="flex items-center"
                              initial={{ x: 0 }}
                              whileHover={{ x: 3 }}
                              transition={{ type: "spring", stiffness: 500 }}
                            >
                              <svg
                                width="16"
                                height="16"
                                viewBox="0 0 24 24"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="2.5"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                className="drop-shadow-lg"
                              >
                                <path d="M5 12h14" />
                                <path d="m12 5 7 7-7 7" />
                              </svg>
                            </motion.div>
                          </div>
                        </Button>
                      </motion.div>
                    </CardFooter>
                  </Card>
                </motion.div>
              ))}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default NativeAppsPage;