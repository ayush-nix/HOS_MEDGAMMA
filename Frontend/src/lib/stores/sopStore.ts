import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { isSynopsisQuery } from '@/lib/chatUtils';

export interface SOPChatMessage {
  id: string;
  type: 'question' | 'answer';
  content: string;
  timestamp: Date;
  sourceChunks?: string[];
  loading?: boolean;
  sourceTooltips?: string[];
}

export interface CategorySession {
  chatHistory: SOPChatMessage[];
  currentQuestion: string;
}

export interface Category {
  id: string;
  name: string;
  description: string;
  icon: string;
}

// Multi-bot selection types
export interface MultiBotSelection {
  categoryName: string;
  botName: string;
  description: string;
}

function getMultiBotSessionId(bots: MultiBotSelection[]): string | null {
  if (!bots || bots.length === 0) return null;
  // Deterministic key so the same bot-set always maps to the same session.
  // Keep current delimiter scheme to avoid breaking persisted sessions.
  return `multibot_${bots.map((b) => b.botName).sort().join('_')}`;
}

interface SOPState {
  // Core state
  chatId: number | null;
  selectedCategory: Category | null;
  categorySessions: Record<string, CategorySession>;
  hasStartedNewChat: boolean;
  rightPanelView: 'chat' | 'history';

  // Multi-bot mode state
  isMultiBotMode: boolean;
  selectedBots: MultiBotSelection[];
  multiBotSessionId: string | null;
  isMultiBotSessionLocked: boolean; // When true, bot selection is locked for the session

  // Actions
  setChatId: (chatId: number | null) => void;
  setSelectedCategory: (category: Category | null) => void;
  setHasStartedNewChat: (started: boolean) => void;
  setRightPanelView: (view: 'chat' | 'history') => void;

  // Multi-bot mode actions
  setMultiBotMode: (enabled: boolean) => void;
  addBotToSelection: (bot: MultiBotSelection) => void;
  removeBotFromSelection: (botName: string) => void;
  clearBotSelection: () => void;
  getMultiBotSessionKey: () => string;
  lockMultiBotSession: () => void;
  unlockMultiBotSession: () => void;

  // Session management
  updateCategorySession: (categoryId: string, updates: Partial<CategorySession>) => void;
  getCurrentSession: () => CategorySession | null;
  addMessage: (categoryId: string, message: SOPChatMessage) => void;
  updateMessage: (categoryId: string, messageId: string, updates: Partial<SOPChatMessage>) => void;
  removeMessage: (categoryId: string, messageId: string) => void;
  clearCategoryChat: (categoryId: string) => void;
  setCurrentQuestion: (categoryId: string, question: string) => void;

  // Chat lifecycle
  startNewChat: () => void;
  clearAllSessions: () => void;
  loadChatSession: (chatSession: any) => void;  // eslint-disable-line @typescript-eslint/no-explicit-any
}

