'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useRef, useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { MessageSquare, History, Plus, Expand, Minimize2, Users, User, X, Sparkles } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import SOPQueryInterface from '@/Components/UI/SOP/SOPQueryInterface';
import SOPQueryHistory from '@/Components/UI/SOP/SOPQueryHistory';
import SOPChatHistory from '@/Components/UI/SOP/SOPChatHistory';
import { Book } from 'lucide-react';
import MILBotSelector from '@/Components/UI/SOP/MILBotSelector';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { createSOPChat, getPublishedCategories, URL, downloadFile, updateSOPFeedback } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { isSynopsisQuery } from '@/lib/chatUtils';
import { useRouter } from 'next/navigation';
import { useSOPStore } from '@/lib/stores/sopStore';
import type { Category as StoreCategory, MultiBotSelection } from '@/lib/stores/sopStore';
import { suggestedQuestions } from '@/lib/data';
import ChatDownload from '@/Components/UI/ChatDownload';
import { Badge } from '@/Components/UI/Badge';

export type MILBot = {
  name: string;
  description: string;
  files: {
    filename: string;
  }[];
  is_private?: boolean;
};

export type Category = {
  category: string;
  domains: MILBot[];
};

export type SelectedBot = {
  categoryName: string;
  botName: string;
  description: string;
};

interface ContextItem {
  metadata?: {
    source?: string;
    page?: number;
  };
  page_content?: string;
}

