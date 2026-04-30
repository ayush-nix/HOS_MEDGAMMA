import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  loading?: boolean;
  model?: string;
  isError?: boolean;
  /** Data URLs or preview URLs for user-attached images */
  images?: string[];
}

export interface ChatApiResponse {
  answer: string;
  query_type: string;
  history: Array<{
    role: 'user' | 'assistant';
    content: string;
  }>;
}

export interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: Date;
  updatedAt: Date;
  model: string;
  isLoading?: boolean;
}

export interface LLMModel {
  id: string;
  name: string;
  description?: string;
  multiModal?: boolean;
}

interface ChatState {
  // Current chat session
  currentSession: ChatSession | null;
  currentSessionId: string | null;
  chatId: string | null;

  // All chat sessions
  chatSessions: ChatSession[];

  // Selected model
  selectedModel: LLMModel;
  availableModels: LLMModel[];

  // UI state
  isLoading: boolean;
  sidebarOpen: boolean;

  // Actions
  createNewSession: (model: LLMModel, sessionId?: string) => void;
  setCurrentSession: (sessionId: string) => void;
  addMessage: (sessionId: string, message: Omit<ChatMessage, 'id' | 'timestamp'>) => void;
  updateMessage: (sessionId: string, messageId: string, updates: Partial<ChatMessage>) => void;
  truncateMessagesAfter: (sessionId: string, messageId: string) => void;
  deleteSession: (sessionId: string) => void;
  setSelectedModel: (model: LLMModel) => void;
  setIsLoading: (loading: boolean) => void;
  setSessionLoading: (sessionId: string, loading: boolean) => void;
  setSidebarOpen: (open: boolean) => void;
  clearCurrentSession: () => void;
  updateSessionTitle: (sessionId: string, title: string) => void;
  setChatId: (chatId: string) => void;
  handleApiResponse: (sessionId: string, response: ChatApiResponse) => void;
  setChatSessions: (sessions: ChatSession[]) => void;
}

const defaultModels: LLMModel[] = [
  { id: 'llama3.1:8b', name: 'Model 1', description: 'Fastest' },
  // { id: 'llama4:16x17b', name: 'Model 1', description: 'Reasoning' },
  { id: 'gpt-oss:120b', name: 'Model 2', description: 'Deep Reasoning' },
  // { id: 'mistral:7b', name: 'mistral:7b', description: 'Faster response' },
  { id: 'llama3.2-vision:90b', name: 'Model 3', description: 'Multi Modal', multiModal: true },
];

const hasMessages = (session: ChatSession) => session.messages.length > 0;

