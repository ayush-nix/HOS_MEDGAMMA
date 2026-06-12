import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type SLMType =
  | 'procurement'
  | 'staffcollege'
  | 'militarylaw'
  | 'asaan'
  | 'hospital-chat';

export interface SLMMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  loading?: boolean;
  isError?: boolean;
  meta?: Record<string, unknown>;
}

export interface SLMSession {
  id: string;
  title: string;
  messages: SLMMessage[];
  createdAt: Date;
  updatedAt: Date;
  isLoading?: boolean;
}

// Per-SLM slice of state (kept flat so each type has its own history).
interface SLMSlice {
  currentSessionId: string | null;
  sessions: SLMSession[];
}

const emptySlice = (): SLMSlice => ({
  currentSessionId: null,
  sessions: [],
});

interface SLMChatState {
  byType: Record<SLMType, SLMSlice>;
  sidebarOpen: boolean;

  setSidebarOpen: (open: boolean) => void;

  getSlice: (type: SLMType) => SLMSlice;
  getCurrentSession: (type: SLMType) => SLMSession | null;

  setSessions: (type: SLMType, sessions: SLMSession[]) => void;
  createSession: (type: SLMType, sessionId: string) => void;
  setCurrentSession: (type: SLMType, sessionId: string | null) => void;
  deleteSession: (type: SLMType, sessionId: string) => void;
  renameSession: (type: SLMType, sessionId: string, title: string) => void;

  addMessage: (
    type: SLMType,
    sessionId: string,
    message: Omit<SLMMessage, 'id' | 'timestamp'>
  ) => SLMMessage;
  updateMessage: (
    type: SLMType,
    sessionId: string,
    messageId: string,
    updates: Partial<SLMMessage>
  ) => void;
  setSessionLoading: (type: SLMType, sessionId: string, loading: boolean) => void;
}

const newSession = (id: string): SLMSession => ({
  id,
  title: 'New Chat',
  messages: [],
  createdAt: new Date(),
  updatedAt: new Date(),
});

const upsertSession = (sessions: SLMSession[], session: SLMSession): SLMSession[] => {
  const idx = sessions.findIndex((s) => s.id === session.id);
  if (idx >= 0) {
    const next = [...sessions];
    next[idx] = session;
    return next;
  }
  return [session, ...sessions];
};

export const useSLMChatStore = create<SLMChatState>()(
  persist(
    (set, get) => ({
      byType: {
        procurement: emptySlice(),
        staffcollege: emptySlice(),
        militarylaw: emptySlice(),
        asaan: emptySlice(),
        'hospital-chat': emptySlice(),
      },
      sidebarOpen: true,

      setSidebarOpen: (open) => set({ sidebarOpen: open }),

      getSlice: (type) => get().byType[type] ?? emptySlice(),

      getCurrentSession: (type) => {
        const slice = get().byType[type];
        if (!slice?.currentSessionId) return null;
        return slice.sessions.find((s) => s.id === slice.currentSessionId) ?? null;
      },

      setSessions: (type, sessions) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const exists = sessions.some((s) => s.id === slice.currentSessionId);
          return {
            byType: {
              ...state.byType,
              [type]: {
                ...slice,
                sessions,
                currentSessionId: exists ? slice.currentSessionId : sessions[0]?.id ?? null,
              },
            },
          };
        });
      },

      createSession: (type, sessionId) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const session = newSession(sessionId);
          return {
            byType: {
              ...state.byType,
              [type]: {
                ...slice,
                sessions: upsertSession(slice.sessions, session),
                currentSessionId: session.id,
              },
            },
          };
        });
      },

      setCurrentSession: (type, sessionId) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          return {
            byType: {
              ...state.byType,
              [type]: { ...slice, currentSessionId: sessionId },
            },
          };
        });
      },

      deleteSession: (type, sessionId) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const sessions = slice.sessions.filter((s) => s.id !== sessionId);
          const current =
            slice.currentSessionId === sessionId ? sessions[0]?.id ?? null : slice.currentSessionId;
          return {
            byType: {
              ...state.byType,
              [type]: { ...slice, sessions, currentSessionId: current },
            },
          };
        });
      },

      renameSession: (type, sessionId, title) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          return {
            byType: {
              ...state.byType,
              [type]: {
                ...slice,
                sessions: slice.sessions.map((s) =>
                  s.id === sessionId ? { ...s, title } : s
                ),
              },
            },
          };
        });
      },

      addMessage: (type, sessionId, message) => {
        const newMsg: SLMMessage = {
          ...message,
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: new Date(),
        };
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const sessions = slice.sessions.map((session) => {
            if (session.id !== sessionId) return session;
            const wasEmpty = session.messages.length === 0;
            const autoTitle =
              wasEmpty && message.role === 'user'
                ? String(message.content).slice(0, 50) +
                  (String(message.content).length > 50 ? '...' : '')
                : session.title;
            return {
              ...session,
              messages: [...session.messages, newMsg],
              updatedAt: new Date(),
              title: autoTitle,
            };
          });
          return {
            byType: {
              ...state.byType,
              [type]: { ...slice, sessions },
            },
          };
        });
        return newMsg;
      },

      updateMessage: (type, sessionId, messageId, updates) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const sessions = slice.sessions.map((session) =>
            session.id !== sessionId
              ? session
              : {
                  ...session,
                  messages: session.messages.map((m) =>
                    m.id === messageId ? { ...m, ...updates } : m
                  ),
                  updatedAt: new Date(),
                }
          );
          return {
            byType: {
              ...state.byType,
              [type]: { ...slice, sessions },
            },
          };
        });
      },

      setSessionLoading: (type, sessionId, loading) => {
        set((state) => {
          const slice = state.byType[type] ?? emptySlice();
          const sessions = slice.sessions.map((session) =>
            session.id === sessionId ? { ...session, isLoading: loading } : session
          );
          return {
            byType: {
              ...state.byType,
              [type]: { ...slice, sessions },
            },
          };
        });
      },
    }),
    {
      name: 'slm-chat-store',
      partialize: (state) => ({
        byType: state.byType,
        sidebarOpen: state.sidebarOpen,
      }),
      onRehydrateStorage: () => (state) => {
        if (!state) return;
        (Object.keys(state.byType) as SLMType[]).forEach((type) => {
          const slice = state.byType[type];
          if (!slice) return;
          slice.sessions = slice.sessions.map((s) => ({
            ...s,
            createdAt: new Date(s.createdAt),
            updatedAt: new Date(s.updatedAt),
            messages: s.messages.map((m) => ({ ...m, timestamp: new Date(m.timestamp) })),
          }));
        });
      },
    }
  )
);
