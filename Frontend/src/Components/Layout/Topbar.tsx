"use client";

import NotificationBell from "@/Components/Notifications/NotificationBell";

import { ArrowLeft, LogOut, Sun, Moon, BookOpen } from "lucide-react";
import { Button } from "@/Components/UI/Button";
import Link from "next/link";
import Image from "next/image";
import { User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useRef, useEffect } from "react";
import { usePathname } from "next/navigation";
import { URL, downloadHelpbook } from "@/lib/constants";
import axios from "axios";
import { toast } from "@/Hooks/useToast";
import { motion, AnimatePresence } from "framer-motion";
import { useTheme } from "@/contexts/ThemeContext";
import { clearAllLocalStorage } from "@/lib/utils";
import FeedbackWidget from "@/Components/UI/FeedbackWidget";
import FeedbackModal from "@/Components/UI/FeedbackModal";

const Topbar = ({ title }: { title: string }) => {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [showLogoutFeedback, setShowLogoutFeedback] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const pathname = usePathname();

  const hiddenRoutes = ['/feedback', '/logs'];
  const hideFeedbackWidget = hiddenRoutes.some((r) =>
    pathname.startsWith(r)
  );

  const handleDownloadHelpbook = () => {
    try {
      const link = document.createElement("a");
      link.href = downloadHelpbook;
      link.download = "EKAM Helpbook.docx";
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch {
      toast({
        title: "Download failed",
        description: "Unable to download the helpbook. Please try again.",
        variant: "destructive",
      });
    }
  };

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const performLogout = async () => {
    try {
      const response = await axios.post(
        `${URL}/api/v1/auth/logout`,
        {},
        { withCredentials: true }
      );
      const final_out = response.data.final_out;
      // Clear all localStorage data on successful logout
      clearAllLocalStorage();
      // await axios.get(`https://iam2.army.mil/IAM/singleAppLogout?SAMLRequest=${final_out}`)
      router.push(
        `https://iam2.army.mil/IAM/singleAppLogout?SAMLRequest=${final_out}`
      );
      // redirect(`https://iam2.army.mil/IAM/singleAppLogout?SAMLRequest=${final_out}`)
      setIsDropdownOpen(false);
      toast({
        title: "Logged out successfully",
        description: "You have been logged out",
      });

      // router.push('https://ekam.army.mil/logout');
    } catch {
      // Even if logout API fails, clear localStorage and redirect
      clearAllLocalStorage();
      router.push("/");
      setIsDropdownOpen(false);
      toast({
        title: "Logged out",
        description: "Session cleared",
      });
    }
  };

  const handleLogout = () => {
    setIsDropdownOpen(false);

    // Check if feedback was already submitted in this session
    const feedbackSubmitted = localStorage.getItem('feedbackSubmitted');

    if (!feedbackSubmitted) {
      // Show feedback modal before logging out
      setShowLogoutFeedback(true);
    } else {
      // If feedback was already submitted, logout directly
      performLogout();
    }
  };

  const handleLogoutFeedbackClose = () => {
    setShowLogoutFeedback(false);
    // Always logout after feedback modal is closed (whether submitted or skipped)
    performLogout();
  };

  return (
    <motion.div
      initial={{ y: -100, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.6, ease: "easeOut" }}
    >
      {/* <header className="w-full mx-auto overflow-visible sticky top-0 z-[9990]"> */}
      <header className="w-full mx-auto overflow-visible sticky top-0 z-[9990]">
        {/* Solid navigation background */}
        <div className="absolute inset-0 nav-solid-bg" />

        {/* Enhanced border accents */}
        {/* <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-blue-400/50 to-transparent" />
        <div className="absolute bottom-0 left-0 w-full h-1 bg-gradient-to-r from-yellow-400/50 via-orange-400/70 to-yellow-400/50" /> */}

        {/* Pattern overlay */}
        {/* <div className="absolute inset-0 army-pattern opacity-10" /> */}

        {/* Subtle glass effect overlay */}
        <div className="absolute inset-0 bg-white/5 backdrop-blur-sm" />

        <div className="relative h-[5rem] w-full px-4 py-2 flex items-center ">
          <div className="flex items-center justify-between w-full">
            {/* Left section - page title */}
            <div className="flex items-center gap-4">
              {pathname !== "/dashboard" && (
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => router.back()}
                  className="text-white hover:bg-white/20 dark:hover:bg-army-olive/30 border border-white/30 dark:border-army-arcade-yellow/30"
                >
                  <ArrowLeft size={20} />
                </Button>
              )}

              {/* Army Logo - static */}
              <div className="relative">
                <div className="relative w-16 h-16 rounded-full bg-gradient-to-br from-white/25 to-white/10 backdrop-blur-md border-2 border-black/40 flex items-center justify-center shadow-2xl overflow-hidden">
                  <div className="absolute inset-0 bg-gradient-to-br from-white/30 via-transparent to-transparent rounded-full" />
                  <Image
                    src="/Images/army-logo.png"
                    alt="Army Logo"
                    width={64}
                    height={64}
                    className="object-cover relative z-10 filter drop-shadow-lg rounded-full"
                  />
                </div>
              </div>

              <motion.div
                initial={{ x: -20, opacity: 0 }}
                animate={{ x: 0, opacity: 1 }}
                transition={{ delay: 0.2 }}
                className="text-left"
              >
                <span className="text-xl font-normal text-white tracking-tight font-[family-name:var(--font-gunplay)]">
                  {title}
                </span>
              </motion.div>
            </div>

            <Link
              href="/"
              className="flex items-center gap-3 absolute left-1/2 transform -translate-x-1/2"
            >
              <motion.div
                className="relative group"
                whileHover={{ scale: 1.05 }}
                animate={{
                  y: [0, -2, 0],
                }}
                transition={{
                  duration: 4,
                  repeat: Infinity,
                  ease: "easeInOut",
                  delay: 1,
                }}
              >
                {/* Outer glow ring */}
                <div className="absolute -inset-2 bg-gradient-to-r from-army-arcade-yellow/30 via-white/20 to-army-arcade-yellow/30 rounded-full blur-lg opacity-60 group-hover:opacity-100 transition-opacity duration-500" />

                {/* Main logo container */}
                <div className="relative w-16 h-16 rounded-full bg-gradient-to-br from-white/25 to-white/5 backdrop-blur-md border-black/30 flex items-center justify-center shadow-2xl overflow-hidden">
                  {/* Inner shine effect */}
                  <div className="absolute inset-0 bg-gradient-to-br from-white/30 via-transparent to-transparent rounded-full" />

                  {/* Rotating border effect */}
                  <motion.div
                    className="absolute inset-0 rounded-full border-2 border-transparent bg-gradient-to-r from-army-arcade-yellow/60 via-transparent to-army-arcade-yellow/60 opacity-30"
                    style={{
                      maskImage:
                        "linear-gradient(45deg, transparent 40%, white 50%, transparent 60%)",
                      WebkitMaskImage:
                        "linear-gradient(45deg, transparent 40%, white 50%, transparent 60%)",
                    }}
                    animate={{ rotate: 360 }}
                    transition={{
                      duration: 6,
                      repeat: Infinity,
                      ease: "linear",
                    }}
                  />

                  {/* Logo image */}
                  <Image
                    src="/Images/sudarshan-ai-logo-1.jpeg"
                    alt="EKAM AI Logo"
                    width={64}
                    height={64}
                    className="object-contain rounded-full relative z-10 filter drop-shadow-lg"
                  />
                </div>
              </motion.div>

              <motion.div
                initial={{ y: -20, opacity: 0 }}
                animate={{ y: 0, opacity: 1 }}
                transition={{ delay: 0.3 }}
                className="text-center relative"
              >
                <div className="flex items-baseline justify-center gap-2">
                  <motion.h1
                    className="text-4xl font-bold text-white tracking-wider uppercase relative font-[family-name:var(--font-gunplay)]"
                    style={{
                      textShadow:
                        "0 2px 4px rgba(0,0,0,0.8), 0 1px 2px rgba(0,0,0,0.4)",
                    }}
                    whileHover={{
                      scale: 1.03,
                    }}
                    transition={{ duration: 0.2 }}
                  >
                    EKAM AI
                  </motion.h1>

                  <motion.span
                    className="text-army-arcade-yellow text-sm font-medium tracking-wider opacity-90 font-[family-name:var(--font-gunplay)]"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 0.9 }}
                    transition={{ delay: 0.6 }}
                    style={{
                      textShadow: "0 1px 2px rgba(0,0,0,0.6)",
                    }}
                  >
                    as a Service
                  </motion.span>
                </div>

                <motion.div
                  className="w-20 h-0.5 mx-auto my-2 relative"
                  initial={{ width: 0, opacity: 0 }}
                  animate={{ width: 90, opacity: 1 }}
                  transition={{ delay: 0.5, duration: 0.8, ease: "easeOut" }}
                >
                  {/* Main gradient line */}
                  <div className="absolute inset-0 bg-gradient-to-r from-transparent via-army-arcade-yellow to-transparent shadow-sm shadow-army-arcade-yellow/40" />

                  {/* Animated shimmer effect */}
                  <motion.div
                    className="absolute inset-0 bg-gradient-to-r from-transparent via-white/60 to-transparent blur-sm"
                    animate={{
                      x: [-80, 80],
                      opacity: [0, 1, 0],
                    }}
                    transition={{
                      duration: 3,
                      repeat: Infinity,
                      ease: "easeInOut",
                      delay: 1,
                    }}
                  />

                  {/* Subtle glow */}
                  <div className="absolute inset-0 bg-army-arcade-yellow/30 blur-md scale-110" />
                </motion.div>
              </motion.div>
            </Link>


            {/* Right section with enhanced user menu */}
            <div className="flex items-center gap-3">
              {/* Notifications */}
              <NotificationBell />

              {/* Feedback Widget */}
              {!hideFeedbackWidget && (
                <div className="flex items-center gap-2">
                  <Button
                    variant="ghost"
                    onClick={handleDownloadHelpbook}
                    className="text-white hover:bg-white/20 dark:hover:bg-army-olive/30 border border-white/30 dark:border-army-arcade-yellow/30 bg-army-olive/20 dark:bg-army-forest/30"
                    title="Download EKAM Helpbook"
                  >
                    <BookOpen size={18} />
                    Helpbook
                  </Button>
                  <div className="relative">
                    <FeedbackWidget variant="compact" />
                  </div>
                </div>
              )}

              {/* DGIS Logo - static */}
              <div className="relative">
                <div className="relative w-16 h-16 rounded-full bg-gradient-to-br from-white/25 to-white/10 backdrop-blur-md border-black/40 flex items-center justify-center shadow-2xl overflow-hidden">
                  <div className="absolute inset-0 bg-gradient-to-br from-white/30 via-transparent to-transparent rounded-full" />
                  <Image
                    src="/Images/DGIS.jpg"
                    alt="DGIS Logo"
                    width={64}
                    height={64}
                    className="object-cover relative z-10 filter drop-shadow-lg rounded-full"
                  />
                </div>
              </div>

              {/* Theme Toggle Button */}
              <motion.div
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
              >
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={toggleTheme}
                  className="text-white hover:bg-white/20 dark:hover:bg-army-olive/30 border border-white/30 dark:border-army-arcade-yellow/30 bg-army-olive/20 dark:bg-army-forest/30"
                >
                  {theme === "light" ? <Moon size={20} /> : <Sun size={20} />}
                </Button>
              </motion.div>

              <div className="relative" ref={dropdownRef}>
                <motion.div
                  whileHover={{ scale: 1.05 }}
                  whileTap={{ scale: 0.95 }}
                >
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setIsDropdownOpen(!isDropdownOpen)}
                    className="text-white hover:bg-white/20 dark:hover:bg-army-olive/30 border border-white/30 dark:border-army-arcade-yellow/30 bg-army-olive/20 dark:bg-army-forest/30"
                  >
                    <User size={20} />
                  </Button>
                </motion.div>

                <AnimatePresence>
                  {isDropdownOpen && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.95, y: -10 }}
                      animate={{ opacity: 1, scale: 1, y: 0 }}
                      exit={{ opacity: 0, scale: 0.95, y: -10 }}
                      transition={{ duration: 0.2 }}
                      className="absolute right-0 mt-2 w-52 bg-white dark:bg-gray-900 backdrop-blur-sm rounded-lg border border-gray-200 dark:border-blue-400/30 shadow-2xl z-[99999] overflow-hidden"
                    >
                      {/* Dropdown header */}
                      {/* <div className="nav-solid-bg p-3 text-white">
                        <div className="flex items-center gap-2">
                          <Image
                            src="/Images/sudarshan-ai-logo-1.jpeg"
                            alt="EKAM AI Logo"
                            width={16}
                            height={16}
                            className="object-contain"
                          />
                          <span className="font-semibold text-sm">Officer Panel</span>
                        </div>
                      </div> */}

                      <div className="py-1 bg-white/98 dark:bg-gray-800/90">
                        <div className="border-t border-gray-200 dark:border-blue-400/30 my-1" />

                        <motion.button
                          whileHover={{
                            backgroundColor: "rgba(239, 68, 68, 0.1)",
                          }}
                          onClick={handleLogout}
                          className="flex items-center w-full px-4 py-3 text-sm text-red-700 dark:text-red-400 font-medium transition-colors hover:bg-red-50 dark:hover:bg-red-900/20"
                        >
                          <LogOut size={16} className="mr-3" />
                          <span>Logout</span>
                        </motion.button>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          </div>
        </div>

        {/* Enhanced bottom border decoration */}
        {/* <div className="absolute bottom-0 left-0 w-full h-1 bg-gradient-to-r from-blue-400/50 via-purple-400/70 to-blue-400/50" /> */}
      </header>

      {/* Feedback Modal for Logout */}
      <FeedbackModal
        isOpen={showLogoutFeedback}
        onClose={handleLogoutFeedbackClose}
        trigger="logout"
      />
    </motion.div>
  );
};

export default Topbar;