export const useSOPStore = create<SOPState>()(
  persist(
    (set, get) => ({
      // Initial state
      chatId: null,
      selectedCategory: null,
      categorySessions: {},
      hasStartedNewChat: false,
      rightPanelView: 'chat',

      // Multi-bot mode initial state
      isMultiBotMode: false,
      selectedBots: [],
      multiBotSessionId: null,
      isMultiBotSessionLocked: false,

      // Basic setters
      setChatId: (chatId) => set({ chatId }),
      setSelectedCategory: (category) => set({ selectedCategory: category }),
      setHasStartedNewChat: (started) => set({ hasStartedNewChat: started }),
      setRightPanelView: (view) => set({ rightPanelView: view }),

      // Multi-bot mode actions
      setMultiBotMode: (enabled) =>
        set((state) => {
          // Don't allow mode change if session is locked
          if (state.isMultiBotSessionLocked) return state;
          
          if (enabled) {
            // Entering multi-bot mode: clear single-bot selection and use deterministic session id.
            const sessionId = getMultiBotSessionId(state.selectedBots);
            return {
              isMultiBotMode: true,
              selectedCategory: null,
              selectedBots: state.selectedBots,
              multiBotSessionId: sessionId,
            };
          }

          // Exiting multi-bot mode: clear multi-bot selection & session id.
          return {
            isMultiBotMode: false,
            selectedBots: [],
            multiBotSessionId: null,
            isMultiBotSessionLocked: false,
          };
        }),

      addBotToSelection: (bot) => set((state) => {
        // Don't allow changes if session is locked
        if (!state.isMultiBotMode || state.isMultiBotSessionLocked) return state;
        // Prevent duplicates
        if (state.selectedBots.some(b => b.botName === bot.botName)) {
          return state;
        }
        // Max 5 bots limit
        if (state.selectedBots.length >= 5) {
          return state;
        }
        const newBots = [...state.selectedBots, bot];
        const sessionId = getMultiBotSessionId(newBots);
        return {
          selectedBots: newBots,
          multiBotSessionId: sessionId,
        };
      }),

      removeBotFromSelection: (botName) => set((state) => {
        // Don't allow changes if session is locked
        if (!state.isMultiBotMode || state.isMultiBotSessionLocked) return state;
        const newBots = state.selectedBots.filter(b => b.botName !== botName);
        const sessionId = getMultiBotSessionId(newBots);
        return {
          selectedBots: newBots,
          multiBotSessionId: sessionId,
        };
      }),

      clearBotSelection: () => set((state) => {
        // Don't allow clearing if session is locked
        if (state.isMultiBotSessionLocked) return state;
        return {
          selectedBots: [],
          multiBotSessionId: null,
        };
      }),

      getMultiBotSessionKey: () => {
        const { selectedBots } = get();
        return getMultiBotSessionId(selectedBots) || '';
      },

      lockMultiBotSession: () => set({ isMultiBotSessionLocked: true }),
      
      unlockMultiBotSession: () => set({ isMultiBotSessionLocked: false }),

      // Session management
      updateCategorySession: (categoryId, updates) =>
        set((state) => ({
          categorySessions: {
            ...state.categorySessions,
            [categoryId]: {
              chatHistory: state.categorySessions[categoryId]?.chatHistory || [],
              currentQuestion: state.categorySessions[categoryId]?.currentQuestion || '',
              ...updates,
            },
          },
        })),

      getCurrentSession: () => {
        const { selectedCategory, categorySessions, isMultiBotMode, multiBotSessionId } = get();
        // In multi-bot mode, use the combined session ID
        if (isMultiBotMode) {
          const key = multiBotSessionId || getMultiBotSessionId(get().selectedBots);
          return key ? categorySessions[key] || null : null;
        }
        return selectedCategory ? categorySessions[selectedCategory.id] || null : null;
      },

      addMessage: (categoryId, message) =>
        set((state) => {
          const currentSession = state.categorySessions[categoryId] || {
            chatHistory: [],
            currentQuestion: '',
          };
          return {
            categorySessions: {
              ...state.categorySessions,
              [categoryId]: {
                ...currentSession,
                chatHistory: [...currentSession.chatHistory, message],
              },
            },
          };
        }),

      updateMessage: (categoryId, messageId, updates) =>
        set((state) => {
          const currentSession = state.categorySessions[categoryId];
          if (!currentSession) return state;

          return {
            categorySessions: {
              ...state.categorySessions,
              [categoryId]: {
                ...currentSession,
                chatHistory: currentSession.chatHistory.map((msg) =>
                  msg.id === messageId ? { ...msg, ...updates } : msg
                ),
              },
            },
          };
        }),

      removeMessage: (categoryId, messageId) =>
        set((state) => {
          const currentSession = state.categorySessions[categoryId];
          if (!currentSession) return state;

          return {
            categorySessions: {
              ...state.categorySessions,
              [categoryId]: {
                ...currentSession,
                chatHistory: currentSession.chatHistory.filter((msg) => msg.id !== messageId),
              },
            },
          };
        }),

      clearCategoryChat: (categoryId) =>
        set((state) => ({
          categorySessions: {
            ...state.categorySessions,
            [categoryId]: {
              chatHistory: [],
              currentQuestion: '',
            },
          },
        })),

      setCurrentQuestion: (categoryId, question) =>
        set((state) => ({
          categorySessions: {
            ...state.categorySessions,
            [categoryId]: {
              chatHistory: state.categorySessions[categoryId]?.chatHistory || [],
              currentQuestion: question,
            },
          },
        })),

      // Chat lifecycle
      startNewChat: () =>
        set({
          selectedCategory: null,
          hasStartedNewChat: true,
          rightPanelView: 'chat',
          // Don't clear categorySessions - keep existing chats
        }),

      clearAllSessions: () =>
        set({
          chatId: null,
          selectedCategory: null,
          categorySessions: {},
          hasStartedNewChat: false,
          rightPanelView: 'chat',
          isMultiBotMode: false,
          selectedBots: [],
          multiBotSessionId: null,
          isMultiBotSessionLocked: false,
        }),

      loadChatSession: (chatSession) => {
        // Reconstruct source chunk labels & tooltips from the persisted `context`
        // list so badges appear on answers loaded from chat history. Page numbers
        // from PyPDFLoader are 0-indexed in metadata, so display as 1-indexed.
        const extractSources = (context: any[] | undefined): { chunks: string[]; tooltips: string[] } => { // eslint-disable-line @typescript-eslint/no-explicit-any
          if (!Array.isArray(context)) return { chunks: [], tooltips: [] };
          const chunks: string[] = [];
          const tooltips: string[] = [];
          for (const item of context) {
            const source = item?.metadata?.source || '';
            const pageNum = item?.metadata?.page;
            const page = typeof pageNum === 'number' ? ` (page ${pageNum + 1})` : '';
            const base = (source.split('/').pop() || '') + page;
            if (!base || base === ' (page undefined)') continue;
            chunks.push(base);
            tooltips.push(
              (item?.page_content || '').toString().trim().slice(0, 300) ||
                'No preview available for this source.'
            );
          }
          return { chunks, tooltips };
        };

        // Skip rendering "give me the synopsis" - only show the answer
        const convertedHistory: SOPChatMessage[] = chatSession.history.flatMap((entry: any, index: number) => { // eslint-disable-line @typescript-eslint/no-explicit-any
          const skipQuestion = isSynopsisQuery(entry.query);
          const messages: SOPChatMessage[] = [];
          if (!skipQuestion) {
            messages.push({
              id: `${chatSession.chat_id}-q-${index}`,
              type: 'question' as const,
              content: entry.query,
              timestamp: new Date(entry.timestamp || chatSession.created_at),
              loading: false,
            });
          }
          let sourceChunks: string[] = entry.sourceChunks || [];
          let sourceTooltips: string[] = entry.sourceTooltips || [];
          if (sourceChunks.length === 0) {
            const extracted = extractSources(entry.context);
            sourceChunks = extracted.chunks;
            sourceTooltips = extracted.tooltips;
          }
          messages.push({
            id: `${chatSession.chat_id}-a-${index}`,
            type: 'answer' as const,
            content: entry.answer,
            timestamp: new Date(entry.timestamp || chatSession.created_at),
            loading: false,
            sourceChunks,
            sourceTooltips,
          });
          return messages;
        });

        const firstEntry = chatSession.history[0];
        if (firstEntry && firstEntry.domain) {
          // Both id and name must be the bot (domain) name — this is the key used
          // throughout the store to identify sessions (e.g. categorySessions[botName]).
          // Using category.name here (the group name like "Infantry") was wrong
          // and would cause the chat header and session lookup to show the wrong label.
          const categoryInfo: Category = {
            id: firstEntry.domain.name,
            name: firstEntry.domain.name,
            description: firstEntry.domain.description || '',
            icon: 'Bot',
          };

          set((state) => ({
            chatId: chatSession.chat_id,
            selectedCategory: categoryInfo,
            categorySessions: {
              ...state.categorySessions,
              [categoryInfo.id]: {
                chatHistory: convertedHistory,
                currentQuestion: '',
              },
            },
            hasStartedNewChat: true,
            rightPanelView: 'chat',
            // Exit multi-bot mode when loading a single-bot session, otherwise
            // getActiveSessionKey would resolve to a stale multi-bot key and
            // follow-up submissions / source clicks would target the wrong bot.
            isMultiBotMode: false,
            selectedBots: [],
            multiBotSessionId: null,
            isMultiBotSessionLocked: false,
          }));
        }
      },
    }),
    {
      name: 'sop-compendium-store',
      partialize: (state) => ({
        // Persist everything except transient UI state
        chatId: state.chatId,
        categorySessions: state.categorySessions,
        hasStartedNewChat: state.hasStartedNewChat,
        selectedCategory: state.selectedCategory,
        // Multi-bot mode persistence
        isMultiBotMode: state.isMultiBotMode,
        selectedBots: state.selectedBots,
        multiBotSessionId: state.multiBotSessionId,
        isMultiBotSessionLocked: state.isMultiBotSessionLocked,
      }),
      onRehydrateStorage: () => (state) => {
        // Convert timestamp strings back to Date objects after rehydration
        if (state?.categorySessions) {
          const rehydratedSessions: Record<string, CategorySession> = {};

          Object.entries(state.categorySessions).forEach(([categoryId, session]) => {
            rehydratedSessions[categoryId] = {
              ...session,
              chatHistory: session.chatHistory.map((msg) => ({
                ...msg,
                timestamp: new Date(msg.timestamp),
              })),
            };
          });

          state.categorySessions = rehydratedSessions;
        }

        // Ensure multi-bot session id is deterministic after rehydrate.
        if (state?.isMultiBotMode) {
          state.multiBotSessionId = getMultiBotSessionId(state.selectedBots || []);
        }
      },
    }
  )
);