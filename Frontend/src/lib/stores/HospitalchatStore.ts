import { create } from 'zustand';

export interface HospitalChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  loading?: boolean;
  isError?: boolean;
  /** SQL query for hospital chatbot */
  sqlQuery?: string | null;
  /** Query result data for hospital chatbot */
  queryResult?: unknown | null;
}

export interface HospitalChatApiResponse {
  answer: string;
  query_type: string;
  history: Array<{
    role: 'user' | 'assistant';
    content: string;
  }>;
  /** SQL query for hospital chatbot */
  sql?: string | null;
  /** Query result data for hospital chatbot */
  data?: unknown | null;
}

export interface HospitalChatSession {
  id: string;
  title: string;
  messages: HospitalChatMessage[];
  createdAt: Date;
  updatedAt: Date;
  isLoading?: boolean;
}

interface HospitalChatState {
  // Current chat session
  currentSession: HospitalChatSession | null;
  currentSessionId: string | null;
  chatId: string | null;

  // All chat sessions
  chatSessions: HospitalChatSession[];

  // UI state
  isLoading: boolean;
  sidebarOpen: boolean;

  // Actions
  createNewSession: (sessionId?: string) => void;
  setCurrentSession: (sessionId: string) => void;
  addMessage: (sessionId: string, message: Omit<HospitalChatMessage, 'id' | 'timestamp'>) => void;
  updateMessage: (sessionId: string, messageId: string, updates: Partial<HospitalChatMessage>) => void;
  truncateMessagesAfter: (sessionId: string, messageId: string) => void;
  deleteSession: (sessionId: string) => void;
  setIsLoading: (loading: boolean) => void;
  setSessionLoading: (sessionId: string, loading: boolean) => void;
  setSidebarOpen: (open: boolean) => void;
  clearCurrentSession: () => void;
  updateSessionTitle: (sessionId: string, title: string) => void;
  setChatId: (chatId: string) => void;
  handleApiResponse: (sessionId: string, response: HospitalChatApiResponse) => void;
  setChatSessions: (sessions: HospitalChatSession[]) => void;
  clearLoadingMessages: (sessionId: string) => void;
}

const hasMessages = (session: HospitalChatSession) => session.messages.length > 0;

const _upsertSession = (sessions: HospitalChatSession[], updatedSession: HospitalChatSession, currentSessionId: string | null): HospitalChatSession[] => {
  const existingIndex = sessions.findIndex((session) => session.id === updatedSession.id);
  if (existingIndex >= 0) {
    const next = [...sessions];
    next[existingIndex] = updatedSession;
    return next;
  }
  if (!hasMessages(updatedSession) && updatedSession.id !== currentSessionId) return sessions;
  return [updatedSession, ...sessions];
};

// Monotonic counter to guarantee unique IDs even when Date.now() collides
let _msgIdCounter = 0;
const uniqueId = () => `${Date.now()}-${++_msgIdCounter}`;

export const useHospitalChatStore = create<HospitalChatState>()((set, get) => ({
  // Initial state
  currentSession: null,
  currentSessionId: null,
  chatSessions: [],
  chatId: null,
  isLoading: false,
  sidebarOpen: true,

  // Actions
  createNewSession: (sessionId?: string) => {
    const newSession: HospitalChatSession = {
      id: sessionId || Date.now().toString(),
      title: 'New Hospital Chat',
      messages: [],
      createdAt: new Date(),
      updatedAt: new Date(),
    };

    set((state) => ({
      currentSession: newSession,
      currentSessionId: newSession.id,
      chatSessions: _upsertSession(state.chatSessions, newSession, newSession.id),
      chatId: newSession.id,
    }));
  },

  setCurrentSession: (sessionId: string) => {
    const session = get().chatSessions.find((s) => s.id === sessionId);
    if (session) {
      set({
        currentSession: session,
        currentSessionId: sessionId,
        chatId: session.id,
      });
    }
  },

  addMessage: (sessionId: string, message: Omit<HospitalChatMessage, 'id' | 'timestamp'>) => {
    const targetSession = get().chatSessions.find((s) => s.id === sessionId);
    if (!targetSession) return;

    const newMessage: HospitalChatMessage = {
      ...message,
      id: uniqueId(),
      timestamp: new Date(),
    };

    const updatedSession = {
      ...targetSession,
      messages: [...targetSession.messages, newMessage],
      updatedAt: new Date(),
      // Auto-generate title from first user message (first 5 words)
      title:
        targetSession.messages.length === 0 && message.role === 'user'
          ? String(message.content || '').split(' ').slice(0, 5).join(' ') +
            (String(message.content || '').split(' ').length > 5 ? '...' : '')
          : targetSession.title,
    };

    set((state) => ({
      currentSession:
        state.currentSessionId === sessionId ? updatedSession : state.currentSession,
      chatSessions: _upsertSession(state.chatSessions, updatedSession, state.currentSessionId),
    }));
  },

  updateMessage: (sessionId: string, messageId: string, updates: Partial<HospitalChatMessage>) => {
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
      chatSessions: _upsertSession(state.chatSessions, updatedSession, state.currentSessionId),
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
      chatSessions: _upsertSession(state.chatSessions, updatedSession, state.currentSessionId),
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

  handleApiResponse: (sessionId: string, response: HospitalChatApiResponse) => {
    const targetSession = get().chatSessions.find((s) => s.id === sessionId);
    if (!targetSession) return;

    // Remove loading messages and add the assistant's response
    const updatedMessages = targetSession.messages.filter((msg) => !msg.loading);

    const assistantMessage: HospitalChatMessage = {
      id: uniqueId(),
      role: 'assistant',
      content: String(response.answer || 'No response received'),
      timestamp: new Date(),
      loading: false,
      isError: response.query_type === 'error',
      sqlQuery: response.sql || null,
      queryResult: response.data || null,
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

  clearLoadingMessages: (sessionId: string) => {
    const targetSession = get().chatSessions.find((s) => s.id === sessionId);
    if (!targetSession) return;
    const updatedSession = {
      ...targetSession,
      messages: targetSession.messages.filter((msg) => !msg.loading),
      updatedAt: new Date(),
    };
    set((state) => ({
      currentSession: state.currentSessionId === sessionId ? updatedSession : state.currentSession,
      chatSessions: state.chatSessions.map((s) => s.id === sessionId ? updatedSession : s),
    }));
  },

  setChatSessions: (sessions: HospitalChatSession[]) => {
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
})
);