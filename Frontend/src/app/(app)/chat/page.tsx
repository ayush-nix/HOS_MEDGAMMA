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

  useEffect(() => {
    // Auto-start a new chat if arriving after login or session timeout
    if (!isInitialAutoStart.current) return;
    isInitialAutoStart.current = false;
    (async () => {
      try {
        const entrySource = sessionStorage.getItem('entrySource');
        if (entrySource === 'login' || entrySource === 'sessionLoggedOut') {
          sessionStorage.removeItem('entrySource');
          try {
            const response = await axios.post(createChatSession, null, { withCredentials: true });
            const chat_id = response.data.chat_id;
            setChatId(chat_id);
            clearCurrentSession();
            createNewSession(selectedModel, chat_id);
            setIsChatStarted(true);
          } catch (error: unknown) {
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
          const created = new Date(c.created_at);
          const messages: ChatMessage[] = (c.messages || []).map((m, idx) => ({
            id: `${c.chat_id}-${idx}`,
            role: m.role,
            content: String(m.content || ''),
            timestamp: new Date(created.getTime() + idx * 1000),
            loading: false,
            model: selectedModel.id,
          }));

          // Use saved name if available, otherwise derive from first user message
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

        // Optionally focus the most recent session with messages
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
      <div className="flex bg-background max-h-[84dvh] h-[84dvh] rounded-lg overflow-hidden">
        {/* Main Content Area */}
        <div className="flex flex-1 h-full">
          {/* Main Chat Area */}
          <div className="flex-1 flex flex-col h-full ">
            {/* Scrollable Chat Interface */}
            <div className="flex-1 min-h-0">
              <ChatInterface isChatStarted={isChatStarted} />
            </div>
          </div>

          {/* Right Sidebar */}
          <div className="flex-shrink-0 h-full">
            <ChatSidebar setIsChatStarted={setIsChatStarted} />
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
export default ChatPage;
