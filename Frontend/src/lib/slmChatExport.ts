import {
  exportMarkdownViaBackend,
  getClientIp,
  sanitizeFilename,
  triggerBrowserDownload,
} from "@/lib/markdownExport";
import type { SLMSession } from "@/lib/stores/slmChatStore";

const formatTimestamp = (ts: Date | string): string => {
  const d = ts instanceof Date ? ts : new Date(ts);
  return d.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
};

/**
 * Convert an SLMSession into a markdown document the backend's
 * /api/backend/export/markdown endpoint can render to PDF/DOCX. Mirrors the
 * shape used by the LLM chatbot's ChatDownload so output styling is consistent.
 */
export const slmSessionToMarkdown = (session: SLMSession): string => {
  const completed = session.messages.filter((m) => !m.loading);
  if (completed.length === 0) return `# ${session.title}\n\n*(empty chat)*\n`;

  let md = `# ${session.title}\n\n`;
  md += `> **Date:** ${new Date(session.updatedAt).toLocaleString()}  \n`;
  md += `> **Messages:** ${completed.length}\n\n---\n\n`;

  completed.forEach((m) => {
    const isUser = m.role === "user";
    const icon = isUser ? "🗣️" : "🤖";
    const label = isUser ? "You" : "Assistant";
    md += `### ${icon} ${label}\n\n`;
    md += `*${formatTimestamp(m.timestamp)}*\n\n`;
    md += `${m.content}\n\n---\n\n`;
  });

  return md;
};

/**
 * One-shot helper: build markdown, hit the export endpoint, trigger the
 * browser save dialog. Caller is responsible for try/catch + toast.
 */
export const downloadSLMSessionAsPdf = async (session: SLMSession): Promise<void> => {
  let ip = "";
  try {
    ip = await getClientIp();
  } catch {
    /* non-fatal — endpoint accepts missing source_ip */
  }
  const blob = await exportMarkdownViaBackend({
    markdown: slmSessionToMarkdown(session),
    title: session.title || "Chat Session",
    format: "pdf",
    sourceIp: ip || undefined,
  });
  triggerBrowserDownload(
    blob,
    `${sanitizeFilename(session.title || "chat")}_${new Date().toISOString().split("T")[0]}.pdf`,
  );
};
