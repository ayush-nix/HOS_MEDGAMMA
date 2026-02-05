'use client';

import React from 'react';
import Topbar from './Topbar';
import { motion } from 'framer-motion';

interface DashboardLayoutProps {
  children: React.ReactNode;
  title: string;
  description?: string;
}

const DashboardLayout = ({ children, title }: DashboardLayoutProps) => {
  return (
    <div className="flex flex-col min-h-screen relative overflow-visible dark:bg-army-forest/10">
      <Topbar title={title} />

      <motion.main
        className="flex-1 min-h-fit py-2 px-4"
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.3 }}
      >
        <div className="container px-4 overflow-visible">
          <motion.div
            className="mb-2"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.5 }}
          >
            {/* {description && (
              <motion.div
                className="bg-white/90 backdrop-blur-sm rounded-lg p-4 mb-2 border border-army-olive/20 shadow-lg relative z-10"
                initial={{ scale: 0.95, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ delay: 0.6, duration: 0.4 }}
                whileHover={{ scale: 1.02, boxShadow: '0 12px 40px rgba(93, 122, 46, 0.15)' }}
              >
                <div className="flex items-center gap-3 mb-3">
                  <Shield className="w-6 h-6 text-army-forest" />
                  <span className="font-bold text-army-forest text-lg tracking-wide">
                    Mission Brief
                  </span>
                  <div className="ml-auto flex gap-1 opacity-70">
                    <Star className="w-4 h-4 text-army-copper" />
                    <Star className="w-3 h-3 text-army-copper" />
                  </div>
                </div>
                <p className="text-gray-700 leading-relaxed font-medium">{description}</p>
              </motion.div>
            )} */}
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.5, delay: 0.4 }}
            className="h-full"
          >
            {children}
          </motion.div>
        </div>
      </motion.main>

    </div>
  );
};

export default DashboardLayout;
