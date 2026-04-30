import React, { useState, useRef, useEffect } from "react";
import { Button } from "./Button";
import { Download, FileText, File, Loader2, ChevronDown } from "lucide-react";
import { toast } from "@/Hooks/useToast";
import { cn } from "@/lib/utils";
import {
  exportMarkdownViaBackend,
  getClientIp,
  sanitizeFilename,
  triggerBrowserDownload,
} from "@/lib/markdownExport";

export interface UnifiedChatMessage {
  id: string;
  type?: "question" | "answer";
  role?: "user" | "assistant";
  content: string | string[];
  timestamp: Date;
  sourceChunks?: string[];
  loading?: boolean;
}

interface ChatDownloadProps {
  messages: UnifiedChatMessage[];
  sessionTitle?: string;
  disabled?: boolean;
  className?: string;
  compact?: boolean;
}

const ChatDownload: React.FC<ChatDownloadProps> = ({
  messages,
  sessionTitle = "Chat Session",
  disabled = false,
  className = "",
  compact = false,
}) => {
  const [isGeneratingPDF, setIsGeneratingPDF] = useState(false);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [ip, setIp] = useState<string>("");
  const [dropdownPos, setDropdownPos] = useState({ top: 0, left: 0 });

  const completedMessages = messages.filter((msg) => !msg.loading);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  useEffect(() => {
    const loadIp = async () => {
      try {
        const resolvedIp = await getClientIp();
        setIp(resolvedIp);
      } catch {
      }
    };
    void loadIp();
  }, []);

  const formatMessageContent = (content: string | string[]): string => {
    if (Array.isArray(content)) {
      return content.join('\n');
    }
    return content;
  };

  const getMessageRole = (message: UnifiedChatMessage): 'user' | 'assistant' => {
    if (message.type === "question") return "user";
    if (message.type === "answer") return "assistant";
    if (message.role) return message.role;
    return "user";
  };

  const formatTimestamp = (timestamp: Date): string => {
    return timestamp.toLocaleString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  };

  const generateMarkdownContent = (): string => {
    if (completedMessages.length === 0) {
      return "No messages to export.";
    }

    let content = `# ${sessionTitle}\n\n`;
    content += `> **Date:** ${new Date().toLocaleString()}  \n`;
    content += `> **Messages:** ${completedMessages.length}\n\n`;
    content += "---\n\n";

    completedMessages.forEach((message) => {
      const role = getMessageRole(message);
      const isUser = role === "user";
      const roleIcon = isUser ? "🗣️" : "🤖";
      const roleLabel = isUser ? "You" : "Assistant";
      const timestamp = formatTimestamp(message.timestamp);
      const messageContent = formatMessageContent(message.content);

      content += `### ${roleIcon} ${roleLabel}\n\n`;
      content += `*${timestamp}*\n\n`;
      content += `${messageContent}\n\n`;

      if (message.sourceChunks && message.sourceChunks.length > 0) {
        content += `#### Sources\n\n`;
        message.sourceChunks.forEach((source, i) => {
          content += `${i + 1}. ${source}\n`;
        });
        content += "\n";
      }
      content += "---\n\n";
    });

    return content;
  };

  const generateTextContent = (): string =>
    generateMarkdownContent().replace(/[#*_`>-]/g, "").replace(/\n{3,}/g, "\n\n");

  const downloadAsText = () => {
    try {
      const content = generateTextContent();
      const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);

      const link = document.createElement("a");
      link.href = url;
      link.download = `${sanitizeFilename(sessionTitle)}_${new Date().toISOString().split("T")[0]}.txt`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);

      setIsDropdownOpen(false);
      toast({
        title: "Downloaded Successfully",
        description: "Chat exported as text file",
      });
    } catch {
      toast({
        title: "Download Failed",
        description: "Could not export chat as text",
        variant: "destructive",
      });
    }
  };

  const downloadAsPDF = async () => {
    try {
      setIsGeneratingPDF(true);
      const blob = await exportMarkdownViaBackend({
        markdown: generateMarkdownContent(),
        title: sessionTitle,
        format: "pdf",
        sourceIp: ip || undefined,
      });
      triggerBrowserDownload(
        blob,
        `${sanitizeFilename(sessionTitle)}_${new Date().toISOString().split("T")[0]}.pdf`,
      );
      setIsDropdownOpen(false);
      toast({
        title: "Downloaded Successfully",
        description: "Chat exported as PDF file",
      });
    } catch {
      toast({
        title: "Download Failed",
        description: "Could not export chat as PDF",
        variant: "destructive",
      });
    } finally {
      setIsGeneratingPDF(false);
    }
  };


  const hasMessages = completedMessages.length > 0;
  const dropdownWidth = 120;

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      <Button
        variant={compact ? "ghost" : "outline"}
        size="sm"
        onClick={() => {
          if (!isDropdownOpen && dropdownRef.current) {
            const rect = dropdownRef.current.getBoundingClientRect();
            const preferredLeft = compact ? rect.right - dropdownWidth : rect.left;
            const maxLeft = window.innerWidth - dropdownWidth - 8;
            setDropdownPos({
              top: rect.bottom + 4,
              left: Math.max(8, Math.min(preferredLeft, maxLeft)),
            });
          }
          setIsDropdownOpen(!isDropdownOpen);
        }}
        disabled={disabled || !hasMessages || isGeneratingPDF}
        className={cn(
          "flex items-center gap-1",
          compact && "h-6 w-6 rounded-md p-0 hover:bg-muted"
        )}
        title="Download chat"
        aria-label="Download chat"
      >
        {isGeneratingPDF ? (
          compact ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <>
              <Loader2 className="h-3 w-3 animate-spin" />
              Generating...
            </>
          )
        ) : (
          <>
            <Download className={cn(compact ? "h-3 w-3" : "h-3 w-3")} />
            {!compact && (
              <ChevronDown className={cn(
                "h-3 w-3 transition-transform",
                isDropdownOpen && "rotate-180"
              )} />
            )}
          </>
        )}
      </Button>

      {isDropdownOpen && (
        <div className="fixed bg-popover border border-border rounded-md shadow-lg z-[9999] min-w-[120px]" style={{ top: dropdownPos.top, left: dropdownPos.left }}>
          <div className="py-1">
            <button
              onClick={downloadAsText}
              disabled={disabled || !hasMessages}
              className="flex items-center gap-2 w-full px-3 py-2 text-sm hover:bg-accent hover:text-accent-foreground transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <FileText className="h-3 w-3" />
              As Text
            </button>
            <button
              onClick={downloadAsPDF}
              disabled={disabled || !hasMessages || isGeneratingPDF}
              className="flex items-center gap-2 w-full px-3 py-2 text-sm hover:bg-accent hover:text-accent-foreground transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <File className="h-3 w-3" />
              As PDF
            </button>

          </div>
        </div>
      )}
    </div>
  );
};

export default ChatDownload;
