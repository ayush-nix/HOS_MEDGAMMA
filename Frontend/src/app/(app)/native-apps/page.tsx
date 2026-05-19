
'use client'
import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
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
  FileText,
  MessageSquare,
  Shield,
  Newspaper,
  Eye,
  Sparkles,
  Activity,
} from "lucide-react";
import { downloadApplication } from "@/lib/constants";
import axios from "axios";

const ImageBackground = ({ imageSrc }: { imageSrc: string }) => {
  return (
    <div className="absolute inset-0 overflow-hidden rounded-xl">
      <Image
        src={imageSrc}
        alt="App background"
        fill
        className="object-cover transition-transform duration-700 group-hover:scale-110"
        loading="lazy"
        sizes="(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 33vw"
      />
      <div className="absolute inset-0 bg-gradient-to-br from-black/60 via-black/40 to-black/70 group-hover:from-black/70 group-hover:via-black/50 group-hover:to-black/80 transition-all duration-500" />
      <div className="absolute inset-0 bg-gradient-to-t from-army-olive/20 via-transparent to-transparent opacity-50" />
    </div>
  );
};

const NativeAppsPage = () => {
  const [isDownloading, setIsDownloading] = useState(false);

  const windowsApps = [
    {
      id: 1,
      name: "Chitra AI",
      description:
        "Complete desktop application with LLM based image generations and advanced AI capabilities.",
      icon: <Sparkles className="w-8 h-8" />,
      features: [
        "Image Generation",
        "Offline Mode",
        "Best-in-class AI Models",
        "Secure & Private",
        "Multi-format Export",
        "Real-time Preview",
      ],
      imageSrc: "/Images/chitra-ai.png",
      color: "from-purple-600 to-pink-600",
      category: "AI & Creativity",
      developerInfo: "Developed by AARIC, Assistance – Bangalore 6399",
    },
    {
      id: 2,
      name: "Document Query",
      description:
        "Specialized application for intelligent document analysis and AI-powered querying capabilities.",
      icon: <FileText className="w-8 h-8" />,
      features: ["PDF Analysis", "Smart Querying", "AI Chat Interface", "Document Processing", "OCR Support", "Multi-language"],
      imageSrc: "/Images/doc-query.png",
      color: "from-blue-600 to-cyan-600",
      category: "Document Intelligence",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 3,
      name: "Psychological Assessment",
      description:
        "Advanced AI-powered tool for comprehensive psychological assessment and analysis.",
      icon: <MessageSquare className="w-8 h-8" />,
      features: [
        "AI-powered Chat",
        "Admin Dashboard",
        "Report Generation",
        "Psychology Bot",
        "Analytics Dashboard",
        "Secure Assessment",
      ],
      imageSrc: "/Images/psychological-assessment.png",
      color: "from-emerald-600 to-teal-600",
      category: "Healthcare & Assessment",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 4,
      name: "Medical Assessment",
      description:
        "Comprehensive medical assessment tool with AI assistance and multilingual support.",
      icon: <Activity className="w-8 h-8" />,
      features: [
        "Medical AI Assistant",
        "Admin Management",
        "Detailed Reports",
        "Hindi & English Support",
        "Voice Recognition",
        "Data Analytics",
      ],
      imageSrc: "/Images/medical-assessment.png",
      color: "from-red-600 to-orange-600",
      category: "Healthcare & Assessment",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 5,
      name: "News Aggregator",
      description:
        "Smart news aggregation platform with AI-powered content curation and real-time updates.",
      icon: <Newspaper className="w-8 h-8" />,
      features: ["Smart Aggregation", "Real-time Updates", "Event Tracking", "Category Filtering", "Trending Analysis", "Custom Feeds"],
      imageSrc: "/Images/virtual-clerk.png",
      color: "from-indigo-600 to-purple-600",
      category: "News & Information",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
    {
      id: 6,
      name: "OSINT",
      description:
        "Open Source Intelligence gathering and analysis platform with advanced search capabilities.",
      icon: <Eye className="w-8 h-8" />,
      features: [
        "Intelligence Gathering",
        "Event Timeline",
        "Custom Source Selection",
        "Report Generation",
        "Impact Analysis",
        "Data Visualization"
      ],
      imageSrc: "/Images/doc-query.png",
      color: "from-slate-600 to-gray-800",
      category: "Intelligence & Security",
      developerInfo: "Developed by PMO CIDSS, Assistance – New Delhi 39936",
    },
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
    } catch {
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
      <AnimatePresence>
        {isDownloading && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.8, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.8, y: 20 }}
              className="bg-white/95 backdrop-blur-xl rounded-2xl p-8 shadow-2xl flex flex-col items-center gap-6 max-w-md mx-4 border border-white/20"
            >
              <div className="relative">
                <motion.div
                  className="w-20 h-20 border-4 border-gradient-to-r from-army-olive/30 to-army-gold/30 border-t-army-olive rounded-full"
                  animate={{ rotate: 360 }}
                  transition={{
                    duration: 1,
                    repeat: Infinity,
                    ease: "linear",
                  }}
                />
                <motion.div
                  className="absolute inset-0 flex items-center justify-center"
                  animate={{ scale: [1, 1.1, 1] }}
                  transition={{
                    duration: 2,
                    repeat: Infinity,
                    ease: "easeInOut",
                  }}
                >
                  <Download className="w-8 h-8 text-army-olive" />
                </motion.div>
              </div>
              <div className="text-center space-y-3">
                <motion.h3
                  className="text-2xl font-bold text-army-olive font-serif"
                  animate={{ opacity: [1, 0.8, 1] }}
                  transition={{
                    duration: 2,
                    repeat: Infinity,
                    ease: "easeInOut",
                  }}
                >
                  Downloading Application
                </motion.h3>
                <p className="text-army-steel text-lg">
                  Please wait while we prepare your download...
                </p>
                <div className="flex items-center justify-center gap-2 mt-4">
                  <motion.div
                    className="w-2 h-2 bg-army-olive rounded-full"
                    animate={{ scale: [1, 1.5, 1] }}
                    transition={{
                      duration: 1,
                      repeat: Infinity,
                      delay: 0,
                    }}
                  />
                  <motion.div
                    className="w-2 h-2 bg-army-olive rounded-full"
                    animate={{ scale: [1, 1.5, 1] }}
                    transition={{
                      duration: 1,
                      repeat: Infinity,
                      delay: 0.2,
                    }}
                  />
                  <motion.div
                    className="w-2 h-2 bg-army-olive rounded-full"
                    animate={{ scale: [1, 1.5, 1] }}
                    transition={{
                      duration: 1,
                      repeat: Infinity,
                      delay: 0.4,
                    }}
                  />
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="space-y-4">
        {/* Header Section */}
        <motion.div
          className="relative overflow-hidden bg-gradient-to-br from-white/95 via-white/90 to-white/85 backdrop-blur-xl rounded-2xl p-8 border border-white/30 shadow-2xl"
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
        >
          {/* Background Pattern */}
          <div className="absolute inset-0 opacity-5">
            <div className="absolute inset-0 bg-gradient-to-r from-army-olive via-army-gold to-army-olive animate-pulse" />
            <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(120,119,198,0.3),transparent_50%)]" />
          </div>
          
          <motion.div
            initial={{ x: -30, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            transition={{ delay: 0.3, duration: 0.6 }}
            className="relative z-10"
          >
            <div className="flex items-center gap-4 mb-6">
              <motion.div
                className="relative p-3 rounded-xl bg-gradient-to-br from-army-olive to-army-gold shadow-lg"
                animate={{ rotate: [0, 5, -5, 0] }}
                transition={{
                  duration: 6,
                  repeat: Infinity,
                  ease: "easeInOut",
                }}
              >
                <Monitor className="w-8 h-8 text-white" />
                <div className="absolute inset-0 bg-white/20 rounded-xl" />
              </motion.div>
              <div>
                <motion.h1
                  className="text-4xl font-bold bg-gradient-to-r from-army-olive via-army-gold to-army-olive bg-clip-text text-transparent font-serif"
                  animate={{ opacity: [1, 0.9, 1] }}
                  transition={{
                    duration: 3,
                    repeat: Infinity,
                    ease: "easeInOut",
                  }}
                >
                  Native Applications
                </motion.h1>
                <motion.div
                  className="h-1 bg-gradient-to-r from-army-olive via-army-gold to-transparent rounded-full mt-2"
                  initial={{ width: 0 }}
                  animate={{ width: "100%" }}
                  transition={{ delay: 0.5, duration: 1 }}
                />
              </div>
            </div>
            
            <div className="space-y-4">
              <motion.p
                className="text-army-steel text-xl leading-relaxed"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.6, duration: 0.6 }}
              >
                Download our premium desktop applications to access all features with
                enhanced performance and offline capabilities.
              </motion.p>
              
              <motion.div
                className="flex flex-wrap gap-4 pt-2"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.8, duration: 0.6 }}
              >
                <div className="flex items-center gap-2 px-4 py-2 bg-army-olive/10 rounded-full border border-army-olive/20">
                  <Monitor className="w-4 h-4 text-army-olive" />
                  <span className="text-sm font-medium text-army-olive">6 Applications</span>
                </div>
                <div className="flex items-center gap-2 px-4 py-2 bg-army-gold/10 rounded-full border border-army-gold/20">
                  <Sparkles className="w-4 h-4 text-army-gold" />
                  <span className="text-sm font-medium text-army-gold">Premium Quality</span>
                </div>
                <div className="flex items-center gap-2 px-4 py-2 bg-emerald-500/10 rounded-full border border-emerald-500/20">
                  <Shield className="w-4 h-4 text-emerald-600" />
                  <span className="text-sm font-medium text-emerald-600">Secure & Verified</span>
                </div>
              </motion.div>
            </div>
          </motion.div>
        </motion.div>

        {/* Applications Grid */}
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-8">
            <AnimatePresence mode="wait">
              {windowsApps
                .map((app, index) => (
                  <motion.div
                    key={app.id}
                    initial={{ opacity: 0, y: 30, scale: 0.9 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: -30, scale: 0.9 }}
                    transition={{ 
                      delay: index * 0.15, 
                      duration: 0.6,
                      type: "spring",
                      stiffness: 100
                    }}
                    whileHover={{ 
                      y: -8, 
                      scale: 1.03,
                      rotateX: 5,
                    }}
                    className="h-full perspective-1000"
                  >
                    <Card className="group relative overflow-hidden h-full min-h-[460px] bg-white/80 backdrop-blur-xl border-2 border-white/40 hover:border-white/60 shadow-2xl hover:shadow-3xl transition-all duration-500 rounded-2xl">
                      {/* Background with enhanced gradient overlay */}
                      <div className="absolute inset-0 overflow-hidden rounded-2xl">
                        <ImageBackground imageSrc={app.imageSrc} />
                        <div className={`absolute inset-0 bg-gradient-to-br ${app.color} opacity-90 mix-blend-multiply transition-opacity duration-500 group-hover:opacity-95`} />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/40 to-black/20" />
                      </div>

                      {/* Animated top border */}
                      <motion.div
                        className="absolute top-0 left-0 h-1 bg-gradient-to-r from-transparent via-white to-transparent z-10"
                        initial={{ width: "0%" }}
                        animate={{ width: "100%" }}
                        transition={{ delay: 0.5 + index * 0.1, duration: 1 }}
                      />

                      <CardHeader className="relative z-20 p-4 space-y-3">
                        {/* App Icon and Title */}
                        <motion.div
                          className="flex items-start gap-4"
                          whileHover={{ scale: 1.02 }}
                          transition={{ type: "spring", stiffness: 300 }}
                        >
                          <motion.div
                            className="relative flex-shrink-0 w-12 h-12 bg-white/20 backdrop-blur-md rounded-2xl flex items-center justify-center shadow-2xl border border-white/30"
                            animate={{ 
                              rotate: [0, 3, -3, 0],
                              scale: [1, 1.05, 1]
                            }}
                            transition={{
                              duration: 8,
                              repeat: Infinity,
                              ease: "easeInOut",
                            }}
                            whileHover={{ scale: 1.2, rotate: 5 }}
                          >
                            {React.cloneElement(app.icon, {
                              className: "h-6 w-6 text-white drop-shadow-2xl",
                            })}
                            <div className="absolute inset-0 bg-gradient-to-br from-white/20 to-transparent rounded-2xl" />
                          </motion.div>

                          <div className="flex-1 min-w-0 space-y-2">
                            <div className="flex items-start justify-between">
                              <CardTitle className="text-xl font-bold text-white font-serif drop-shadow-2xl leading-tight">
                                {app.name}
                              </CardTitle>
                            </div>
                            
                            <div className="flex items-center gap-3 text-xs">
                              <span className="px-2 py-1 bg-white/20 backdrop-blur-md rounded-full text-white font-medium border border-white/30">
                                {app.category}
                              </span>
                            </div>

                            <motion.div
                              className="h-1 bg-gradient-to-r from-white via-white/60 to-transparent rounded-full shadow-lg"
                              initial={{ width: 0, opacity: 0 }}
                              animate={{ width: "80%", opacity: 1 }}
                              transition={{
                                delay: 0.8 + index * 0.1,
                                duration: 1,
                              }}
                            />
                          </div>
                        </motion.div>

                        {/* Description */}
                        <CardDescription className="text-sm text-white/90 leading-relaxed drop-shadow-lg font-medium line-clamp-2">
                          {app.description}
                        </CardDescription>

                        {/* Features Grid */}
                        {app.features && (
                          <motion.div
                            className="space-y-3 bg-white/10 backdrop-blur-md border border-white/30 rounded-xl p-3 hover:bg-white/15 transition-all duration-300"
                            whileHover={{ scale: 1.02 }}
                          >
                            <h4 className="text-sm font-bold text-white/95 uppercase tracking-wider drop-shadow-lg flex items-center gap-2">
                              <Sparkles className="w-3 h-3" />
                              Key Features
                            </h4>
                            <div className="grid grid-cols-2 gap-2">
                              {app.features
                                .slice(0, 4)
                                .map((feature: string, idx: number) => (
                                  <motion.div
                                    key={idx}
                                    className="flex items-center gap-2 group min-w-0"
                                    initial={{ opacity: 0, x: -10 }}
                                    animate={{ opacity: 1, x: 0 }}
                                    transition={{ delay: 1 + (idx * 0.1) }}
                                  >
                                    <motion.div
                                      className="w-2 h-2 bg-gradient-to-r from-white to-white/60 rounded-full flex-shrink-0 shadow-lg"
                                      whileHover={{ scale: 1.5 }}
                                    />
                                    <span className="truncate text-xs text-white/90 drop-shadow-lg font-medium group-hover:text-white transition-colors">
                                      {feature}
                                    </span>
                                  </motion.div>
                                ))}
                            </div>
                            {app.features.length > 4 && (
                              <motion.div 
                                className="text-sm text-white/70 font-medium mt-2 flex items-center gap-1"
                                animate={{ opacity: [0.7, 1, 0.7] }}
                                transition={{ duration: 2, repeat: Infinity }}
                              >
                                <span>+{app.features.length - 4} more features</span>
                                <Sparkles className="w-3 h-3" />
                              </motion.div>
                            )}
                          </motion.div>
                        )}

                      </CardHeader>

                      <CardFooter className="relative z-20 p-4 pt-0 mt-auto flex flex-col gap-3">
                        {/* Developer Info */}
                        <div className="text-xs text-white/90 drop-shadow-lg leading-relaxed bg-white/10 backdrop-blur-md rounded-lg p-3 border border-white/20">
                          <div className="flex items-center gap-2 mb-1">
                            <Shield className="w-4 h-4" />
                            <span className="font-semibold">Developer Info</span>
                          </div>
                          <span>{app.developerInfo}</span>
                        </div>

                        {/* Enhanced Download Button */}
                        <motion.div
                          className="w-full"
                          whileHover={{ scale: 1.02 }}
                          whileTap={{ scale: 0.98 }}
                        >
                          <Button
                            onClick={() => downloadApp(app.name)}
                            className="w-full h-12 bg-white/15 hover:bg-white/25 text-white font-semibold text-base shadow-2xl hover:shadow-3xl transition-all duration-300 border-2 border-white/40 hover:border-white/60 backdrop-blur-xl rounded-xl relative overflow-hidden group"
                          >
                            {/* Button Background Animation */}
                            <motion.div
                              className="absolute inset-0 bg-gradient-to-r from-white/10 via-white/20 to-white/10"
                              animate={{ x: ["-100%", "100%"] }}
                              transition={{
                                duration: 3,
                                repeat: Infinity,
                                ease: "linear",
                              }}
                            />
                            
                            <div className="flex items-center justify-center gap-3 relative z-10">
                              <motion.div
                                animate={{ y: [0, -2, 0] }}
                                transition={{
                                  duration: 2,
                                  repeat: Infinity,
                                  ease: "easeInOut",
                                }}
                              >
                                <Download className="h-5 w-5 drop-shadow-lg" />
                              </motion.div>
                              <span className="drop-shadow-lg">Download Application</span>
                              <motion.div
                                className="flex items-center"
                                initial={{ x: 0 }}
                                whileHover={{ x: 5 }}
                                transition={{ type: "spring", stiffness: 300 }}
                              >
                                <svg
                                  width="20"
                                  height="20"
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
            </AnimatePresence>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default NativeAppsPage;