const Compendium = () => {
  const {
    selectedCategory,
    hasStartedNewChat,
    rightPanelView,
    setChatId,
    chatId,
    setSelectedCategory,
    setRightPanelView,
    getCurrentSession,
    addMessage,
    removeMessage,
    clearCategoryChat,
    setCurrentQuestion,
    loadChatSession,
    // Multi-bot mode
    isMultiBotMode,
    selectedBots,
    multiBotSessionId,
    setMultiBotMode,
    addBotToSelection,
    removeBotFromSelection,
    clearBotSelection,
    getMultiBotSessionKey,
    isMultiBotSessionLocked,
    lockMultiBotSession,
  } = useSOPStore();

  const router = useRouter();
  const isInitialLoad = useRef(true);
  const [isClient, setIsClient] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);
  const [selectedBot, setSelectedBot] = useState<SelectedBot | null>(null);
  const [loadingCategories, setLoadingCategories] = useState(true);
  const [showSuggestedQuestions, setShowSuggestedQuestions] = useState(true);
  const [currentBotQuestions, setCurrentBotQuestions] = useState<string[]>([]);
  const [isExpanded, setIsExpanded] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const [messageMetadata, setMessageMetadata] = useState<Record<string, { query_id: string }>>({})
  const [showMultiBotModal, setShowMultiBotModal] = useState(false);

  const currentSession = getCurrentSession();
  const chatHistory = currentSession?.chatHistory || [];
  const currentQuestion = currentSession?.currentQuestion || '';

  // Get the active session key based on mode
  const getActiveSessionKey = () => {
    if (isMultiBotMode) {
      // Prefer deterministic store-derived key (covers cases where multiBotSessionId hasn't been set yet).
      return getMultiBotSessionKey() || multiBotSessionId || '';
    }
    return selectedCategory?.id || '';
  };

  const getAllPublishedCategories = async () => {
    try {
      setLoadingCategories(true);
      const response = await axios.get(getPublishedCategories, { withCredentials: true });
      setCategories(response.data);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    } finally {
      setLoadingCategories(false);
    }
  };


  useEffect(() => {
    setIsClient(true);
    getAllPublishedCategories();

    // Show multi-bot announcement modal on first visit
    const hasSeenMultiBotAnnouncement = localStorage.getItem('multiBotAnnouncementSeen');
    if (!hasSeenMultiBotAnnouncement) {
      // Show modal after a brief delay to allow page to load
      setTimeout(() => {
        setShowMultiBotModal(true);
      }, 1000);
    }

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (isInitialLoad.current) {
      // Auto-start a new chat if arriving after login or session timeout
      try {
        const entrySource = sessionStorage.getItem('entrySource');
        const isNewLogin = sessionStorage.getItem('newLogin_sop') === 'true';
        if (entrySource === 'login' || entrySource === 'sessionLoggedOut' || isNewLogin) {
          sessionStorage.removeItem('entrySource');
          sessionStorage.removeItem('newLogin_sop');
          // Start a completely fresh SOP chat session
          (async () => {
            try {
              const res = await axios.post(`${createSOPChat}`, null, { withCredentials: true });
              const newChatId = res.data.chat_id;
              useSOPStore.getState().clearAllSessions();
              setChatId(newChatId);
              useSOPStore.setState({ hasStartedNewChat: true, selectedCategory: null });
              toast({ title: 'New chat started', description: 'You can now select a MIL bot' });
            } catch (error) {
              sessionLoggedOut(error, toast, router);
            }
          })();
          isInitialLoad.current = false;
          return; // Skip the normal onboarding toasts
        }
      } catch {}
      const store = useSOPStore.getState();

      // If there are existing category sessions, allow user to continue
      const hasExistingSessions = Object.keys(store.categorySessions).length > 0;
      const hasRunningSession = Boolean(store.chatId);

      if (hasExistingSessions && store.hasStartedNewChat && hasRunningSession) {
        // User has existing chats and was in a session, welcome them back
        toast({
          title: 'Welcome back!',
          description: 'You can continue with existing chats or start a new one',
        });
      } else if (hasExistingSessions && !store.hasStartedNewChat && hasRunningSession) {
        // User has saved chats but wasn't in an active session
        useSOPStore.setState({ hasStartedNewChat: true });
        toast({
          title: 'Previous chats found',
          description: 'Select a category to continue or start a new chat',
        });
      } else {
        useSOPStore.setState({ hasStartedNewChat: false, selectedCategory: null });
        // No running session (even if history exists) — auto-create one
        (async () => {
          try {
            const res = await axios.post(`${createSOPChat}`, null, { withCredentials: true });
            const newChatId = res.data.chat_id;
            setChatId(newChatId);
            useSOPStore.setState({ hasStartedNewChat: true });
          } catch (error) {
            sessionLoggedOut(error, toast, router);
          }
        })();
      }

      isInitialLoad.current = false;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Rehydrate local `selectedBot` from the persisted Zustand state after events
  // like duplicating a browser tab or a full page reload. Without this, the
  // single-bot chat would appear to be loaded (chatHistory, selectedCategory
  // etc. are persisted) but clicking follow-ups or source chunks would no-op
  // because `selectedBot` is local component state and starts as `null`.
  useEffect(() => {
    if (selectedBot) return;
    if (isMultiBotMode) return;
    if (!selectedCategory) return;
    if (categories.length === 0) return;
    const botName = selectedCategory.name;
    for (const cat of categories) {
      const bot = cat.domains.find((d) => d.name === botName);
      if (bot) {
        setSelectedBot({
          categoryName: cat.category,
          botName: bot.name,
          description: bot.description || selectedCategory.description || '',
        });
        return;
      }
    }
  }, [categories, selectedCategory, isMultiBotMode, selectedBot]);

  const handleSourceClick = async (chunk: string) => {
    if (!selectedBot) return;

    // chunk format: "filename.pdf (page X)" or just filename
    const match = chunk.match(/^(.*)\s*\(page\s*(\d+)\)/i);
    const fileNameFromChunk = match ? match[1].trim() : chunk.trim();
    const pageFromChunk = match ? parseInt(match[2], 10) : undefined;

    try {
      const formData = new FormData();
      formData.append('filename', fileNameFromChunk);
      formData.append('domain', selectedBot.botName);

      const response = await axios.post(downloadFile, formData, {
        withCredentials: true,
        responseType: 'blob',
      });

      const ext = fileNameFromChunk.split('.').pop()?.toLowerCase() || '';
      const mimeTypes: Record<string, string> = {
        pdf: 'application/pdf',
        txt: 'text/plain',
        docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        doc: 'application/msword',
      };
      const mimeType = mimeTypes[ext] || 'application/octet-stream';

      const blob = new Blob([response.data], { type: mimeType });
      const url = window.URL.createObjectURL(blob);
      const finalUrl = pageFromChunk ? `${url}#page=${pageFromChunk}` : url;
      window.open(finalUrl, '_blank', 'noopener,noreferrer');

      // Give the new tab some time to load before revoking the URL
      setTimeout(() => {
        window.URL.revokeObjectURL(url);
      }, 60000);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  // Handle multi-bot toggle
  const handleMultiBotToggle = (bot: MultiBotSelection) => {
    // Don't allow bot selection changes if session is locked
    if (isMultiBotSessionLocked) {
      toast({
        title: 'Session locked',
        description: 'Start a new chat to change bot selection',
        variant: 'destructive',
      });
      return;
    }

    const isAlreadySelected = selectedBots.some(b => b.botName === bot.botName);
    
    if (isAlreadySelected) {
      removeBotFromSelection(bot.botName);
      toast({
        title: 'Bot removed',
        description: `${bot.botName} removed from selection`,
      });
    } else {
      // Check max 5 bots limit
      if (selectedBots.length >= 5) {
        toast({
          title: 'Maximum bots reached',
          description: 'You can select up to 5 bots at once',
          variant: 'destructive',
        });
        return;
      }
      addBotToSelection(bot);
      toast({
        title: 'Bot added',
        description: `${bot.botName} added to selection (${selectedBots.length + 1}/5)`,
      });
    }
    setShowSuggestedQuestions(true);
  };

  // Toggle multi-bot mode
  const handleToggleMultiBotMode = () => {
    // Don't allow mode toggle if session is locked
    if (isMultiBotSessionLocked) {
      toast({
        title: 'Session locked',
        description: 'Start a new chat to change mode',
        variant: 'destructive',
      });
      return;
    }

    const newMode = !isMultiBotMode;
    setMultiBotMode(newMode);
    
    if (newMode) {
      // Entering multi-bot mode - clear single selection
      setSelectedBot(null);
      toast({
        title: 'Multi-Bot Mode Enabled',
        description: 'Select multiple MIL bots, then click "New Chat" to begin',
      });
    } else {
      // Exiting multi-bot mode - clear multi-selection
      clearBotSelection();
      toast({
        title: 'Single Bot Mode',
        description: 'Select a single MIL bot to chat with',
      });
    }
  };

  const handleBotSelect = async (bot: SelectedBot) => {
    if (!hasStartedNewChat) {
      toast({
        title: 'Start a new chat first',
        description: "Please click 'New Chat' button before selecting a MIL bot",
        variant: 'destructive',
      });
      return;
    }
    setSelectedBot(bot);
    setShowSuggestedQuestions(true);

    // For backward compatibility with existing store structure, create a mock category
    const mockCategory: StoreCategory = {
      id: bot.botName,
      name: bot.botName,
      description: bot.description,
      icon: '🤖',
    };
    setSelectedCategory(mockCategory);

    // Check if synopsis already exists in the chat session
    const sessions = useSOPStore.getState().categorySessions;
    const existingSession = sessions[mockCategory.id];
    
    // Only fetch synopsis if there's no chat history for this bot
    if (!existingSession || existingSession.chatHistory.length === 0) {
      // Automatically send synopsis query and add to chat history
      try {
        // Add loading message
        const loadingMessage = {
          id: Date.now().toString(),
          type: 'answer' as const,
          content: '',
          timestamp: new Date(),
          loading: true,
        };
        addMessage(mockCategory.id, loadingMessage);

        const response = await axios.post(
          `${URL}/api/backend/sop/chats/${chatId}/query`,
          {
            domain: bot.botName,
            category: bot.categoryName,
            query: 'give me the synopsis',
          },
          { withCredentials: true }
        );

        const answer = response.data?.result?.answer;

        // Remove loading message
        removeMessage(mockCategory.id, loadingMessage.id);

        const rawSources: { label: string; tooltip: string }[] =
          response.data?.result?.context?.map((item: ContextItem) => {
            const source = item.metadata?.source || '';
            const page =
              item.metadata?.page !== undefined ? ` (page ${item.metadata.page + 1})` : '';
            const label = source.split('/').pop() + page;
            const tooltip =
              (item.page_content || '').trim().slice(0, 300) ||
              'No preview available for this source.';
            return { label, tooltip };
          }) || [];

        const filteredSources = rawSources.filter(
          (s: { label: string; tooltip: string }) =>
            s.label && s.label !== ' (page undefined)'
        );

        const sourceChunks = filteredSources.map(
          (s: { label: string; tooltip: string }) => s.label
        );
        const sourceTooltips = filteredSources.map(
          (s: { label: string; tooltip: string }) => s.tooltip
        );

        // Add synopsis answer message (without the question)
        const synopsisMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer' as const,
          content: answer,
          timestamp: new Date(),
          sourceChunks: sourceChunks,
          sourceTooltips: sourceTooltips,
        };

        addMessage(mockCategory.id, synopsisMessage);
      } catch (error: any) {   // eslint-disable-line @typescript-eslint/no-explicit-any
        const sessions = useSOPStore.getState().categorySessions;
        const session = sessions[mockCategory.id];
        if (session?.chatHistory?.length > 0) {
          const lastMessage = session.chatHistory[session.chatHistory.length - 1];
          if (lastMessage.loading) {
            removeMessage(mockCategory.id, lastMessage.id);
          }
        }

        // Handle deleted bot (404 = domain not found)
        if (error?.response?.status === 404) {
          setSelectedBot(null);
          useSOPStore.setState({ selectedCategory: null });
          getAllPublishedCategories();
          toast({
            title: 'MIL Bot Deleted',
            description: 'This MIL bot has been deleted by an administrator. Refreshing available bots.',
            variant: 'destructive',
          });
          return;
        }

        toast({
          title: 'Error',
          description: 'Failed to fetch MIL bot synopsis. Please try again.',
          variant: 'destructive',
        });
      }
    }
  };

  const handleStartNewChat = async () => {
    try {
      // In multi-bot mode with bots selected, lock the session and start chat
      if (isMultiBotMode && selectedBots.length > 0 && !isMultiBotSessionLocked) {
        const res = await axios.post(`${createSOPChat}`, null, {
          withCredentials: true,
        });
        const newChatId = res.data.chat_id;

        setChatId(newChatId);
        lockMultiBotSession(); // Lock the bot selection for this session
        setShowSuggestedQuestions(true);
        useSOPStore.setState({ hasStartedNewChat: true });

        toast({
          title: 'Multi-Bot Chat Started',
          description: `Chat session started with ${selectedBots.length} bot${selectedBots.length > 1 ? 's' : ''}`,
        });
        return;
      }

      // Clear all existing sessions to start completely fresh
      useSOPStore.getState().clearAllSessions();
      
      // Create new chat (clearAllSessions sets isMultiBotMode to false)
      const res = await axios.post(`${createSOPChat}`, null, {
        withCredentials: true,
      });
      const newChatId = res.data.chat_id;
      setChatId(newChatId);
      useSOPStore.setState({ hasStartedNewChat: true });
      
      setShowSuggestedQuestions(true);
      setCurrentBotQuestions([]); // Clear current bot questions
      setSelectedBot(null);

      toast({
        title: 'New chat started',
        description: 'All previous chats cleared. Starting fresh!',
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleQuestionSubmit = async (question: string) => {
    // Determine if we're in multi-bot mode or single mode
    const isMultiMode = isMultiBotMode && selectedBots.length > 0;
    const sessionKey = getActiveSessionKey();

    // Validate based on mode
    if (!question.trim()) return;
    if (isMultiMode) {
      if (selectedBots.length === 0) {
        toast({
          title: 'No bots selected',
          description: 'Please select at least one MIL bot in multi-bot mode',
          variant: 'destructive',
        });
        return;
      }
    } else {
      if (!selectedCategory || !selectedBot) return;
    }

    setIsLoading(true);
    setShowSuggestedQuestions(false);

    const questionMessage = {
      id: Date.now().toString(),
      type: 'question' as const,
      content: question,
      timestamp: new Date(),
    };

    // Don't show "give me the synopsis" - go straight to the response
    if (!isSynopsisQuery(question)) {
      addMessage(sessionKey, questionMessage);
    }

    // Add loading message
    const loadingMessage = {
      id: (Date.now() + 0.5).toString(),
      type: 'answer' as const,
      content: '',
      timestamp: new Date(),
      loading: true,
    };
    addMessage(sessionKey, loadingMessage);

    try {
      // Build the domain parameter - comma-separated for multi-bot mode
      const domainParam = isMultiMode 
        ? selectedBots.map(b => b.botName).join(',')
        : selectedBot!.botName;
      
      const categoryParam = isMultiMode
        ? selectedBots.map(b => b.categoryName).join(',')
        : selectedBot!.categoryName;

      const response = await axios.post(
        `${URL}/api/backend/sop/chats/${chatId}/query`,
        {
          domain: domainParam,
          category: categoryParam,
          query: questionMessage.content,
        },
        { withCredentials: true }
      );
      const answer = response.data?.result?.answer;

      // Remove loading message
      removeMessage(sessionKey, loadingMessage.id);

      const rawSources: { label: string; tooltip: string }[] =
        response.data?.result?.context?.map((item: ContextItem) => {
          const source = item.metadata?.source || '';
          const page =
            item.metadata?.page !== undefined ? ` (page ${item.metadata.page + 1})` : '';
          const label = source.split('/').pop() + page; // Get filename from path + page info
          const tooltip =
            (item.page_content || '').trim().slice(0, 300) ||
            'No preview available for this source.';
          return { label, tooltip };
        }) || [];

      const filteredSources = rawSources.filter(
        (s: { label: string; tooltip: string }) =>
          s.label && s.label !== ' (page undefined)'
      );

      const sourceChunks = filteredSources.map(
        (s: { label: string; tooltip: string }) => s.label
      );
      const sourceTooltips = filteredSources.map(
        (s: { label: string; tooltip: string }) => s.tooltip
      );

      // Add actual answer message
      const answerMessage = {
        id: (Date.now() + 1).toString(),
        type: 'answer' as const,
        content: answer,
        timestamp: new Date(),
        sourceChunks: sourceChunks,
        sourceTooltips: sourceTooltips,
      };

      addMessage(sessionKey, answerMessage);
      setCurrentQuestion(sessionKey, '');
      
      const queryId = response.data?.result?.query_id || answerMessage.id;
      const isSynopsis = response.data?.result?.is_synopsis || false;
      
      if (!isSynopsis) {
        setMessageMetadata(prev => ({
          ...prev,
          [answerMessage.id]: {
            query_id: queryId,
          },
        }));
      }

    } catch (error: any) {// eslint-disable-line @typescript-eslint/no-explicit-any

      // Remove loading message on error
      removeMessage(sessionKey, loadingMessage.id);

      // Handle deleted bot (404 = domain not found)
      if (error?.response?.status === 404) {
        setSelectedBot(null);
        useSOPStore.setState({ selectedCategory: null });
        getAllPublishedCategories();
        toast({
          title: 'MIL Bot Deleted',
          description: 'This MIL bot has been deleted by an administrator. Refreshing available bots.',
          variant: 'destructive',
        });
      // Handle 500 internal server error specifically
      } else if (error?.response?.status === 500) {
        const errorMessage = {
          id: (Date.now() + 2).toString(),
          type: 'answer' as const,
          content:
            'I apologize, but our AI model is currently experiencing technical difficulties. Please try again in a few moments.',
          timestamp: new Date(),
        };
        addMessage(sessionKey, errorMessage);
        toast({
          title: 'Model Error',
          description: 'AI service temporarily unavailable. Please try again.',
          variant: 'destructive',
        });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleClearChat = () => {
    const sessionKey = getActiveSessionKey();
    if (!sessionKey) return;

    clearCategoryChat(sessionKey);
    toast({
      title: 'Chat cleared',
      description: 'You can start a new conversation',
    });
  };

  const handleSetCurrentQuestion = (question: string) => {
    const sessionKey = getActiveSessionKey();
    if (!sessionKey) return;
    setCurrentQuestion(sessionKey, question);
  };

  const handleLoadChatSession = async (chatSession: any) => {  // eslint-disable-line @typescript-eslint/no-explicit-any
    loadChatSession(chatSession);
    setChatId(chatSession.chat_id);
    setShowSuggestedQuestions(false);

    if (chatSession.history && chatSession.history.length > 0) {
      const firstEntry = chatSession.history[0];
      if (firstEntry.domain && firstEntry.category) {
        const loadedBot: SelectedBot = {
          categoryName: firstEntry.category.name,
          botName: firstEntry.domain.name,
          description: firstEntry.domain.description || '',
        };
        setSelectedBot(loadedBot);
      }
      // Clear feedback metadata when loading old chats
      // Like/dislike buttons are only available for current chat session
      setMessageMetadata({});
    }
  };
  
  const handleFeedback = async (messageId: string, feedback: number) => {
    const metadata = messageMetadata[messageId];
    if (!metadata) {
      return;
    }
    
    try {
      await axios.post(
        `${URL}${updateSOPFeedback}`,
        {
          query_id: metadata.query_id,
          feedback: feedback,
        },
        { withCredentials: true }
      );
      
      // Optional: show toast notification
      if (feedback === 1) {
        toast({
          title: 'Feedback received',
          description: 'Thanks for the positive feedback!',
        });
      } else if (feedback === -1) {
        toast({
          title: 'Feedback received',
          description: 'Thanks for the feedback. We\'ll work on improving!',
        });
      }
    } catch {
      toast({
        title: 'Error',
        description: 'Failed to submit feedback',
        variant: 'destructive',
      });
    }
  };

  const handleCloseMultiBotModal = () => {
    setShowMultiBotModal(false);
    localStorage.setItem('multiBotAnnouncementSeen', 'true');
  };

  return (
    <>
      {/* Multi-Bot Selection Announcement Modal */}
      <AnimatePresence>
        {showMultiBotModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={handleCloseMultiBotModal}
              className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            />

            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 20 }}
              transition={{ duration: 0.3, ease: 'easeOut' }}
              className="relative w-full max-w-lg"
            >
              <div className="bg-white dark:bg-army-forest rounded-lg shadow-2xl border-2 border-army-olive dark:border-army-arcade-yellow/50 overflow-hidden">
                {/* Header */}
                <div className="relative bg-gradient-to-r from-army-olive to-army-forest p-6">
                  <button
                    onClick={handleCloseMultiBotModal}
                    className="absolute right-4 top-4 rounded-full p-1.5 hover:bg-white/20 transition-colors"
                    aria-label="Close"
                  >
                    <X className="h-5 w-5 text-white" />
                  </button>

                  <div className="flex items-start gap-3">
                    <div className="flex-shrink-0 w-12 h-12 rounded-full bg-army-arcade-yellow/20 flex items-center justify-center">
                      <Sparkles className="h-6 w-6 text-army-arcade-yellow" />
                    </div>
                    <div className="flex-1 pt-1">
                      <h2 className="text-xl font-bold text-white mb-1">
                        New Feature: Multi-Bot Selection
                      </h2>
                      <p className="text-sm text-white/90">
                        Chat with multiple MIL bots simultaneously!
                      </p>
                    </div>
                  </div>
                </div>

                {/* Content */}
                <div className="p-6">
                  <div className="space-y-4">
                    <div className="flex items-start gap-3">
                      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-army-olive/10 flex items-center justify-center mt-0.5">
                        <span className="text-sm font-semibold text-army-olive">1</span>
                      </div>
                      <div>
                        <p className="text-sm text-gray-700 dark:text-gray-200">
                          Click the <strong>Enable Multi Bot</strong> button in the left panel to switch to multi-bot mode
                        </p>
                      </div>
                    </div>

                    <div className="flex items-start gap-3">
                      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-army-olive/10 flex items-center justify-center mt-0.5">
                        <span className="text-sm font-semibold text-army-olive">2</span>
                      </div>
                      <div>
                        <p className="text-sm text-gray-700 dark:text-gray-200">
                          Select multiple MIL bots from the categories by clicking on them. You can also <strong>search for bots using the search bar</strong> to quickly find specific ones.
                        </p>
                        <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                          <strong>Note:</strong> Maximum 5 bots can be selected at once for optimal performance.
                        </p>
                      </div>
                    </div>

                    <div className="flex items-start gap-3">
                      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-army-olive/10 flex items-center justify-center mt-0.5">
                        <span className="text-sm font-semibold text-army-olive">3</span>
                      </div>
                      <div>
                        <p className="text-sm text-gray-700 dark:text-gray-200">
                          Click <strong>New Chat</strong> to start chatting with all selected bots at once
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="mt-6 p-4 bg-army-olive/5 dark:bg-army-olive/10 rounded-lg border border-army-olive/20">
                    <p className="text-sm text-gray-600 dark:text-gray-300">
                      <strong>Pro tip:</strong> Multi-bot mode allows you to query across different knowledge domains simultaneously, getting comprehensive answers from up to 5 specialized bots.
                    </p>
                  </div>

                  <div className="flex justify-end pt-4">
                    <Button
                      onClick={handleCloseMultiBotModal}
                      className="bg-army-olive hover:bg-army-forest text-white font-semibold px-6"
                    >
                      Got it!
                    </Button>
                  </div>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <DashboardLayout title="मंथन" description="Ask questions from given categories">
      <div className={`grid grid-cols-1 ${isExpanded ? 'lg:grid-cols-1' : 'lg:grid-cols-7'} gap-6 h-[85dvh] max-h-[85dvh]`}>
        {!isExpanded && (
          <div className="lg:col-span-2">
            <Card className="h-full flex flex-col">
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <Book className="h-5 w-5 text-army-olive" />
                      MIL Bot Categories
                    </CardTitle>
                    <CardDescription>
                      {isMultiBotMode 
                        ? `Multi-bot mode: ${selectedBots.length} selected`
                        : 'Select a MIL bot to start chatting'
                      }
                    </CardDescription>
                  </div>
                  {/* Multi-bot mode toggle */}
                  <Button
                    variant={isMultiBotMode ? 'default' : 'outline'}
                    size="sm"
                    onClick={handleToggleMultiBotMode}
                    className={`flex items-center gap-1.5 ${
                      isMultiBotMode 
                        ? 'bg-army-olive hover:bg-army-olive/90' 
                        : 'border-army-olive/50 text-army-olive hover:bg-army-olive/10'
                    }`}
                    title={isMultiBotMode ? 'Switch to single bot mode' : 'Enable multi-bot mode'}
                  >
                    {isMultiBotMode ? (
                      <>
                        <Users className="h-4 w-4" />
                        <span className="hidden sm:inline">Multi</span>
                      </>
                    ) : (
                      <>
                        <User className="h-4 w-4" />
                        <span className="hidden sm:inline">Enable Multi Bot</span>
                      </>
                    )}
                  </Button>
                </div>
                
                {/* Selected bots display in multi-bot mode */}
                {isMultiBotMode && selectedBots.length > 0 && (
                  <div className="mt-3 space-y-3">
                    <div className="flex flex-wrap gap-1.5">
                      {selectedBots.map((bot) => (
                        <Badge
                          key={bot.botName}
                          variant="secondary"
                          className="bg-army-olive/10 text-army-olive border border-army-olive/30 pr-1 flex items-center gap-1"
                        >
                          <span className="truncate max-w-[100px]" title={bot.botName}>
                            {bot.botName}
                          </span>
                          {!isMultiBotSessionLocked && (
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                removeBotFromSelection(bot.botName);
                              }}
                              className="ml-1 hover:bg-army-olive/20 rounded-full p-0.5"
                            >
                              <X className="h-3 w-3" />
                            </button>
                          )}
                        </Badge>
                      ))}
                    </div>
                    {isMultiBotSessionLocked && (
                      <p className="text-xs text-muted-foreground text-center">
                        Bot selection is locked for this session
                      </p>
                    )}
                  </div>
                )}
              </CardHeader>
              <CardContent className="pt-0 flex-1 overflow-y-auto custom-scrollbar max-h-[77dvh] h-[77dvh]">
                <MILBotSelector
                  categories={categories}
                  selectedBot={selectedBot}
                  onBotSelect={handleBotSelect}
                  disabled={!hasStartedNewChat && !isMultiBotMode}
                  loading={loadingCategories}
                  isMultiBotMode={isMultiBotMode}
                  selectedBots={selectedBots}
                  onMultiBotToggle={handleMultiBotToggle}
                  onClearAll={clearBotSelection}
                  isSessionLocked={isMultiBotSessionLocked}
                />
              </CardContent>
            </Card>
          </div>
        )}

        {/* Query Section */}
        <div className={`${isExpanded ? 'col-span-1' : 'lg:col-span-5'} flex flex-col`}>
          <Card className="h-full flex flex-col">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardDescription className="truncate">
                    {!hasStartedNewChat && !isMultiBotMode
                      ? 'Click "New Chat" to start'
                      : isMultiBotMode && isMultiBotSessionLocked && selectedBots.length > 0
                        ? `Multi-Bot Chat: ${selectedBots.length} bot${selectedBots.length > 1 ? 's' : ''} selected${isExpanded ? ' (Expanded View)' : ''}`
                        : isMultiBotMode && selectedBots.length > 0 && !isMultiBotSessionLocked
                          ? `Select bots and click "New Chat" (${selectedBots.length} selected)`
                          : selectedBot
                            ? `Chatting with ${selectedBot.botName.length > 30 ? selectedBot.botName.substring(0, 30) + '...' : selectedBot.botName}${isExpanded ? ' (Expanded View)' : ''}`
                            : isMultiBotMode 
                              ? 'Select MIL bots, then click "New Chat"'
                              : 'Select a MIL bot to begin questioning'}
                  </CardDescription>
                  
                  {/* Multi-bot mode: show selected bots (only when session is locked) */}
                  {isMultiBotMode && isMultiBotSessionLocked && selectedBots.length > 0 && (
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <span className="px-2 py-1 rounded-full bg-army-olive/10 text-army-olive border border-army-olive/30 flex items-center gap-1">
                        <Users className="h-3 w-3" />
                        Multi-Bot Mode
                      </span>
                      {selectedBots.slice(0, 3).map((bot) => (
                        <span
                          key={bot.botName}
                          className="px-2 py-1 rounded-full bg-muted text-muted-foreground border max-w-32 flex items-center"
                          title={bot.botName}
                        >
                          <span className="font-medium text-foreground truncate">
                            {bot.botName}
                          </span>
                        </span>
                      ))}
                      {selectedBots.length > 3 && (
                        <span className="px-2 py-1 rounded-full bg-muted text-muted-foreground border">
                          +{selectedBots.length - 3} more
                        </span>
                      )}
                    </div>
                  )}
                  
                  {/* Single bot mode: show selected bot */}
                  {!isMultiBotMode && selectedBot && (
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <span className="px-2 py-1 rounded-full bg-muted text-muted-foreground border max-w-48 flex items-center">
                        Category:{' '}
                        <span
                          className="font-medium text-foreground truncate ml-1"
                          title={selectedBot.categoryName}
                        >
                          {selectedBot.categoryName}
                        </span>
                      </span>
                      <span className="px-2 py-1 rounded-full bg-muted text-muted-foreground border max-w-48 flex items-center">
                        Bot:{' '}
                        <span
                          className="font-medium text-foreground truncate ml-1"
                          title={selectedBot.botName}
                        >
                          {selectedBot.botName}
                        </span>
                      </span>
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  {/* Expand/Collapse Button */}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setIsExpanded(!isExpanded)}
                    className="text-muted-foreground hover:text-foreground"
                    title={isExpanded ? 'Collapse view' : 'Expand chat'}
                  >
                    {isExpanded ? (
                      <Minimize2 className="h-4 w-4" />
                    ) : (
                      <Expand className="h-4 w-4" />
                    )}
                  </Button>

                  {!hasStartedNewChat ? (
                    <Button
                      variant="gradient"
                      size="sm"
                      onClick={handleStartNewChat}
                      className="shadow-lg"
                    >
                      <Plus className="h-4 w-4 mr-1" />
                      New Chat
                    </Button>
                  ) : (
                    <>
                      {/* Show chat controls when we have a selection (single or multi with locked session) */}
                      {(selectedCategory || (isMultiBotMode && isMultiBotSessionLocked && selectedBots.length > 0)) && (
                        <>
                          <Button
                            variant={rightPanelView === 'chat' ? 'default' : 'outline'}
                            size="sm"
                            onClick={() => setRightPanelView('chat')}
                          >
                            Chat
                          </Button>
                          <Button
                            variant={rightPanelView === 'history' ? 'default' : 'outline'}
                            size="sm"
                            onClick={() => setRightPanelView('history')}
                            disabled={!hasStartedNewChat || isMultiBotMode}
                            title={isMultiBotMode ? 'History not available in multi-bot mode' : ''}
                          >
                            <History className="h-4 w-4 mr-1" />
                            History
                          </Button>
                          <ChatDownload
                            messages={chatHistory.map((msg) => ({
                              ...msg,
                              content: msg.content,
                            }))}
                            sessionTitle={
                              isMultiBotMode 
                                ? `Multi-Bot Chat (${selectedBots.length} bots)` 
                                : selectedBot 
                                  ? `${selectedBot.botName} Chat` 
                                  : 'MIL Bot Chat'
                            }
                            disabled={chatHistory.length === 0}
                          />
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={handleClearChat}
                            disabled={chatHistory.length === 0}
                          >
                            Clear
                          </Button>
                        </>
                      )}
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={handleStartNewChat}
                        className="border-army-olive text-army-olive hover:bg-army-olive/10"
                      >
                        <Plus className="h-4 w-4 mr-1" />
                        New Chat
                      </Button>
                    </>
                  )}
                </div>
              </div>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col pt-0 h-[77dvh]">
              {rightPanelView === 'chat' ? (
                <>
                  <div className="flex-1 mb-4 overflow-hidden min-h-0">
                    {isClient && chatHistory.length > 0 ? (
                      <div className="border rounded-lg bg-muted/20 flex flex-col h-full">
                        <div className="flex-1 p-4 overflow-hidden">
                          <SOPChatHistory
                            messages={chatHistory}
                            onFollowUpClick={handleSetCurrentQuestion}
                            onSourceClick={handleSourceClick}
                            onFeedback={handleFeedback}
                            feedbackEnabled={(messageId) => !!messageMetadata[messageId]}
                          />
                        </div>
                      </div>
                    ) : (
                      <div className="h-full flex items-center justify-center text-muted-foreground border rounded-lg bg-muted/20">
                        <div className="text-center max-w-full mx-auto">
                          <MessageSquare className="h-12 w-12 mx-auto mb-4 opacity-50" />

                          {/* Multi-bot mode empty state */}
                          {isMultiBotMode && isMultiBotSessionLocked && selectedBots.length > 0 && showSuggestedQuestions ? (
                            <div className="space-y-4 max-w-full px-4">
                              <div className="space-y-2">
                                <div className="flex items-center justify-center gap-2 mb-2">
                                  <Users className="h-5 w-5 text-army-olive" />
                                  <h4 className="text-sm font-medium text-foreground">
                                    Multi-Bot Query Mode
                                  </h4>
                                </div>
                                <p className="text-xs text-muted-foreground px-2">
                                  Ask questions across {selectedBots.length} selected bot{selectedBots.length > 1 ? 's' : ''}:
                                </p>
                                <div className="flex flex-wrap justify-center gap-1.5 mt-2">
                                  {selectedBots.map((bot) => (
                                    <Badge
                                      key={bot.botName}
                                      variant="secondary"
                                      className="bg-army-olive/10 text-army-olive border border-army-olive/30 text-xs"
                                    >
                                      {bot.botName}
                                    </Badge>
                                  ))}
                                </div>
                              </div>
                              <p className="text-sm text-muted-foreground">
                                Type your question below to search across all selected knowledge bases
                              </p>
                            </div>
                          ) : isMultiBotMode && selectedBots.length > 0 && !isMultiBotSessionLocked ? (
                            <div className="space-y-4 max-w-full px-4">
                              <div className="flex items-center justify-center gap-2 mb-2">
                                <Users className="h-5 w-5 text-army-olive" />
                                <h4 className="text-sm font-medium text-foreground">
                                  Multi-Bot Selection
                                </h4>
                              </div>
                              <p className="text-sm text-muted-foreground">
                                {selectedBots.length} bot{selectedBots.length > 1 ? 's' : ''} selected. Click <strong>&quot;New Chat&quot;</strong> to begin.
                              </p>
                            </div>
                          ) : isMultiBotMode && selectedBots.length === 0 ? (
                            <div className="space-y-4 max-w-full px-4">
                              <div className="flex items-center justify-center gap-2 mb-2">
                                <Users className="h-5 w-5 text-army-olive" />
                                <h4 className="text-sm font-medium text-foreground">
                                  Multi-Bot Mode Active
                                </h4>
                              </div>
                              <p className="text-sm text-muted-foreground">
                                Select multiple MIL bots from the left panel, then click &quot;New Chat&quot;
                              </p>
                            </div>
                          ) : selectedBot && showSuggestedQuestions ? (
                            <div className="space-y-4 max-w-full px-4">
                              <div className="space-y-2">
                                <h4 className="text-sm font-medium text-foreground">
                                  Try asking one of these questions about {selectedBot.botName}:
                                </h4>
                                <p className="text-xs text-muted-foreground px-2 line-clamp-2">
                                  This bot {selectedBot.description}
                                </p>
                              </div>
                              <div className="grid grid-cols-1 gap-3 max-w-full overflow-hidden">
                                {currentBotQuestions.length > 0
                                  ? currentBotQuestions.map((suggestion: string, index: number) => (
                                      <Button
                                        key={index}
                                        variant="outline"
                                        className="text-left justify-start h-auto px-4 py-3 text-sm font-normal hover:bg-primary/10 hover:border-primary/30 whitespace-normal break-words"
                                        onClick={() => handleQuestionSubmit(suggestion)}
                                        disabled={!selectedBot || !hasStartedNewChat}
                                      >
                                        <span className="text-wrap">{suggestion}</span>
                                      </Button>
                                    ))
                                  : // Fallback to hardcoded questions if no API questions available
                                    (() => {
                                      const questions =
                                        selectedBot && selectedCategory
                                          ? suggestedQuestions[selectedCategory.name] ||
                                            suggestedQuestions['operations']
                                          : [];
                                      return questions.map((suggestion: string, index: number) => (
                                        <Button
                                          key={index}
                                          variant="outline"
                                          className="text-left justify-start h-auto px-4 py-3 text-sm font-normal hover:bg-primary/10 hover:border-primary/30 whitespace-normal break-words"
                                          onClick={() => handleQuestionSubmit(suggestion)}
                                          disabled={!selectedBot || !hasStartedNewChat}
                                        >
                                          <span className="text-wrap">{suggestion}</span>
                                        </Button>
                                      ));
                                    })()}
                              </div>
                            </div>
                          ) : (
                            <p className="mb-6">
                              Select a MIL bot to begin your knowledge exploration
                            </p>
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="flex-shrink-0">
                    <SOPQueryInterface
                      onsubmit={handleQuestionSubmit}
                      disabled={
                        (isMultiBotMode 
                          ? !isMultiBotSessionLocked || selectedBots.length === 0
                          : !hasStartedNewChat || !selectedBot) ||
                        isLoading
                      }
                      currentQuestion={currentQuestion}
                      setCurrentQuestion={handleSetCurrentQuestion}
                      selectedCategory={selectedCategory}
                    />
                  </div>
                </>
              ) : (
                <div className="h-full flex flex-col">
                  <SOPQueryHistory
                    selectedCategory={selectedCategory}
                    onClose={() => setRightPanelView('chat')}
                    onLoadSession={handleLoadChatSession}
                  />
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </DashboardLayout>
    </>
  );
};

export default Compendium;