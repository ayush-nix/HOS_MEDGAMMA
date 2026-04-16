"use client";

import { useMemo } from "react";
import { Users, Zap } from "lucide-react";

interface Props {
  totalUsers: number;
  totalQueries: number;
}

export function SummaryCards({ totalUsers, totalQueries }: Props) {
  const cards = useMemo(
    () => [
      {
        title: "Total Registered Users",
        value: totalUsers.toLocaleString(),
        icon: Users,
        iconColor: "text-army-gold",
        bgColor: "bg-army-gold/10",
      },
      {
        title: "Total AI Queries (Till date)",
        value: totalQueries.toLocaleString(),
        icon: Zap,
        iconColor: "text-army-olive",
        bgColor: "bg-army-olive/10",
      },
    ],
    [totalUsers, totalQueries]
  );

  return (
    <div className="flex flex-row flex-nowrap gap-3 mb-3.5 w-full">
      {cards.map((card, idx) => {
        const Icon = card.icon;
        return (
          <div 
            key={idx}
            className="flex-1 px-4 py-3 rounded-lg shadow-sm flex flex-wrap md:flex-nowrap items-center justify-center gap-2.5 border border-army-olive/20 bg-white/95 whitespace-nowrap"
          >
            <div className={`p-1.5 rounded-md ${card.bgColor}`}>
              <Icon className={`w-4 h-4 ${card.iconColor}`} />
            </div>
            <span className="text-xs md:text-[13px] font-semibold text-army-steel uppercase tracking-wide truncate">{card.title}</span>
            <span className="hidden md:inline text-xs md:text-[13px] text-army-steel/50">:</span>
            <span className="text-sm md:text-lg font-bold text-army-forest">{card.value}</span>
          </div>
        );
      })}
    </div>
  );
}