// eslint-disable-next-line @typescript-eslint/no-unused-vars
const _upsertSession = (sessions: ChatSession[], updatedSession: ChatSession): ChatSession[] => {
  const existingIndex = sessions.findIndex((session) => session.id === updatedSession.id);
  if (existingIndex >= 0) {
    const next = [...sessions];
    next[existingIndex] = updatedSession;
    return next;
  }
  if (!hasMessages(updatedSession)) return sessions;
  return [updatedSession, ...sessions];
};

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
      // Initial state
      currentSession: null,
      currentSessionId: null,
      chatSessions: [],
      chatId: null,
      selectedModel: defaultModels[0],
      availableModels: defaultModels,
      isLoading: false,
      sidebarOpen: true,

      // Actions
      createNewSession: (model: LLMModel, sessionId?: string) => {
        const newSession: ChatSession = {
          id: sessionId || Date.now().toString(),
          title: 'New Chat',
          messages: [],
          createdAt: new Date(),
          updatedAt: new Date(),
          model: model.id,
        };

        set((state) => ({
          currentSession: newSession,
          currentSessionId: newSession.id,
          chatSessions: [...state.chatSessions, newSession],
          selectedModel: model,
          chatId: newSession.id,
        }));
      },

      setCurrentSession: (sessionId: string) => {
        const session = get().chatSessions.find((s) => s.id === sessionId);
        if (session) {
          const model = defaultModels.find((m) => m.id === session.model) || defaultModels[0];
          set({
            currentSession: session,
            currentSessionId: sessionId,
            selectedModel: model,
            chatId: session.id,
          });
        }
      },

      addMessage: (sessionId: string, message: Omit<ChatMessage, 'id' | 'timestamp'>) => {
        const targetSession = get().chatSessions.find((s) => s.id === sessionId);
        if (!targetSession) return;

        const newMessage: ChatMessage = {
          ...message,
          id: Date.now().toString(),
          timestamp: new Date(),
        };

        const updatedSession = {
          ...targetSession,
          messages: [...targetSession.messages, newMessage],
          updatedAt: new Date(),
          // Auto-generate title from first user message
          title:
            targetSession.messages.length === 0 && message.role === 'user'
              ? String(message.content || '').slice(0, 50) +
              (String(message.content || '').length > 50 ? '...' : '')
              : targetSession.title,
        };

        set((state) => ({
          currentSession:
            state.currentSessionId === sessionId ? updatedSession : state.currentSession,
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? updatedSession : session
          ),
        }));
      },

      updateMessage: (sessionId: string, messageId: string, updates: Partial<ChatMessage>) => {
        const targetSession = get().chatSessions.find((s) => s.id === sessionId);
        if (!targetSession) return;

        const updatedSession = {
          ...targetSession,
          messages: targetSession.messages.map((msg) =>
            msg.id === messageId ? { ...msg, ...updates } : msg
          ),
          updatedAt: new Date(),
        };

        set((state) => ({
          currentSession:
            state.currentSessionId === sessionId ? updatedSession : state.currentSession,
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? updatedSession : session
          ),
        }));
      },

      truncateMessagesAfter: (sessionId: string, messageId: string) => {
        const targetSession = get().chatSessions.find((s) => s.id === sessionId);
        if (!targetSession) return;

        const targetIndex = targetSession.messages.findIndex((m) => m.id === messageId);
        if (targetIndex === -1) return;

        const updatedSession = {
          ...targetSession,
          messages: targetSession.messages.slice(0, targetIndex + 1),
          updatedAt: new Date(),
        };

        set((state) => ({
          currentSession:
            state.currentSessionId === sessionId ? updatedSession : state.currentSession,
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? updatedSession : session
          ),
        }));
      },

      deleteSession: (sessionId: string) => {
        set((state) => {
          const filteredSessions = state.chatSessions.filter((s) => s.id !== sessionId);
          const newCurrentSession =
            state.currentSessionId === sessionId
              ? filteredSessions[0] || null
              : state.currentSession;

          return {
            chatSessions: filteredSessions,
            currentSession: newCurrentSession,
            currentSessionId: newCurrentSession?.id || null,
          };
        });
      },

      setSelectedModel: (model: LLMModel) => {
        set({ selectedModel: model });
      },

      setIsLoading: (loading: boolean) => {
        set({ isLoading: loading });
      },

      setSessionLoading: (sessionId: string, loading: boolean) => {
        set((state) => ({
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? { ...session, isLoading: loading } : session
          ),
          currentSession:
            state.currentSession?.id === sessionId
              ? { ...state.currentSession, isLoading: loading }
              : state.currentSession,
        }));
      },

      setSidebarOpen: (open: boolean) => {
        set({ sidebarOpen: open });
      },

      setChatId: (chatId: string) => {
        set({ chatId });
      },

      clearCurrentSession: () => {
        set({
          currentSession: null,
          currentSessionId: null,
        });
      },

      updateSessionTitle: (sessionId: string, title: string) => {
        set((state) => ({
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? { ...session, title } : session
          ),
          currentSession:
            state.currentSession?.id === sessionId
              ? { ...state.currentSession, title }
              : state.currentSession,
        }));
      },

      handleApiResponse: (sessionId: string, response: ChatApiResponse) => {
        const targetSession = get().chatSessions.find((s) => s.id === sessionId);
        if (!targetSession) return;

        // Remove loading messages and add the assistant's response
        const updatedMessages = targetSession.messages.filter((msg) => !msg.loading);

        const assistantMessage: ChatMessage = {
          id: Date.now().toString(),
          role: 'assistant',
          content: String(response.answer || 'No response received'),
          timestamp: new Date(),
          loading: false,
          isError: response.query_type === 'error',
        };

        const updatedSession = {
          ...targetSession,
          messages: [...updatedMessages, assistantMessage],
          updatedAt: new Date(),
        };

        set((state) => ({
          currentSession:
            state.currentSessionId === sessionId ? updatedSession : state.currentSession,
          chatSessions: state.chatSessions.map((session) =>
            session.id === sessionId ? updatedSession : session
          ),
        }));
      },

      setChatSessions: (sessions: ChatSession[]) => {
        // Replace all chat sessions (used when loading history)
        // Ensure Date objects
        const normalized = sessions.map((s) => ({
          ...s,
          createdAt: new Date(s.createdAt),
          updatedAt: new Date(s.updatedAt),
          messages: s.messages.map((m) => ({ ...m, timestamp: new Date(m.timestamp) })),
        }));

        set({ chatSessions: normalized.filter(hasMessages) });
      },
    }),
    {
      name: 'chat-store',
      partialize: (state) => ({
        chatSessions: state.chatSessions.filter(hasMessages),
        selectedModel: state.selectedModel,
        currentSessionId: state.chatSessions.some((session) => session.id === state.currentSessionId)
          ? state.currentSessionId
          : null,
        sidebarOpen: state.sidebarOpen,
      }),
      onRehydrateStorage: () => (state) => {
        if (state?.chatSessions) {
          // Convert timestamp strings back to Date objects
          const rehydratedSessions = state.chatSessions.map((session: ChatSession) => ({
            ...session,
            createdAt: new Date(session.createdAt),
            updatedAt: new Date(session.updatedAt),
            messages: session.messages.map((msg: ChatMessage) => ({
              ...msg,
              timestamp: new Date(msg.timestamp),
            })),
          }));
          state.chatSessions = rehydratedSessions.filter(hasMessages);

          // Set current session if available
          if (state.currentSessionId) {
            const currentSession = state.chatSessions.find(
              (s: ChatSession) => s.id === state.currentSessionId
            );
            if (currentSession) {
              state.currentSession = currentSession;
            } else {
              state.currentSessionId = null;
            }
          }
        }

        // Ensure sidebarOpen has a default value if not set
        if (state && typeof state.sidebarOpen === 'undefined') {
          state.sidebarOpen = true;
        }
      },
    }
  )
);