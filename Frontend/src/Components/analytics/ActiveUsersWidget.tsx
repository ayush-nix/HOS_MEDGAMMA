"use client";

import { useEffect, useState, useRef } from "react";
import axios from "axios";
import { Users, UserCheck } from "lucide-react";
import { useIsVisible } from "@/Hooks/useIsVisible";
import { getCurrentlyActiveUsers } from "@/lib/constants";

export function ActiveUsersWidget() {
  const [activeUsers, setActiveUsers] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [ref, isVisible] = useIsVisible<HTMLDivElement>({ threshold: 0.3 });

  useEffect(() => {
    if (!isVisible) return;
    // Determine WebSocket protocol based on page protocol
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/api/v1/auth/ws/presence`;
    
    let socket: WebSocket | null = null;
    let reconnectTimeout: NodeJS.Timeout;
    let wsConnected = false;
    let isComponentMounted = true;

    const connect = () => {
      if (!isComponentMounted) return;
      
      console.log("Connecting to presence WebSocket...");
      socket = new WebSocket(wsUrl);
      
      socket.onopen = () => {
        if (!isComponentMounted) {
          socket?.close();
          return;
        }
        console.log("Presence WebSocket connected successfully");
        wsConnected = true;
        setLoading(false);
      };

      socket.onmessage = (event) => {
        if (!isComponentMounted) return;
        try {
          const data = JSON.parse(event.data);
          if (data.active_users) {
            console.log("Received active users update:", data.active_users);
            setActiveUsers(data.active_users);
          }
        } catch (err) {
          console.error("Failed to parse presence data", err);
        }
      };

      socket.onclose = (event) => {
        const reason = event.wasClean ? "cleanly" : "abnormally";
        console.log(`Presence WebSocket disconnected ${reason}. Code: ${event.code}, Reason: ${event.reason || "none"}`);
        wsConnected = false;
        
        // Only reconnect if the component is still mounted and it wasn't a normal closure
        if (isComponentMounted && event.code !== 1000) {
          console.log("Attempting tactical reconnection in 3s...");
          reconnectTimeout = setTimeout(connect, 3000);
        }
      };

      socket.onerror = (err) => {
        if (!isComponentMounted) return;
        // Browsers hide error details for security, but we can log that it occurred.
        console.error("Presence WebSocket security/network error detected.");
        wsConnected = false;
        
        // Fall back to REST API if WebSocket fails
        if (!wsConnected) {
          console.log("WebSocket persistent link failed, falling back to REST poll");
          fetchActiveUsersViaREST();
        }
      };
    };

    const fetchActiveUsersViaREST = async () => {
      if (!isComponentMounted) return;
      try {
        const response = await axios.get(getCurrentlyActiveUsers, { 
          withCredentials: true 
        });
        if (isComponentMounted) {
          setActiveUsers(response.data.active_users || []);
          setLoading(false);
        }
      } catch (err) {
        console.error("Failed to fetch active users via REST", err);
        if (isComponentMounted) setLoading(false);
      }
    };

    connect();

    return () => {
      isComponentMounted = false;
      if (socket) {
        // Use code 1000 to indicate a normal closure
        socket.close(1000, "Component unmounting");
      }
      clearTimeout(reconnectTimeout);
    };
  }, [isVisible]);

  const displayedUsers = activeUsers.slice(0, 4);
  const remainingCount = activeUsers.length - displayedUsers.length;

  return (
    <div ref={ref} className="w-full min-h-[400px] p-6 rounded-2xl shadow-lg flex flex-col border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="flex justify-between items-start mb-5">
        <div>
          <h3 className="text-lg font-bold text-army-forest tracking-widest uppercase flex items-center gap-2">
            <Users size={20} className="text-army-olive" />
            Currently Online
          </h3>
          <p className="text-xs text-army-steel mt-0.5">Real-time personnel presence</p>
        </div>
        <div className="bg-army-olive/10 px-3 py-1 rounded-full flex items-center gap-1.5 border border-army-olive/20">
          <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
          <span className="text-[10px] font-bold text-army-forest uppercase tracking-wider">{activeUsers.length} Active</span>
        </div>
      </div>

      <div className="flex-1 overflow-hidden flex flex-col">
        {loading ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-3">
            <div className="w-8 h-8 border-2 border-army-olive/30 border-t-army-olive rounded-full animate-spin" />
            <p className="text-xs text-army-steel animate-pulse">Establishing tactical link...</p>
          </div>
        ) : activeUsers.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center opacity-40 grayscale">
            <Users size={48} className="text-army-steel mb-3" />
            <p className="text-sm italic text-army-steel">No active personnel detected.</p>
          </div>
        ) : (
          <div className="flex-1 overflow-y-auto pr-2 custom-scrollbar max-h-[300px]">
            <div className="space-y-2">
              {displayedUsers.map((email, idx) => (
                <div 
                  key={idx}
                  className="flex items-center gap-3 p-3 rounded-xl bg-gradient-to-r from-army-forest/5 to-transparent border border-army-forest/5 hover:border-army-forest/10 transition-colors"
                >
                  <div className="w-8 h-8 rounded-lg bg-army-forest text-white flex items-center justify-center shadow-md">
                    <UserCheck size={16} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-bold text-army-forest truncate">{email}</p>
                    <p className="text-[10px] text-army-steel font-medium uppercase tracking-tighter">Status: Active Service</p>
                  </div>
                </div>
              ))}
              
              {remainingCount > 0 && (
                <div className="p-3 rounded-xl bg-army-olive/5 border border-dashed border-army-olive/20 text-center">
                  <p className="text-xs font-bold text-army-olive uppercase tracking-widest">
                    and {remainingCount} more
                  </p>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
      
      <div className="mt-4 pt-4 border-t border-army-olive/10">
        <div className="text-[10px] text-center text-army-steel font-medium uppercase tracking-widest opacity-60 flex items-center justify-center gap-2">
          <div className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" />
          Live Strategic Presence Monitoring
        </div>
      </div>
    </div>
  );
}
