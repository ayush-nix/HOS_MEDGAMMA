import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { isSynopsisQuery } from '@/lib/chatUtils';

export interface ChatMessage {
  id: string;
  type: 'question' | 'answer';
  content: string | string[];
  timestamp: Date;
  loading?: boolean;
  sourceChunks?: string[];
  sourceTooltips?: string[];
}

export interface UploadedFile {
  id: string;
  file: File;
  uploadedAt: Date;
  isProcessing: boolean;
}

// Types for persisted state (what gets stored in localStorage)
interface PersistedUploadedFile {
  id: string;
  name: string;
  uploadedAt: string;
  isProcessing: boolean;
}

interface DocQueryState {
  // State
  chatId: number | null;
  chatName: string;
  chatHistory: ChatMessage[];
  uploadedFiles: UploadedFile[];
  selectedFile: UploadedFile | null;
  rightPanelView: 'preview' | 'history';
  hasStartedNewChat: boolean;
  requestedPage: number | null;

  // Actions
  setChatId: (chatId: number | null) => void;
  setChatName: (chatName: string) => void;
  setChatHistory: (chatHistory: ChatMessage[]) => void;
  addChatMessage: (message: ChatMessage) => void;
  updateChatMessage: (id: string, updates: Partial<ChatMessage>) => void;
  removeChatMessage: (id: string) => void;
  clearChatHistory: () => void;

  setUploadedFiles: (files: UploadedFile[]) => void;
  addUploadedFile: (file: UploadedFile) => void;
  removeUploadedFile: (fileId: string) => void;
  updateUploadedFile: (fileId: string, updates: Partial<UploadedFile>) => void;
  clearUploadedFiles: () => void;

  setSelectedFile: (file: UploadedFile | null) => void;
  setRightPanelView: (view: 'preview' | 'history') => void;
  setHasStartedNewChat: (started: boolean) => void;
  setRequestedPage: (page: number | null) => void;

  // Session management
  clearSession: () => void;
  startNewChat: () => void;
  loadChatSession: (chatSession: any) => void;  // eslint-disable-line @typescript-eslint/no-explicit-any
}

