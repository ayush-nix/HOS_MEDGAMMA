"use client";

import React, {
  memo,
  useCallback,
  useDeferredValue,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import axios, { AxiosError } from "axios";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeRaw from "rehype-raw";
import { Bot, Send, User, Plus, Copy, Check, Sparkles } from "lucide-react";

import { Button } from "@/Components/UI/Button";
import { Textarea } from "@/Components/UI/TextArea";
import { ScrollArea } from "@/Components/UI/scroll-area";
import ChatLoader from "@/Components/UI/ChatLoader";
import { toast } from "@/Hooks/useToast";
import { cn, sessionLoggedOut } from "@/lib/utils";
import { useRouter } from "next/navigation";
import { clampTextInput } from "@/lib/utilityHelpers";
import {
  slmHistory,
  slmNewChat,
  slmQuery,
  slmQueryStream,
} from "@/lib/constants";
import {
  SLMMessage,
  SLMSession,
  SLMType,
  useSLMChatStore,
} from "@/lib/stores/slmChatStore";
import SLMHistorySidebar from "@/Components/UI/SLM/SLMHistorySidebar";

interface SLMChatProps {
  slmType: SLMType;
  slmLabel: string;
  description?: string;
  suggestions?: string[];
}

interface HistoryChat {
  chat_id: string;
  title?: string;
  messages: Array<{
    role: "user" | "assistant";
    content: string;
    ts?: string;
    meta?: Record<string, unknown>;
  }>;
  created_at: string;
  updated_at: string;
}

const DEFAULT_SUGGESTIONS: Record<SLMType, string[]> = {
  procurement: [
    "Draft an RFP for 50 laptops",
    "Explain the difference between RFI and EOI",
    "What clauses are mandatory in an SOC?",
    "Summarise the DPP 2020 procurement categories",
  ],
  staffcollege: [
    "Explain the 'Del fwd Principle'?",
    "What do you understand by Compo Repair Gps(crg)?",
    "What are the 'A' services/duties?",
    "What are the principles of MED EVAC of CAS?",
  ],
  militarylaw: [
    "What is an army order?",
    "When was army law created?",
    "What should be done if an officer is found intoxicated during duty?",
    "What is court of enquiry?",
  ],
  asaan: [
    "What is the name of fund created for Agniveers under Agneepath scheme?",
    "What is the interest rate applicable to Agniveer corpus fund?",
    "What is the form in which a nomination has to be made by the subscriber?",
    "What is the name of package given to Agniveers under Agniveer corpus fund?",
  ],
  "hospital-chat": [
    "Show admission trends for the last 6 months",
    "What are the most common diagnoses this quarter?",
    "Compare department-wise bed occupancy rates",
    "List top reasons for emergency admissions",
  ],
};

const formatTime = (date: Date) =>
  date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

const SLM_INPUT_MAX_CHARS = 3000;

interface MessageBubbleProps {
  message: SLMMessage;
  copied: boolean;
  onCopy: (id: string, content: string) => void;
}

const AssistantMarkdown: React.FC<{ content: string }> = memo(({ content }) => {
  // Defer markdown parsing work so typing/scroll stay smooth even when the
  // final answer is very long; React schedules the heavy re-render at a lower
  // priority, keeping the main thread responsive.
  const deferred = useDeferredValue(content);
  return (
    <div className="prose prose-sm max-w-none dark:prose-invert">
      <div className="markdown-content">
        <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeRaw]}>
          {deferred}
        </ReactMarkdown>
      </div>
    </div>
  );
});
AssistantMarkdown.displayName = "AssistantMarkdown";

