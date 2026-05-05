'use client';

import { useEffect, useRef, useState } from 'react';
import ChatInterface from '@/Components/UI/ChatInterface';
import ChatSidebar from '@/Components/UI/ChatSidebar';
import { ChatMessage, ChatSession, useChatStore } from '@/lib/stores/chatStore';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import axios, { AxiosError } from 'axios';
import { chatHistory, createChatSession } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { toast } from '@/Hooks/useToast';
import { useRouter } from 'next/navigation';

const parsePossiblyNaiveUtc = (value: string): Date => {
  // If backend sends ISO without timezone (legacy rows), treat as UTC.
  const hasTimezone = /([zZ]|[+-]\d{2}:\d{2})$/.test(value);
  return new Date(hasTimezone ? value : `${value}Z`);
};

const ChatPage = () => {
  const {
    selectedModel,
    setChatId,
    clearCurrentSession,
    createNewSession,
    setSidebarOpen,
    setChatSessions,
    setCurrentSession,
  } = useChatStore();

  useEffect(
    () => setSidebarOpen(true),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  const router = useRouter();
  const [isChatStarted, setIsChatStarted] = useState(false);
  const isInitialAutoStart = useRef(true);
  // Set to true before the async login-create so loadHistory doesn't override it
  const sessionCreatedByLogin = useRef(false);

  useEffect(() => {
    if (!isInitialAutoStart.current) return;
    isInitialAutoStart.current = false;
    (async () => {
      try {
        const entrySource = sessionStorage.getItem('entrySource');
        const isNewLogin = sessionStorage.getItem('newLogin_chat') === 'true';
        if (entrySource === 'login' || entrySource === 'sessionLoggedOut' || isNewLogin) {
          sessionStorage.removeItem('entrySource');
          sessionStorage.removeItem('newLogin_chat');
          sessionCreatedByLogin.current = true; // flag before async so loadHistory sees it
          try {
            const response = await axios.post(createChatSession, null, { withCredentials: true });
            const chat_id = response.data.chat_id;
            setChatId(chat_id);
            clearCurrentSession();
            createNewSession(selectedModel, chat_id);
            setIsChatStarted(true);
          } catch (error: unknown) {
            sessionCreatedByLogin.current = false;
            if (error instanceof AxiosError && error.response?.status === 401) {
              sessionLoggedOut(error, toast, router);
            } else {
              toast({
                title: 'Failed to start new chat',
                description: error instanceof Error ? error.message : 'An unknown error occurred',
                variant: 'destructive',
              });
            }
          }
        }
      } catch {}
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const loadHistory = async () => {
      try {
        const response = await axios.get(chatHistory, { withCredentials: true });
        const data = response.data as {
          user_id: string;
          chats: Array<{
            chat_id: string;
            created_at: string;
            name?: string | null;
            messages: Array<{
              role: 'user' | 'assistant';
              content: string;
              sources?: unknown | null;
            }>;
          }>;
        };

        const sessions: ChatSession[] = data.chats.map((c) => {
          const created = parsePossiblyNaiveUtc(c.created_at);
          const messages: ChatMessage[] = (c.messages || []).map((m, idx) => ({
            id: `${c.chat_id}-${idx}`,
            role: m.role,
            content: String(m.content || ''),
            timestamp: new Date(created.getTime() + idx * 1000),
            loading: false,
            model: selectedModel.id,
          }));

          const title = c.name
            ? c.name
            : (() => {
                const titleBase = messages.find((m) => m.role === 'user')?.content || 'New Chat';
                return String(titleBase).slice(0, 50) + (String(titleBase).length > 50 ? '...' : '');
              })();
          const updatedAt = messages.length > 0 ? messages[messages.length - 1].timestamp : created;

          return {
            id: c.chat_id,
            title,
            messages,
            createdAt: created,
            updatedAt,
            model: selectedModel.id,
          };
        });

        const nonEmptySessions = sessions.filter((s) => s.messages.length > 0);
        setChatSessions(nonEmptySessions);

        // Login already created a fresh session — just load history into sidebar, don't switch
        if (sessionCreatedByLogin.current) return;

        const runningSessionId = useChatStore.getState().currentSessionId;
        const hasRunningSession = Boolean(runningSessionId);

        // No running session (even if history exists) — auto-create a blank session
        if (!hasRunningSession) {
          try {
            const res = await axios.post(createChatSession, null, { withCredentials: true });
            const chat_id = res.data.chat_id;
            setChatId(chat_id);
            clearCurrentSession();
            createNewSession(selectedModel, chat_id);
            setIsChatStarted(true);
          } catch (err: unknown) {
            if (err instanceof AxiosError && err.response?.status === 401) {
              sessionLoggedOut(err, toast, router);
            }
          }
          return;
        }

        // Revisit within the same running session — restore the most recent session
        const recent = [...nonEmptySessions]
          .sort((a, b) => b.updatedAt.getTime() - a.updatedAt.getTime())[0];
        if (recent) setCurrentSession(recent.id);
      } catch (error: unknown) {
        if (error instanceof AxiosError && error.response?.status === 401) {
          sessionLoggedOut(error, toast, router);
        } else {
          toast({
            title: 'Failed to fetch chat history',
            description: error instanceof Error ? error.message : 'An unknown error occurred',
            variant: 'destructive',
          });
        }
      }
    };
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <DashboardLayout title="AI CHAT" description="Chat with your models">
      <div className="flex h-[84dvh] max-h-[84dvh] gap-3 overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col">
          <ChatInterface isChatStarted={isChatStarted} className="flex-1" />
        </div>
        <div className="h-full flex-shrink-0">
          <ChatSidebar setIsChatStarted={setIsChatStarted} />
        </div>
      </div>
    </DashboardLayout>
  );
};
export default ChatPage;
