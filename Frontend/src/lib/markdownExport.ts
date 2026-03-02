import axios from "axios";
import { exportMarkdownDocument } from "@/lib/constants";

export type ExportFormat = "pdf" | "docx";

export const sanitizeFilename = (value: string): string =>
  (value || "export").replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 80) || "export";

export const getClientIp = async (): Promise<string> => {
  const cached = localStorage.getItem("ip");
  if (cached) return cached;
  const res = await fetch("/api/ip", { credentials: "include" });
  const ip = await res.text();
  localStorage.setItem("ip", ip);
  return ip;
};

export const triggerBrowserDownload = (
  blob: Blob,
  filename: string,
): void => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
};

export const exportMarkdownViaBackend = async (params: {
  markdown: string;
  title: string;
  format: ExportFormat;
  sourceIp?: string;
}): Promise<Blob> => {
  const response = await axios.post(
    exportMarkdownDocument,
    {
      markdown: params.markdown,
      title: params.title,
      format: params.format,
      source_ip: params.sourceIp,
    },
    {
      withCredentials: true,
      responseType: "blob",
    },
  );
  return response.data as Blob;
};