const MessageBubbleImpl: React.FC<MessageBubbleProps> = ({
  message,
  copied,
  onCopy,
}) => {
  const content = String(message.content || "");

  return (
    <div
      className={cn(
        "flex gap-3 mb-6",
        message.role === "user" ? "justify-end" : "justify-start",
      )}
    >
      {message.role === "assistant" && (
        <div className="flex-shrink-0 w-10 h-10 rounded-full bg-gradient-to-br from-army-olive to-army-forest flex items-center justify-center shadow-md">
          <Bot size={20} className="text-white" />
        </div>
      )}

      <div
        className={cn(
          "max-w-[85%] rounded-xl p-4 relative shadow-sm",
          message.role === "user"
            ? "bg-gradient-to-r from-army-olive to-army-forest text-white"
            : message.isError
              ? "bg-red-50 dark:bg-red-950/30 text-red-900 dark:text-red-100 border-2 border-red-200 dark:border-red-800"
              : "bg-card text-card-foreground border border-border/50",
        )}
      >
        {message.loading && !content ? (
          <ChatLoader />
        ) : message.role === "assistant" ? (
          // Stream straight into ReactMarkdown — partial content is parsed
          // every frame. rAF coalescing (≤60 fps), useDeferredValue, and
          // React.memo keep this smooth without falling back to plain text.
          <AssistantMarkdown content={content} />
        ) : (
          <p className="text-sm leading-relaxed font-medium whitespace-pre-wrap break-words">
            {content}
          </p>
        )}

        <div className="flex items-center justify-between mt-2">
          <p
            className={cn(
              "text-xs",
              message.role === "user"
                ? "text-white/70"
                : "text-muted-foreground",
            )}
          >
            {formatTime(message.timestamp)}
          </p>
          {message.role === "assistant" && !message.loading && content && (
            <Button
              variant="ghost"
              size="sm"
              className="h-6 px-2 hover:bg-muted-foreground/10 text-muted-foreground hover:text-foreground"
              onClick={() => onCopy(message.id, content)}
            >
              <span className="text-xs mr-1">Copy</span>
              {copied ? (
                <Check size={10} className="text-green-600" />
              ) : (
                <Copy size={10} />
              )}
            </Button>
          )}
        </div>
      </div>

      {message.role === "user" && (
        <div className="flex-shrink-0 w-10 h-10 rounded-full bg-gradient-to-r from-slate-100 to-slate-200 dark:from-slate-700 dark:to-slate-800 flex items-center justify-center shadow-md">
          <User size={20} className="text-slate-600 dark:text-slate-300" />
        </div>
      )}
    </div>
  );
};

// Custom equality: only re-render the bubble that actually changed.
// All other message bubbles are shared-ref and skip re-render entirely,
// even during a hot token stream.
const MessageBubble = memo(MessageBubbleImpl, (a, b) => {
  if (a.copied !== b.copied) return false;
  if (a.onCopy !== b.onCopy) return false;
  const m1 = a.message;
  const m2 = b.message;
  return (
    m1.id === m2.id &&
    m1.content === m2.content &&
    m1.loading === m2.loading &&
    m1.isError === m2.isError &&
    m1.role === m2.role
  );
});
MessageBubble.displayName = "MessageBubble";

