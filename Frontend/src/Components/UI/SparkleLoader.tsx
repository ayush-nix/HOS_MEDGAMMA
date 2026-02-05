"use client";

import { Sparkles } from "lucide-react";

type SparkleLoaderProps = {
  size?: number; // px for h & w
  colors?: string[]; // tailwind text colors (user-fed)
  delays?: number[]; // custom animation delays (ms)
};

export default function SparkleLoader({
  size = 12,
  colors = ["text-white-300", "text-white-400", "text-white-500"],
  delays,
}: SparkleLoaderProps) {
  return (
    <div className="flex items-center mr-2 space-x-2">
      {colors.map((color, i) => (
        <Sparkles
          key={i}
          className={`animate-ping ${color}`}
          style={{
            height: size,
            width: size,
            animationDelay: `${delays?.[i] ?? i * 200}ms`, // user-fed delay or default stagger
          }}
        />
      ))}
    </div>
  );
}