export const useDocQueryStore = create<DocQueryState>()(
  persist(
    (set) => ({
      // Initial state
      chatId: null,
      chatName: 'New Chat',
      chatHistory: [],
      uploadedFiles: [],
      selectedFile: null,
      rightPanelView: 'preview',
      hasStartedNewChat: false,
      requestedPage: null,

      // Chat ID actions
      setChatId: (chatId) => set({ chatId }),
      setChatName: (chatName) => set({ chatName }),

      // Chat history actions
      setChatHistory: (chatHistory) => set({ chatHistory }),
      addChatMessage: (message) =>
        set((state) => ({
          chatHistory: [...state.chatHistory, message],
        })),
      updateChatMessage: (id, updates) =>
        set((state) => ({
          chatHistory: state.chatHistory.map((msg) =>
            msg.id === id ? { ...msg, ...updates } : msg
          ),
        })),
      removeChatMessage: (id) =>
        set((state) => ({
          chatHistory: state.chatHistory.filter((msg) => msg.id !== id),
        })),
      clearChatHistory: () => set({ chatHistory: [] }),

      // Uploaded files actions
      setUploadedFiles: (files) => set({ uploadedFiles: files }),
      addUploadedFile: (file) =>
        set((state) => ({
          uploadedFiles: [...state.uploadedFiles, file],
        })),
      removeUploadedFile: (fileId) =>
        set((state) => {
          const newFiles = state.uploadedFiles.filter((f) => f.id !== fileId);
          const newSelectedFile = state.selectedFile?.id === fileId ? null : state.selectedFile;
          return {
            uploadedFiles: newFiles,
            selectedFile: newSelectedFile,
          };
        }),
      updateUploadedFile: (fileId, updates) =>
        set((state) => ({
          uploadedFiles: state.uploadedFiles.map((f) =>
            f.id === fileId ? { ...f, ...updates } : f
          ),
        })),
      clearUploadedFiles: () => set({ uploadedFiles: [], selectedFile: null }),

      // UI state actions
      setSelectedFile: (file) => set({ selectedFile: file }),
      setRightPanelView: (view) => set({ rightPanelView: view }),
      setHasStartedNewChat: (started) => set({ hasStartedNewChat: started }),
      setRequestedPage: (page) => set({ requestedPage: page }),

      // Session management
      clearSession: () =>
        set({
          chatId: null,
          chatName: 'New Chat',
          chatHistory: [],
          uploadedFiles: [],
          selectedFile: null,
          rightPanelView: 'preview',
          hasStartedNewChat: false,
          requestedPage: null,
        }),

      startNewChat: () =>
        set({
          chatName: 'New Chat',
          chatHistory: [],
          uploadedFiles: [],
          selectedFile: null,
          rightPanelView: 'preview',
          hasStartedNewChat: true,
          requestedPage: null,
        }),

      loadChatSession: (chatSession) => {
        // Reconstruct source chunk labels from the persisted `context` list so
        // badges appear on answers loaded from chat history. Page numbers from
        // PyPDFLoader are 0-indexed in metadata, so display as 1-indexed.
        const extractSourceChunks = (context: any[] | undefined): string[] => { // eslint-disable-line @typescript-eslint/no-explicit-any
          if (!Array.isArray(context)) return [];
          return context
            .map((item: any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
              const source = item?.metadata?.source || '';
              const pageNum = item?.metadata?.page;
              const page = typeof pageNum === 'number' ? ` (page ${pageNum + 1})` : '';
              const base = source.split('/').pop() || '';
              return base ? base + page : '';
            })
            .filter((s: string) => Boolean(s));
        };

        // Convert the historical chat session to current state format
        // Skip rendering "give me the synopsis" - only show the answer
        const convertedHistory: ChatMessage[] = chatSession.history.flatMap((qa: any, index: number) => { // eslint-disable-line @typescript-eslint/no-explicit-any
          const skipQuestion = isSynopsisQuery(qa.query);
          const messages: ChatMessage[] = [];
          if (!skipQuestion) {
            messages.push({
              id: `${chatSession.chat_id}-q-${index}`,
              type: 'question' as const,
              content: qa.query,
              timestamp: new Date(qa.timestamp || chatSession.created_at),
              loading: false,
            });
          }
          const sourceChunks = qa.sourceChunks && qa.sourceChunks.length > 0
            ? qa.sourceChunks
            : extractSourceChunks(qa.context);
          messages.push({
            id: `${chatSession.chat_id}-a-${index}`,
            type: 'answer' as const,
            content: qa.answer,
            timestamp: new Date(qa.timestamp || chatSession.created_at),
            loading: false,
            sourceChunks,
          });
          return messages;
        });

        // Convert file information to UploadedFile format (note: actual File objects can't be reconstructed)
        const convertedFiles: UploadedFile[] = chatSession.files.map((file: any, index: number) => ({  // eslint-disable-line @typescript-eslint/no-explicit-any
          id: `${chatSession.chat_id}-file-${index}`,
          file: new File([], file.filename, { type: file.mimetype }),
          uploadedAt: new Date(chatSession.created_at),
          isProcessing: false,
        }));

        set({
          chatId: chatSession.chat_id,
          chatName: chatSession.name
            || chatSession.history?.find((h: any) => h.query?.trim().toLowerCase() !== 'give me the synopsis')?.query?.slice(0, 50) // eslint-disable-line @typescript-eslint/no-explicit-any
            || 'New Chat',
          chatHistory: convertedHistory,
          uploadedFiles: convertedFiles,
          selectedFile: null,
          rightPanelView: 'preview',
          hasStartedNewChat: true,
          requestedPage: null,
        });
      },
    }),
    {
      name: 'doc-query-store',
      partialize: (state) => ({
        // Only persist these fields to localStorage
        chatId: state.chatId,
        chatName: state.chatName,
        chatHistory: state.chatHistory,
        hasStartedNewChat: state.hasStartedNewChat,
        uploadedFiles: state.uploadedFiles.map(
          (f): PersistedUploadedFile => ({
            id: f.id,
            name: f.file.name,
            uploadedAt: f.uploadedAt.toISOString(),
            isProcessing: f.isProcessing,
          })
        ),
      }),
      onRehydrateStorage: () => (state) => {
        // Restore File objects from stored file names
        if (state?.uploadedFiles) {
          const rehydratedFiles = (state.uploadedFiles as unknown as PersistedUploadedFile[]).map(
            (f: PersistedUploadedFile) => ({
              ...f,
              file: new File([], f.name), // Recreate File object
              uploadedAt: new Date(f.uploadedAt), // Convert back to Date
            })
          );
          state.uploadedFiles = rehydratedFiles;
        }

        // Convert timestamp strings back to Date objects
        if (state?.chatHistory) {
          const rehydratedHistory = (state.chatHistory as unknown as ChatMessage[]).map(
            (msg: ChatMessage) => ({
              ...msg,
              timestamp: new Date(msg.timestamp),
            })
          );
          state.chatHistory = rehydratedHistory;
        }
      },
    }
  )
);