const SLMChat: React.FC<SLMChatProps> = ({
  slmType,
  slmLabel,
  description,
  suggestions,
}) => {
  const router = useRouter();
  const {
    getSlice,
    setSessions,
    createSession,
    addMessage,
    updateMessage,
    setSessionLoading,
  } = useSLMChatStore();

  const slice = getSlice(slmType);
  const currentSession: SLMSession | null = useMemo(
    () => slice.sessions.find((s) => s.id === slice.currentSessionId) ?? null,
    [slice.sessions, slice.currentSessionId],
  );

  const [input, setInput] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  // Tracks which chat sessions currently have an in-flight stream. Kept as a
  // ref so turning a switch on/off doesn't force a re-render by itself — we
  // rely on `currentSession?.isLoading` (stored per-session in Zustand) for
  // UI reactivity, and use this ref as the source of truth for guard logic
  // inside callbacks where stale closures would otherwise lie to us.
  const streamingIdsRef = useRef<Set<string>>(new Set());
  const isCurrentBusy = Boolean(currentSession?.isLoading);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollRootRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const historyLoadedRef = useRef(false);

  const getViewport = useCallback((): HTMLElement | null => {
    const root = scrollRootRef.current;
    if (!root) return null;
    return root.querySelector<HTMLElement>("[data-radix-scroll-area-viewport]");
  }, []);

  const scrollToBottom = useCallback(
    (smooth = true) => {
      const vp = getViewport();
      if (vp) {
        vp.scrollTo({
          top: vp.scrollHeight,
          behavior: smooth ? "smooth" : "auto",
        });
      } else {
        messagesEndRef.current?.scrollIntoView({
          behavior: smooth ? "smooth" : "auto",
          block: "nearest",
        });
      }
    },
    [getViewport],
  );

  useEffect(() => {
    if (!textareaRef.current) return;
    const el = textareaRef.current;
    el.style.height = "auto";
    const maxHeight = 160;
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [input]);

  const toSessions = useCallback((chats: HistoryChat[]): SLMSession[] => {
    return chats.map((c) => {
      const created = new Date(c.created_at);
      const messages: SLMMessage[] = (c.messages || []).map((m, idx) => ({
        id: `${c.chat_id}-${idx}`,
        role: m.role,
        content: String(m.content || ""),
        timestamp: m.ts
          ? new Date(m.ts)
          : new Date(created.getTime() + idx * 1000),
        meta: m.meta,
      }));
      return {
        id: c.chat_id,
        title: c.title || "New Chat",
        messages,
        createdAt: created,
        updatedAt: new Date(c.updated_at),
      };
    });
  }, []);

  useEffect(() => {
    if (historyLoadedRef.current) return;
    historyLoadedRef.current = true;
    (async () => {
      try {
        const res = await axios.get(slmHistory(slmType), {
          withCredentials: true,
        });
        const data = res.data as { chats: HistoryChat[] };
        const sessions = toSessions(data.chats || []);
        setSessions(slmType, sessions);
      } catch (err: unknown) {
        if (err instanceof AxiosError && err.response?.status === 401) {
          sessionLoggedOut(err, toast, router);
          return;
        }
        toast({
          title: `Failed to load ${slmLabel} history`,
          description:
            err instanceof Error ? err.message : "An unknown error occurred",
          variant: "destructive",
        });
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slmType]);

  const handleNewChat = useCallback(async () => {
    try {
      const res = await axios.post(slmNewChat(slmType), null, {
        withCredentials: true,
      });
      const chat_id: string = res.data.chat_id;
      createSession(slmType, chat_id);
    } catch (err: unknown) {
      if (err instanceof AxiosError && err.response?.status === 401) {
        sessionLoggedOut(err, toast, router);
        return;
      }
      toast({
        title: "Failed to start new chat",
        description:
          err instanceof Error ? err.message : "An unknown error occurred",
        variant: "destructive",
      });
    }
  }, [slmType, createSession, router]);

  const ensureSession = useCallback(async (): Promise<string | null> => {
    if (slice.currentSessionId) return slice.currentSessionId;
    try {
      const res = await axios.post(slmNewChat(slmType), null, {
        withCredentials: true,
      });
      const chat_id: string = res.data.chat_id;
      createSession(slmType, chat_id);
      return chat_id;
    } catch (err: unknown) {
      if (err instanceof AxiosError && err.response?.status === 401) {
        sessionLoggedOut(err, toast, router);
      } else {
        toast({
          title: "Failed to start chat",
          description:
            err instanceof Error ? err.message : "An unknown error occurred",
          variant: "destructive",
        });
      }
      return null;
    }
  }, [slice.currentSessionId, slmType, createSession, router]);

  const streamResponse = useCallback(
    async (sessionId: string, prompt: string, assistantMsgId: string) => {
      const res = await fetch(slmQueryStream(slmType), {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: sessionId, prompt }),
      });

      if (!res.ok || !res.body) {
        if (res.status === 401) {
          sessionLoggedOut({ status: 401 }, toast, router);
          return;
        }
        const fallback = await axios.post(
          slmQuery(slmType),
          { chat_id: sessionId, prompt },
          { withCredentials: true },
        );
        const answer = String(fallback.data?.answer || "");
        updateMessage(slmType, sessionId, assistantMsgId, {
          content: answer,
          loading: false,
          meta: fallback.data?.meta,
        });
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let accumulated = "";
      let finalMeta: Record<string, unknown> | undefined;

      // rAF-coalesced flush: we may receive many tokens in a single tick but
      // only push ONE React update per animation frame (~16ms). This caps the
      // re-render rate at 60 FPS regardless of how fast the server streams.
      let rafId: number | null = null;
      let pendingContent = "";
      const flush = () => {
        rafId = null;
        updateMessage(slmType, sessionId, assistantMsgId, {
          content: pendingContent,
          loading: true, // stay "streaming" until we receive 'done' / 'error'
        });
      };
      const scheduleFlush = () => {
        if (rafId === null) {
          rafId = requestAnimationFrame(flush);
        }
      };
      const cancelFlush = () => {
        if (rafId !== null) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
      };

      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          let separatorIdx;
          while ((separatorIdx = buffer.indexOf("\n\n")) !== -1) {
            const rawEvent = buffer.slice(0, separatorIdx);
            buffer = buffer.slice(separatorIdx + 2);
            if (!rawEvent.trim()) continue;

            const lines = rawEvent.split("\n");
            let eventName = "message";
            const dataLines: string[] = [];
            for (const line of lines) {
              if (line.startsWith("event:")) eventName = line.slice(6).trim();
              else if (line.startsWith("data:"))
                dataLines.push(line.slice(5).trimStart());
            }
            const data = dataLines.join("\n");
            if (!data) continue;

            try {
              const parsed = JSON.parse(data);
              if (eventName === "done") {
                cancelFlush();
                const finalAnswer: string = parsed.answer || accumulated;
                finalMeta = parsed.meta;
                updateMessage(slmType, sessionId, assistantMsgId, {
                  content: finalAnswer,
                  loading: false, // done → flip back to markdown render
                  meta: finalMeta,
                });
                accumulated = finalAnswer;
                pendingContent = finalAnswer;
              } else if (eventName === "error") {
                cancelFlush();
                updateMessage(slmType, sessionId, assistantMsgId, {
                  content: String(parsed.error || "An error occurred"),
                  loading: false,
                  isError: true,
                });
              } else if (parsed.token) {
                accumulated += String(parsed.token);
                pendingContent = accumulated;
                scheduleFlush();
              }
            } catch {
              accumulated += data;
              pendingContent = accumulated;
              scheduleFlush();
            }
          }
        }

        // Stream closed without an explicit 'done' event — commit whatever
        // we have and flip the bubble back to its final (markdown) render.
        cancelFlush();
        if (accumulated) {
          updateMessage(slmType, sessionId, assistantMsgId, {
            content: accumulated,
            loading: false,
            meta: finalMeta,
          });
        }
      } finally {
        cancelFlush();
      }
    },
    [slmType, updateMessage, router],
  );

  const sendMessage = useCallback(
    async (text: string) => {
      if (!text.trim()) return;
      const sessionId = await ensureSession();
      if (!sessionId) return;

      // Only block sending if *this* specific chat is already streaming.
      // Other chats / a brand-new chat remain usable concurrently.
      if (streamingIdsRef.current.has(sessionId)) return;
      streamingIdsRef.current.add(sessionId);
      setSessionLoading(slmType, sessionId, true);

      addMessage(slmType, sessionId, { role: "user", content: text });
      const assistantPlaceholder = addMessage(slmType, sessionId, {
        role: "assistant",
        content: "",
        loading: true,
      });

      // Scroll once — to bring the new question + incoming answer into view.
      // After this, the stream never forces a scroll; the user is in control.
      requestAnimationFrame(() => scrollToBottom(true));

      try {
        await streamResponse(sessionId, text, assistantPlaceholder.id);
      } catch (err: unknown) {
        updateMessage(slmType, sessionId, assistantPlaceholder.id, {
          content:
            err instanceof Error ? err.message : "An unknown error occurred",
          loading: false,
          isError: true,
        });
      } finally {
        streamingIdsRef.current.delete(sessionId);
        setSessionLoading(slmType, sessionId, false);
      }
    },
    [
      ensureSession,
      setSessionLoading,
      slmType,
      addMessage,
      streamResponse,
      updateMessage,
      scrollToBottom,
    ],
  );

  const handleSubmit = useCallback(
    async (e?: React.FormEvent) => {
      e?.preventDefault();
      const text = input.trim();
      if (!text) {
        toast({
          title: "Empty message",
          description: "Please enter a message",
          variant: "destructive",
        });
        return;
      }
      setInput("");
      await sendMessage(text);
    },
    [input, sendMessage],
  );

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleCopy = useCallback(async (id: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1600);
    } catch {
      toast({
        title: "Copy failed",
        description: "Could not copy to clipboard",
        variant: "destructive",
      });
    }
  }, []);

  const showWelcome = !currentSession || currentSession.messages.length === 0;
  const activeSuggestions = suggestions ?? DEFAULT_SUGGESTIONS[slmType] ?? [];

  return (
    <div className="flex bg-background max-h-[84dvh] h-[84dvh] rounded-2xl overflow-hidden shadow-sm border border-gray-200 dark:border-gray-700">
      <div className="flex flex-1 h-full">
        <div className="flex-1 flex flex-col h-full min-w-0">
          <div className="flex flex-col h-full bg-background">
            {/* Header */}
            <div className="flex items-center justify-between px-5 h-16 flex-shrink-0 border-b border-gray-200 dark:border-gray-700 bg-gradient-to-r from-army-olive/5 via-transparent to-army-forest/5">
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex-shrink-0 w-9 h-9 rounded-full bg-gradient-to-br from-army-olive to-army-forest flex items-center justify-center shadow-md">
                  <Sparkles size={16} className="text-white" />
                </div>
                <div className="min-w-0">
                  <h2 className="text-sm font-bold truncate leading-tight">
                    {slmLabel}
                  </h2>
                  {description && (
                    <p className="text-xs text-muted-foreground truncate leading-tight">
                      {description}
                    </p>
                  )}
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={handleNewChat}
                className="gap-1.5 rounded-lg border-army-olive/40 hover:bg-army-olive/10 hover:border-army-olive"
              >
                <Plus size={16} /> New Chat
              </Button>
            </div>

            {/* Messages */}
            <ScrollArea
              ref={scrollRootRef}
              className="flex-1 p-4 overflow-y-auto custom-scrollbar"
            >
              <div className="max-w-4xl mx-auto space-y-6">
                {showWelcome ? (
                  <div className="flex flex-col items-center justify-center text-center px-4 py-12">
                    <div className="w-20 h-20 rounded-full bg-gradient-to-br from-army-olive to-army-forest flex items-center justify-center mx-auto mb-6 shadow-lg">
                      <Bot size={36} className="text-white" />
                    </div>
                    <h3 className="text-2xl font-bold mb-3 text-foreground">
                      Welcome to {slmLabel}
                    </h3>
                    <p className="text-muted-foreground mb-8 max-w-md">
                      {description ?? "Ask a question below to get started."}
                    </p>
                    {activeSuggestions.length > 0 && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-3xl w-full">
                        {activeSuggestions.map((suggestion, index) => (
                          <Button
                            key={index}
                            variant="outline"
                            className="text-left justify-start h-auto p-4 whitespace-normal hover:bg-army-olive/10 hover:border-army-olive transition-all duration-200 rounded-xl border-2"
                            onClick={() => sendMessage(suggestion)}
                            disabled={isCurrentBusy}
                          >
                            {suggestion}
                          </Button>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  currentSession?.messages.map((message) => (
                    <MessageBubble
                      key={message.id}
                      message={message}
                      copied={copiedId === message.id}
                      onCopy={handleCopy}
                    />
                  ))
                )}
                <div ref={messagesEndRef} />
              </div>
            </ScrollArea>

            {/* Composer */}
            <div className="sticky bottom-0 border-t border-gray-300 dark:border-border bg-background/98 backdrop-blur-md supports-[backdrop-filter]:bg-background/80 shadow-lg">
              <form
                onSubmit={handleSubmit}
                className="max-w-4xl mx-auto p-4 flex items-end gap-2"
              >
                <div className="flex-1">
                  <Textarea
                    ref={textareaRef}
                    value={input}
                    onChange={(e) =>
                      setInput(
                        clampTextInput(e.target.value, SLM_INPUT_MAX_CHARS),
                      )
                    }
                    onKeyDown={handleKeyDown}
                    placeholder={`Ask ${slmLabel}...`}
                    rows={1}
                    maxLength={SLM_INPUT_MAX_CHARS}
                    disabled={isCurrentBusy}
                    className="min-h-[48px] max-h-40 resize-none rounded-xl border-2 focus-visible:border-army-olive/60 shadow-sm"
                  />
                </div>
                <Button
                  type="submit"
                  disabled={isCurrentBusy || !input.trim()}
                  className="h-12 px-5 gap-1.5 rounded-xl bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 text-white shadow-md"
                >
                  <Send size={16} /> Send
                </Button>
              </form>
            </div>
          </div>
        </div>

        <div className="flex-shrink-0 h-full">
          <SLMHistorySidebar slmType={slmType} isBusy={isCurrentBusy} />
        </div>
      </div>
    </div>
  );
};

export default SLMChat;
