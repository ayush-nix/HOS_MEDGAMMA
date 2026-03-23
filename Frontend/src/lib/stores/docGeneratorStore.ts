import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export interface ChatMessage {
  id: string;
  type: 'question' | 'answer';
  content: string;
  timestamp: Date;
  loading?: boolean;
  fileUrl?: string;
  fileName?: string;
  fileType?: string;
}

export interface UploadedFile {
  id: string;
  file: File;
  uploadedAt: Date;
  isProcessing: boolean;
}

export interface SessionResponse {
  status: 'needs_input' | 'completed';
  missing_fields?: string[];
  questions_for_user?: string[];
  file_url?: string;
  file_name?: string;
}

type DocumentType = 'soc' | 'service-letter' | 'soc-simple' | 'reply-letter';

interface DocGeneratorState {
  // Separate chat histories for each document type
  chatHistories: {
    soc: ChatMessage[];
    'service-letter': ChatMessage[];
    'soc-simple': ChatMessage[];
    'reply-letter': ChatMessage[];
  };

  // Separate session IDs for each document type
  sessions: {
    soc: string | null;
    'service-letter': string | null;
    'soc-simple': string | null;
    'reply-letter': string | null;
  };

  // Actions
  setChatHistory: (type: DocumentType, history: ChatMessage[]) => void;
  addChatMessage: (type: DocumentType, message: ChatMessage) => void;
  updateChatMessage: (type: DocumentType, messageId: string, updates: Partial<ChatMessage>) => void;
  removeChatMessage: (type: DocumentType, messageId: string) => void;
  clearChatHistory: (type: DocumentType) => void;

  setSession: (type: DocumentType, sessionId: string | null) => void;
  getChatHistory: (type: DocumentType) => ChatMessage[];
  getSession: (type: DocumentType) => string | null;
}

export const useDocGeneratorStore = create<DocGeneratorState>()(
  persist(
    (set, get) => ({
      // Initial state
      chatHistories: {
        soc: [],
        'service-letter': [],
        'soc-simple': [],
        'reply-letter': [],
      },
      sessions: {
        soc: null,
        'service-letter': null,
        'soc-simple': null,
        'reply-letter': null,
      },

      // Chat history actions
      setChatHistory: (type, history) =>
        set((state) => ({
          chatHistories: {
            ...state.chatHistories,
            [type]: history,
          },
        })),

      addChatMessage: (type, message) =>
        set((state) => ({
          chatHistories: {
            ...state.chatHistories,
            [type]: [...state.chatHistories[type], message],
          },
        })),

      updateChatMessage: (type, messageId, updates) =>
        set((state) => ({
          chatHistories: {
            ...state.chatHistories,
            [type]: state.chatHistories[type].map((msg) =>
              msg.id === messageId ? { ...msg, ...updates } : msg
            ),
          },
        })),

      removeChatMessage: (type, messageId) =>
        set((state) => ({
          chatHistories: {
            ...state.chatHistories,
            [type]: state.chatHistories[type].filter((msg) => msg.id !== messageId),
          },
        })),

      clearChatHistory: (type) =>
        set((state) => ({
          chatHistories: {
            ...state.chatHistories,
            [type]: [],
          },
        })),

      // Session actions
      setSession: (type, sessionId) =>
        set((state) => ({
          sessions: {
            ...state.sessions,
            [type]: sessionId,
          },
        })),

      getChatHistory: (type) => {
        return get().chatHistories[type];
      },

      getSession: (type) => {
        return get().sessions[type];
      },
    }),
    {
      name: 'doc-generator-store',
      // Custom serialization to handle Date objects
      partialize: (state) => ({
        chatHistories: {
          soc: state.chatHistories.soc.map((msg) => ({
            ...msg,
            timestamp: msg.timestamp instanceof Date ? msg.timestamp.toISOString() : msg.timestamp,
          })),
          'service-letter': state.chatHistories['service-letter'].map((msg) => ({
            ...msg,
            timestamp: msg.timestamp instanceof Date ? msg.timestamp.toISOString() : msg.timestamp,
          })),
          'soc-simple': state.chatHistories['soc-simple'].map((msg) => ({
            ...msg,
            timestamp: msg.timestamp instanceof Date ? msg.timestamp.toISOString() : msg.timestamp,
          })),
          'reply-letter': (state.chatHistories['reply-letter'] || []).map((msg) => ({
            ...msg,
            timestamp: msg.timestamp instanceof Date ? msg.timestamp.toISOString() : msg.timestamp,
          })),
        },
        sessions: state.sessions,
      }),
      // Custom deserialization to restore Date objects and clear reply-letter session (backend does not persist it)
      onRehydrateStorage: () => (state) => {
        if (state) {
          state.sessions['reply-letter'] = null;
          state.chatHistories['reply-letter'] = [];
          // Convert ISO strings back to Date objects
          (['soc', 'service-letter', 'soc-simple', 'reply-letter'] as DocumentType[]).forEach((docType) => {
            if (state.chatHistories[docType]) {
              state.chatHistories[docType] = state.chatHistories[docType].map((msg: ChatMessage & { timestamp?: string | Date }) => ({
                ...msg,
                timestamp: typeof msg.timestamp === 'string' ? new Date(msg.timestamp) : msg.timestamp,
              }));
            }
          });
        }
      },
    }
  )
);
