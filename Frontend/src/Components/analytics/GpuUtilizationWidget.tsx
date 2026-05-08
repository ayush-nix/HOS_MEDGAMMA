"use client";

import { useMemo } from "react";
import { Cpu, ExternalLink } from "lucide-react";

const DEFAULT_GPU_EXTERNAL_URL = "https://ekam.army.mil/gpu-hot/";

export function GpuUtilizationWidget() {
  const externalDashboardUrl = useMemo(() => {
    const configuredExternalUrl = process.env.NEXT_PUBLIC_GPU_DASHBOARD_EXTERNAL_URL?.trim();
    return configuredExternalUrl || DEFAULT_GPU_EXTERNAL_URL;
  }, []);

  return (
    <div className="w-full p-6 rounded-2xl shadow-lg flex flex-col border border-army-olive/20 bg-white/95 backdrop-blur-md">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 mb-5">
        <div>
          <h3 className="text-lg font-bold text-army-forest tracking-widest uppercase">GPU Utilization</h3>
          <p className="text-xs text-army-steel mt-0.5">Live dashboard from the GPU host</p>
        </div>
        <a
          href={externalDashboardUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 text-xs px-3 py-2 rounded-lg border border-army-olive/30 text-army-forest font-semibold hover:bg-army-olive/10 transition-colors"
        >
          <Cpu className="w-4 h-4" />
          Open in new tab
        </a>
      </div>

      <div className="flex flex-col items-center justify-center gap-4 py-10 rounded-xl border border-army-olive/20 bg-army-olive/5">
        <ExternalLink className="w-10 h-10 text-army-olive/50" />
        <div className="text-center">
          <p className="text-sm font-semibold text-army-forest">Dashboard cannot be previewed here</p>
          <p className="text-xs text-army-steel mt-1">Due to browser security restrictions, the GPU dashboard cannot be embedded here.</p>
        </div>
        <a
          href={externalDashboardUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 text-xs px-4 py-2 rounded-lg bg-army-forest text-white font-semibold hover:bg-army-forest/90 transition-colors"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Click here to open the GPU Dashboard
        </a>
      </div>
    </div>
  );
}
