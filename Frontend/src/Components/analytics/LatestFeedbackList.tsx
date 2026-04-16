"use client";

import { MessageSquare, Clock } from "lucide-react";

interface FeedbackItem {
  user_id: string;
  service_name: string;
  message: string;
  created_at: string;
  status: string;
}

interface Props {
  data: FeedbackItem[];
}

export function LatestFeedbackList({ data }: Props) {
  // Show last 10 feedbacks
  const displayed = data.slice(0, 10);

  return (
    <div className="w-full h-full min-h-[350px] p-6 rounded-2xl shadow-lg flex flex-col relative overflow-hidden border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="mb-4 flex-shrink-0">
        <h3 className="text-xl font-bold text-army-forest tracking-wider">LATEST FEEDBACK</h3>
        <p className="text-sm text-army-steel">Real-time user comments from active services</p>
      </div>

      {/* Fixed-height scroll container */}
      <div className="overflow-y-auto pr-1 space-y-3" style={{ maxHeight: "380px" }}>
        {displayed.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-army-steel">No feedback available.</div>
        ) : (
          displayed.map((fb, idx) => {
            const dateObj = new Date(fb.created_at);
            const timeStr = isNaN(dateObj.getTime()) ? "" : dateObj.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });

            return (
              <div key={idx} className="p-4 rounded-xl border border-army-olive/10 bg-army-olive/5 hover:bg-army-olive/10 transition-colors flex-shrink-0">
                <div className="flex justify-between items-start mb-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold tracking-wider bg-army-forest text-white uppercase">
                      {fb.service_name}
                    </span>
                    <span className="text-xs font-semibold text-army-steel">{fb.user_id}</span>
                  </div>
                  <div className="flex items-center gap-1 text-[10px] text-army-steel/70 font-medium">
                    <Clock className="w-3 h-3" />
                    {timeStr}
                  </div>
                </div>
                <div className="text-sm text-army-forest/90 flex gap-2 items-start mt-2">
                  <MessageSquare className="w-4 h-4 mt-0.5 text-army-gold shrink-0" />
                  <p className="leading-snug">&ldquo;{fb.message}&rdquo;</p>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
