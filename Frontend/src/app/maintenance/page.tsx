"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import Image from "next/image";
import axios from "axios";
import { maintenanceStatus } from "@/lib/constants";

interface MaintenanceStatus {
  maintenance_mode: boolean;
  message: string;
  updated_by: string | null;
  updated_at: string | null;
}

const POLL_INTERVAL_MS = 30_000;

export default function MaintenancePage() {
  const router = useRouter();
  const [message, setMessage] = useState(
    "We are currently performing scheduled maintenance. Please check back shortly."
  );
  const [updatedBy, setUpdatedBy] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [dots, setDots] = useState(".");

  const checkStatus = useCallback(async () => {
    try {
      const res = await axios.get<MaintenanceStatus>(maintenanceStatus, {
        params: { _t: Date.now() },
        headers: { "Cache-Control": "no-cache", Pragma: "no-cache" },
      });

      const data = res.data;

      if (data.message) setMessage(data.message);
      if (data.updated_by) setUpdatedBy(data.updated_by);
      if (data.updated_at) setUpdatedAt(data.updated_at);

      if (!data.maintenance_mode) {
        router.push("/dashboard");
      }
    } catch {
      // Silent — keep showing the maintenance page
    }
  }, [router]);

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, POLL_INTERVAL_MS);
    return () => clearInterval(interval);
  }, [checkStatus]);

  useEffect(() => {
    const id = setInterval(() => {
      setDots((d) => (d.length >= 3 ? "." : d + "."));
    }, 600);
    return () => clearInterval(id);
  }, []);

  const formattedTime = updatedAt
    ? new Date(updatedAt).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        dateStyle: "medium",
        timeStyle: "short",
      })
    : null;

  return (
    <div className="min-h-screen bg-[#1a2a1a] flex flex-col items-center justify-center relative overflow-hidden px-4">
      {/* Subtle background pattern */}
      <div
        className="absolute inset-0 opacity-5"
        style={{
          backgroundImage: `repeating-linear-gradient(
            45deg,
            #4a5c2a 0px,
            #4a5c2a 1px,
            transparent 1px,
            transparent 40px
          )`,
        }}
      />

      {/* Glowing ring behind icon */}
      <div className="absolute w-96 h-96 rounded-full bg-[#b8860b]/5 blur-3xl" />

      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, ease: "easeOut" }}
        className="relative z-10 flex flex-col items-center text-center max-w-xl w-full"
      >
        {/* Logo / App name */}
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.1, duration: 0.5 }}
          className="mb-8"
        >
          <span className="text-[#b8860b] font-serif font-bold tracking-[0.3em] text-xl uppercase">
            EKAM AI
          </span>
          <div className="mt-1 h-px w-full bg-gradient-to-r from-transparent via-[#b8860b]/60 to-transparent" />
        </motion.div>

        <Image
          src="/Images/army-logo.png"
          alt="Maintenance"
          width={64}
          height={64}
          className="object-contain mb-4"
        />

        {/* Heading */}
        <motion.h1
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.5 }}
          className="text-3xl md:text-4xl font-bold font-serif text-white mb-2 tracking-wide"
        >
          System Maintenance
        </motion.h1>

        {/* Gold underline */}
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: 80 }}
          transition={{ delay: 0.5, duration: 0.6 }}
          className="h-0.5 bg-gradient-to-r from-[#b8860b] to-[#daa520] rounded-full mb-6"
        />

        {/* Message box */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4, duration: 0.5 }}
          className="bg-[#2a3a1a]/80 border border-[#b8860b]/30 rounded-xl px-6 py-5 mb-6 w-full backdrop-blur-sm"
        >
          <p className="text-[#d4c5a0] text-base leading-relaxed">{message}</p>
        </motion.div>

        {/* Metadata */}
        {(updatedBy || formattedTime) && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.6 }}
            className="flex flex-wrap justify-center gap-x-6 gap-y-1 mb-6 text-xs text-[#8a9a7a]"
          >
          </motion.div>
        )}

        {/* Polling indicator */}
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.8 }}
          className="text-xs text-[#8a9a7a]/70"
        >
          Checking status{dots}
        </motion.p>
      </motion.div>

      {/* Army-style rank stripes at the bottom */}
      <div className="absolute bottom-0 left-0 w-full h-1 bg-gradient-to-r from-[#4a5c2a] via-[#b8860b] to-[#4a5c2a] opacity-60" />
    </div>
  );
}
