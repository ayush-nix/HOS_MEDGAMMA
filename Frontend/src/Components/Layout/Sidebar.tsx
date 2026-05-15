"use client";

import Link from "next/link";
import Image from "next/image";
import {
  Home,
  Mic,
  ChevronLeft,
  ChevronRight,
  FileText,
  MessageSquare,
  Presentation,
  Headphones,
  Languages,
  Book,
  FileSearch,
  ScanText,
  Wrench,
  Bot,
  Settings,
  BarChart3,
  Cpu,
} from "lucide-react";
import { useSidebar } from "@/contexts/SidebarContext";
import { motion, AnimatePresence } from "framer-motion";
import { useUserStore } from "@/lib/stores/userStore";

const Sidebar = () => {
  const { isCollapsed, toggleSidebar } = useSidebar();
  const { role } = useUserStore();

  const menuItems = [
    { icon: Home, label: "Dashboard", href: "/dashboard", role: "all" },
    {
      label: "AI Chat Assistant",
      href: "/chat",
      icon: MessageSquare,
      role: "all",
    },
    {
      label: "Doc query",
      href: "/doc-query",
      icon: FileText,
      role: "all",
    },
    {
      label: "MIL Bot",
      href: "/sop-compendium",
      icon: Book,
      role: "all",
    },

    {
      label: "Presentation generator",
      href: "/presentation-generator",
      icon: Presentation,
      role: "all",
    },
    {
      label: "Doc generator",
      href: "/doc-generator",
      icon: FileText,
      role: "all",
    },
    {
      label: "Summarizer",
      href: "/document-summarizer",
      icon: FileSearch,
      role: "all",
    },
    {
      label: "OCR System",
      href: "/ocr-system",
      icon: ScanText,
      role: "all",
    },
    {
      label: "Text to Voice",
      href: "/text-to-voice",
      icon: Headphones,
      role: "all",
    },
    {
      label: "Voice to Text",
      href: "/voice-to-text",
      icon: Mic,
      role: "all",
    },
    {
      label: "SLMs",
      href: "/slm",
      icon: Cpu,
      role: "all",
    },
    // {
    //   label: "Native Apps",
    //   href: "/native-apps",
    //   icon: AppWindow,
    //   role: "all",
    // },
    {
      label: "Utilities",
      href: "/utilities",
      icon: Wrench,
      role: "all",
    },
    {
      label: "Analysis Reports",
      href: "/aiaas-reports",
      icon: BarChart3,
      role: "all",
    },
    {
      label: "Request AIaaS",
      href: "/request-aiaas",
      icon: Bot,
      role: "user",
    },
    {
      label: "Admin Panel",
      href: "/admin",
      icon: Settings,
      role: "admin",
    },
    {
      label: "Translations",
      href: "/translation",
      icon: Languages,
      role: "all",
    },
    // {
    //   label: "जिज्ञासा",
    //   href: "https://jigyasa.army.mil",
    //   icon: MessageSquare,
    //   role: "all",
    // },
  ];

  // Filter items based on role: hide 'user'-only items from admins
  const filteredItems = menuItems.filter(
    (item) => item.role === "all" || item.role === role
  );

  return (
    <motion.div
      initial={{ x: -250, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{
        duration: 0.8,
        ease: [0.25, 1, 0.5, 1], // smooth slow-in, fast-out curve
      }}
      className={`transition-all duration-300 ease-in-out fixed left-0 top-0 h-full z-40 overflow-hidden ${isCollapsed ? "w-32" : "w-64"
        }`}
    >
      {/* Solid navigation background */}
      <div className="absolute inset-0 nav-solid-bg" />
      <div className="absolute inset-0 army-pattern opacity-10" />
      <div className="absolute inset-0 bg-gradient-to-b from-white/5 via-transparent to-black/10" />

      {/* Enhanced border accents */}
      <div className="absolute top-0 right-0 w-1 h-full bg-gradient-to-b from-yellow-400/40 via-orange-400/70 to-yellow-400/40" />
      <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-blue-400/50 to-transparent" />

      <div className="relative z-10 h-full flex flex-col overflow-hidden">
        <div className="flex items-center justify-between p-4 border-b border-white/20 flex-shrink-0">
          <AnimatePresence mode="wait">
            {!isCollapsed && (
              <motion.div
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -20 }}
                transition={{ duration: 0.2 }}
                className="flex items-center gap-3"
              >
                {/* <motion.div
                  animate={{ rotate: [0, 5, -5, 0] }}
                  transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
                  className="bg-white/10 rounded-lg p-1 flex items-center justify-center"
                >
                  <Image 
                    src="/Images/army-logo.png" 
                    alt="Army Logo" 
                    width={24} 
                    height={24} 
                    className="object-contain"
                  />
                </motion.div> */}
                <motion.div
                  className="relative group"
                  whileHover={{ scale: 1.05 }}
                  animate={{
                    y: [0, -1, 0],
                  }}
                  transition={{
                    duration: 3,
                    repeat: Infinity,
                    ease: "easeInOut",
                    delay: 1,
                  }}
                >
                  {/* Outer glow ring */}
                  <div className="absolute -inset-1 bg-gradient-to-r from-army-arcade-yellow/20 via-white/10 to-army-arcade-yellow/20 rounded-full blur-md opacity-60 group-hover:opacity-100 transition-opacity duration-300" />

                  {/* Main logo container */}
                  <div className="relative w-11 h-11 rounded-full bg-gradient-to-br from-white/20 to-white/5 backdrop-blur-sm border border-white/25 flex items-center justify-center shadow-lg overflow-hidden">
                    {/* Inner shine effect */}
                    <div className="absolute inset-0 bg-gradient-to-br from-white/25 via-transparent to-transparent rounded-full" />

                    {/* Rotating border effect */}
                    <motion.div
                      className="absolute inset-0 rounded-full border border-transparent bg-gradient-to-r from-army-arcade-yellow/40 via-transparent to-army-arcade-yellow/40 opacity-60"
                      style={{
                        maskImage:
                          "linear-gradient(45deg, transparent 40%, white 50%, transparent 60%)",
                        WebkitMaskImage:
                          "linear-gradient(45deg, transparent 40%, white 50%, transparent 60%)",
                      }}
                      animate={{ rotate: 360 }}
                      transition={{
                        duration: 4,
                        repeat: Infinity,
                        ease: "linear",
                      }}
                    />

                    {/* Logo image */}
                    <Image
                      src="/Images/sudarshan-ai-logo-1.jpeg"
                      alt="EKAM AI Logo"
                      width={50}
                      height={50}
                      className="object-contain rounded-full relative z-10 filter drop-shadow-sm"
                    />
                  </div>
                </motion.div>
                <div className="relative">
                  <motion.h2
                    className="text-base font-bold text-white tracking-wide uppercase relative font-[family-name:var(--font-gunplay)] whitespace-nowrap"
                    style={{
                      textShadow:
                        "0 1px 3px rgba(0,0,0,0.8), 0 1px 1px rgba(0,0,0,0.4)",
                    }}
                    whileHover={{
                      scale: 1.01,
                    }}
                    transition={{ duration: 0.2 }}
                  >
                    EKAM AI
                  </motion.h2>

                  <motion.div
                    className="w-16 h-0.5 mx-auto my-1.5 relative"
                    initial={{ width: 0, opacity: 0 }}
                    animate={{ width: 64, opacity: 1 }}
                    transition={{ delay: 0.4, duration: 0.6, ease: "easeOut" }}
                  >
                    {/* Main gradient line */}
                    <div className="absolute inset-0 bg-gradient-to-r from-transparent via-army-arcade-yellow to-transparent shadow-sm shadow-army-arcade-yellow/30" />

                    {/* Animated shimmer effect */}
                    <motion.div
                      className="absolute inset-0 bg-gradient-to-r from-transparent via-white/50 to-transparent blur-sm"
                      animate={{
                        x: [-64, 64],
                        opacity: [0, 1, 0],
                      }}
                      transition={{
                        duration: 2.5,
                        repeat: Infinity,
                        ease: "easeInOut",
                        delay: 0.8,
                      }}
                    />

                    {/* Subtle glow */}
                    <div className="absolute inset-0 bg-army-arcade-yellow/20 blur-sm scale-110" />
                  </motion.div>

                  <motion.div
                    className="text-army-arcade-yellow text-[10px] font-medium tracking-wider opacity-90 text-center font-[family-name:var(--font-gunplay)] whitespace-nowrap"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 0.9 }}
                    transition={{ delay: 0.5 }}
                    style={{
                      textShadow: "0 1px 2px rgba(0,0,0,0.6)",
                    }}
                  >
                    as a Service
                  </motion.div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <motion.button
            whileHover={{
              scale: 1.1,
              backgroundColor: "rgba(255, 255, 255, 0.2)",
            }}
            whileTap={{ scale: 0.95 }}
            onClick={toggleSidebar}
            className={`p-2 rounded-lg transition-colors text-white border border-white/30 ${isCollapsed ? "mx-auto" : ""
              }`}
          >
            {isCollapsed ? (
              <ChevronRight size={20} />
            ) : (
              <ChevronLeft size={20} />
            )}
          </motion.button>
        </div>

        <nav className="p-2 flex-1 overflow-y-auto overflow-x-hidden scrollbar-hide">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.3, staggerChildren: 0.05 }}
          >
            <ul className="space-y-2">
              {filteredItems.map((item, index) => (
                <motion.li
                  key={item.href}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.1 * index }}
                  className="relative group"
                  title={item.label}
                >
                  <motion.div
                    whileHover={{
                      scale: 1.02,
                      backgroundColor: "rgba(255, 255, 255, 0.15)",
                      boxShadow: "0 4px 12px rgba(0, 0, 0, 0.1)",
                    }}
                    whileTap={{ scale: 0.98 }}
                    className="rounded-lg overflow-hidden"
                  >
                    <Link
                      href={item.href}
                      className={`flex items-center rounded-lg transition-all duration-200 border border-transparent hover:border-white/20 ${isCollapsed
                        ? "flex-col justify-center p-1.5 gap-0.5"
                        : "space-x-3 p-2"
                        }`}
                    >
                      <motion.div
                        whileHover={{ rotate: 5 }}
                        transition={{ duration: 0.2 }}
                      >
                        <item.icon
                          size={isCollapsed ? 20 : 20}
                          className="text-white drop-shadow-sm"
                        />
                      </motion.div>

                      <AnimatePresence>
                        {!isCollapsed && (
                          <motion.span
                            initial={{ opacity: 0, x: -10 }}
                            animate={{ opacity: 1, x: 0 }}
                            exit={{ opacity: 0, x: -10 }}
                            transition={{ duration: 0.2 }}
                            className="text-white font-medium drop-shadow-sm flex-1"
                          >
                            {item.label}
                          </motion.span>
                        )}
                      </AnimatePresence>

                      {isCollapsed && (
                        <motion.span
                          initial={{ opacity: 0 }}
                          animate={{ opacity: 1 }}
                          exit={{ opacity: 0 }}
                          transition={{ duration: 0.2 }}
                          className="text-white text-[9px] font-medium drop-shadow-sm text-center leading-tight block px-0.5"
                        >
                          {item.label}
                        </motion.span>
                      )}
                    </Link>
                  </motion.div>
                </motion.li>
              ))}
            </ul>
          </motion.div>
        </nav>
      </div>
    </motion.div>
  );
};

export default Sidebar;
