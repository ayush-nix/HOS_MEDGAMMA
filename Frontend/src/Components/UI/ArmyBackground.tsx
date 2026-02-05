'use client';

import React from 'react';
import { motion } from 'framer-motion';

interface ArmyBackgroundProps {
  children: React.ReactNode;
  variant?: 'default' | 'pattern' | 'minimal';
}

const ArmyBackground: React.FC<ArmyBackgroundProps> = ({ children, variant = 'default' }) => {
  const floatingElements = Array.from({ length: 8 }, (_, i) => ({
    id: i,
    delay: i * 0.5,
    duration: 4 + Math.random() * 2,
    x: Math.random() * 100,
    y: Math.random() * 100,
  }));

  const renderBackground = () => {
    switch (variant) {
      case 'pattern':
        return (
          <div className="fixed inset-0 -z-10">
            <div className="army-background absolute inset-0" />
            <div className="army-pattern absolute inset-0" />
            {/* Animated geometric patterns */}
            <svg className="absolute inset-0 w-full h-full opacity-10" viewBox="0 0 100 100">
              <defs>
                <pattern id="armyPattern" x="0" y="0" width="10" height="10" patternUnits="userSpaceOnUse">
                  <motion.circle
                    cx="5"
                    cy="5"
                    r="1"
                    fill="var(--army-gold)"
                    animate={{ opacity: [0.3, 0.8, 0.3] }}
                    transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
                  />
                </pattern>
              </defs>
              <rect width="100%" height="100%" fill="url(#armyPattern)" />
            </svg>
          </div>
        );
      
      case 'minimal':
        return (
          <div className="fixed inset-0 -z-10">
            {/* Base army themed gradient */}
            <div className="absolute inset-0 bg-gradient-to-br from-green-50 via-amber-50/30 to-stone-50" />
            
            {/* Subtle army pattern overlay */}
            <div className="absolute inset-0 opacity-5">
              <svg className="w-full h-full" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice">
                <defs>
                  <pattern id="armyMinimalPattern" x="0" y="0" width="20" height="20" patternUnits="userSpaceOnUse">
                    <circle cx="10" cy="10" r="1" fill="var(--army-olive)" opacity="0.3" />
                    <polygon points="10,5 12,8 10,11 8,8" fill="var(--army-copper)" opacity="0.2" />
                  </pattern>
                </defs>
                <rect width="100%" height="100%" fill="url(#armyMinimalPattern)" />
              </svg>
            </div>
            
            {/* Subtle animated gradient overlay */}
            <motion.div 
              className="absolute inset-0"
              animate={{ 
                background: [
                  "radial-gradient(circle at 20% 50%, rgba(93, 122, 46, 0.02), transparent 50%)",
                  "radial-gradient(circle at 80% 50%, rgba(184, 134, 11, 0.02), transparent 50%)",
                  "radial-gradient(circle at 50% 20%, rgba(45, 74, 31, 0.02), transparent 50%)",
                  "radial-gradient(circle at 20% 50%, rgba(93, 122, 46, 0.02), transparent 50%)"
                ]
              }}
              transition={{ duration: 20, repeat: Infinity, ease: "easeInOut" }}
            />
            
            {/* Subtle texture overlay */}
            <div className="absolute inset-0 opacity-[0.015]">
              <div 
                className="w-full h-full"
                style={{
                  backgroundImage: `url("data:image/svg+xml,%3Csvg       
                  width='4' height='4' viewBox='0 0 4 4'%3E%3Cpath fill='%235D7A2E' fill-opacity='0.5' d='M1,3h1v1H1V3zm2-2h1v1H3V1z'%3E%3C/path%3E%3C/svg%3E")`,
                  backgroundRepeat: 'repeat'
                }}
              />
            </div>
          </div>
        );
      
      default:
        return (
          <div className="fixed inset-0 -z-10 overflow-hidden">
            {/* Main animated background */}
            <div className="army-background absolute inset-0" />
            
            {/* Floating army elements */}
            {floatingElements.map((element) => (
              <motion.div
                key={element.id}
                className="absolute w-4 h-4 opacity-20"
                style={{
                  left: `${element.x}%`,
                  top: `${element.y}%`,
                }}
                animate={{
                  y: [0, -30, 0],
                  x: [0, 15, 0],
                  rotate: [0, 180, 360],
                  scale: [1, 1.2, 1],
                }}
                transition={{
                  duration: element.duration,
                  repeat: Infinity,
                  delay: element.delay,
                  ease: "easeInOut",
                }}
              >
                {/* Army Star */}
                <svg viewBox="0 0 24 24" fill="currentColor" className="w-full h-full text-army-olive/30">
                  <path d="M12 2L15.09 8.26L22 9L17 14L18.18 21L12 17.77L5.82 21L7 14L2 9L8.91 8.26L12 2Z" />
                </svg>
              </motion.div>
            ))}
            
            {/* Army emblems floating */}
            {Array.from({ length: 4 }, (_, i) => (
              <motion.div
                key={`emblem-${i}`}
                className="absolute opacity-5"
                style={{
                  left: `${20 + i * 20}%`,
                  top: `${10 + i * 20}%`,
                }}
                animate={{
                  rotate: [0, 360],
                  scale: [0.8, 1.2, 0.8],
                }}
                transition={{
                  duration: 8 + i * 2,
                  repeat: Infinity,
                  ease: "linear",
                }}
              >
                {/* Indian Army Emblem Simplified */}
                <svg width="60" height="60" viewBox="0 0 100 100" className="text-army-olive/20">
                  <circle cx="50" cy="50" r="45" fill="none" stroke="currentColor" strokeWidth="2" />
                  <circle cx="50" cy="50" r="35" fill="none" stroke="currentColor" strokeWidth="1.5" />
                  <circle cx="50" cy="50" r="25" fill="none" stroke="currentColor" strokeWidth="1" />
                  <path d="M30 50 L50 30 L70 50 L50 70 Z" fill="currentColor" opacity="0.3" />
                  <circle cx="50" cy="50" r="8" fill="currentColor" />
                </svg>
              </motion.div>
            ))}

            {/* Subtle border accents */}
            <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-army-olive/20 to-transparent" />
            <div className="absolute bottom-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-army-olive/20 to-transparent" />
            
            {/* Enhanced gradient overlay for better readability */}
            <div className="absolute inset-0 bg-gradient-to-b from-white/40 via-white/50 to-white/40" />
            <div className="absolute inset-0 bg-gradient-to-r from-white/20 via-white/30 to-white/20" />
          </div>
        );
    }
  };

  return (
    <>
      {renderBackground()}
      <div className="relative z-10">
        {children}
      </div>
    </>
  );
};

export default ArmyBackground;
