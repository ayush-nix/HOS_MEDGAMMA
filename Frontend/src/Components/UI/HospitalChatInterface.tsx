import React, { useState, useRef, useEffect } from 'react';
import { Button } from './Button';
import { Textarea } from './TextArea';
import { ScrollArea } from './scroll-area';
import {
  Send,
  User,
  Bot,
  Copy,
  Check,
  X,
  Sparkles,
  RotateCcw,
  Square,
  Pencil,
} from 'lucide-react';
import { useHospitalChatStore, HospitalChatApiResponse } from '@/lib/stores/HospitalchatStore';
import { cn } from '@/lib/utils';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import ChatLoader from './ChatLoader';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { HOSPITAL_CHAT_MESSAGE } from '@/lib/constants';

interface HospitalChatInterfaceProps {
  className?: string;
  isChatStarted: boolean;
}

const HospitalChatInterface: React.FC<HospitalChatInterfaceProps> = ({ className }) => {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollAreaRef = useRef<HTMLDivElement>(null);

  const {
    currentSession,
    addMessage,
    truncateMessagesAfter,
    setIsLoading,
    setSessionLoading,
    chatId,
    handleApiResponse,
    clearLoadingMessages,
  } = useHospitalChatStore();

  const [input, setInput] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingValue, setEditingValue] = useState('');

  const currentSessionLoading = currentSession?.isLoading || false;
  const canChat = Boolean(currentSession && chatId && !currentSessionLoading);

  const scrollToBottom = () => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  };

  const queueScrollToBottom = () => {
    requestAnimationFrame(() => {
      requestAnimationFrame(scrollToBottom);
    });
  };

  useEffect(() => {
    scrollToBottom();
  }, [currentSession?.messages]);

  useEffect(() => {
    if (!textareaRef.current) return;
    const el = textareaRef.current;
    el.style.height = 'auto';
    const maxHeight = 160;
    const newHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${newHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
  }, [input]);

  const getLastUserMessage = () => {
    if (!currentSession) return null;
    return currentSession.messages
      .filter((msg) => msg.role === 'user')
      .pop();
  };

  const handleCopyMessage = async (content: string, messageId: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMessageId(messageId);
      toast({
        title: 'Copied to clipboard',
        description: 'Message has been copied to your clipboard',
      });
      setTimeout(() => setCopiedMessageId(null), 1000);
    } catch {
      toast({
        title: 'Failed to copy',
        description: 'Could not copy to clipboard',
        variant: 'destructive',
      });
    }
  };

  const sendMessageToAPI = async (
    message: string,
    options: { addUserMessage?: boolean } = {}
  ) => {
    if (!chatId) return;

    const sessionId = chatId;
    const { addUserMessage = true } = options;

    try {
      abortControllerRef.current = new AbortController();

      if (addUserMessage) {
        addMessage(sessionId, {
          role: 'user',
          content: message,
        });
      }

      // Add loading message
      const loadingMessage = {
        role: 'assistant' as const,
        content: '',
        loading: true,
      };
      addMessage(sessionId, loadingMessage);
      queueScrollToBottom();

      setSessionLoading(sessionId, true);
      setIsLoading(true);

      const response = await axios.post(
        HOSPITAL_CHAT_MESSAGE,
        {
          message: message,
          session_id: sessionId,
        },
        {
          withCredentials: true,
          signal: abortControllerRef.current.signal,
        }
      );

      const apiResponse: HospitalChatApiResponse = {
        answer: response.data.answer,
        query_type: 'data_query',
        sql: response.data.sql,
        data: response.data.data,
        history: [],
      };

      handleApiResponse(sessionId, apiResponse);
    } catch (error) {
      if (abortControllerRef.current?.signal.aborted) {
        clearLoadingMessages(sessionId);
        return;
      }

      console.error('Error sending message:', error);

      let errorMessage = 'I apologize, but I encountered an error while processing your request. Please try again.';
      let toastTitle = 'Error';
      let toastDescription = 'Failed to send message';

      if (axios.isAxiosError(error)) {
        const status = error.response?.status;
        if (status === 401) {
          errorMessage = 'Session expired. Please log in again.';
          toastTitle = 'Session Expired';
          toastDescription = 'Please log in again';
        } else if (status === 403) {
          errorMessage = 'Access denied. Please check your permissions.';
          toastTitle = 'Access Denied';
          toastDescription = 'Please check your permissions';
        } else if (status === 429) {
          errorMessage = 'Too many requests. Please wait a moment before sending another message.';
          toastTitle = 'Rate Limited';
          toastDescription = 'Please wait before sending another message';
        } else if (typeof status === 'number' && status >= 400 && status < 500) {
          errorMessage = 'There was an issue with your request. Please check your input and try again.';
          toastTitle = 'Request Error';
          toastDescription = `Error ${status}: Please check your input`;
        }
      } else if (
        axios.isAxiosError(error) &&
        (error.code === 'NETWORK_ERROR' || !navigator.onLine)
      ) {
        errorMessage = 'Network connection lost. Please check your internet connection and try again.';
        toastTitle = 'Connection Error';
        toastDescription = 'Please check your internet connection';
      }

      const errorResponse: HospitalChatApiResponse = {
        answer: errorMessage,
        query_type: 'error',
        sql: null,
        data: null,
        history: [],
      };
      handleApiResponse(sessionId, errorResponse);
      toast({
        title: toastTitle,
        description: toastDescription,
        variant: 'destructive',
      });
    } finally {
      abortControllerRef.current = null;
      setSessionLoading(sessionId, false);
      setIsLoading(false);
      setTimeout(() => {
        textareaRef.current?.focus();
      }, 500);
    }
  };

  const handleSendMessage = async () => {
    const trimmedInput = input.trim();
    if (!trimmedInput || !canChat) return;

    setInput('');
    await sendMessageToAPI(trimmedInput);
  };

  const handleStopGeneration = () => {
    if (!abortControllerRef.current || !currentSessionLoading) return;
    abortControllerRef.current.abort();
  };

  const handleRegenerateResponse = async () => {
    if (!canChat || currentSessionLoading || !currentSession) return;
    const lastUserMessage = getLastUserMessage();
    if (!lastUserMessage) {
      toast({
        title: 'No prompt to regenerate',
        description: 'Send a message first, then you can regenerate the response.',
        variant: 'destructive',
      });
      return;
    }

    truncateMessagesAfter(currentSession.id, lastUserMessage.id);

    setIsRegenerating(true);
    try {
      await sendMessageToAPI(lastUserMessage.content, { addUserMessage: false });
    } finally {
      setIsRegenerating(false);
    }
  };

  const startEditMessage = (messageId: string, currentContent: string) => {
    const latestUserMessage = getLastUserMessage();
    if (!latestUserMessage || latestUserMessage.id !== messageId) return;

    setEditingMessageId(messageId);
    setEditingValue(currentContent);
  };

  const cancelEditMessage = () => {
    setEditingMessageId(null);
    setEditingValue('');
  };

  const submitEditMessage = async () => {
    if (!currentSession || !editingMessageId) return;
    const latestUserMessage = getLastUserMessage();
    if (!latestUserMessage || latestUserMessage.id !== editingMessageId) {
      cancelEditMessage();
      return;
    }

    const newContent = editingValue.trim();
    if (!newContent) {
      toast({
        title: 'Empty message',
        description: 'Please enter a message before saving.',
        variant: 'destructive',
      });
      return;
    }

    truncateMessagesAfter(currentSession.id, editingMessageId);
    setEditingMessageId(null);
    setEditingValue('');
    await sendMessageToAPI(newContent, { addUserMessage: false });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const showWelcome = !currentSession || currentSession.messages.length === 0;
  const latestUserMessageId = getLastUserMessage()?.id;

  const handleSuggestionClick = async (suggestion: string) => {
    if (!canChat) return;
    if (currentSessionLoading) return;
    await sendMessageToAPI(suggestion);
  };

  const formatTime = (date: Date) =>
    date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  return (
    <>
      <div
        className={cn(
          'flex h-full min-h-0 flex-col overflow-hidden rounded-2xl border border-border/70 bg-background shadow-sm',
          className
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 bg-muted/30 px-5 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-army-olive to-army-forest text-white shadow-sm">
              <Sparkles size={16} />
            </div>
            <div>
              <h2 className="text-sm font-semibold tracking-wide text-foreground">Hospital AI Assistant</h2>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {currentSessionLoading && (
              <Button
                type="button"
                variant="outline"
                onClick={handleStopGeneration}
                className="h-9 rounded-lg px-3 text-xs"
              >
                <Square size={14} className="mr-1.5" />
                Stop
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              onClick={handleRegenerateResponse}
              disabled={currentSessionLoading || !canChat || isRegenerating}
              className="h-9 rounded-lg px-3 text-xs"
            >
              <RotateCcw size={14} className="mr-1.5" />
              {isRegenerating ? 'Regenerating...' : 'Regenerate'}
            </Button>
          </div>
        </div>

        <ScrollArea ref={scrollAreaRef} className="custom-scrollbar min-h-0 flex-1 overflow-y-auto p-5">
          <div className="max-w-4xl mx-auto space-y-6">
            {showWelcome ? (
              <div className="flex flex-col items-center justify-center h-full text-center px-4">
                <div className="w-20 h-20 rounded-full bg-gradient-to-r from-army-olive to-army-forest flex items-center justify-center mx-auto mb-6 shadow-lg">
                  <Bot size={36} className="text-white" />
                </div>
                <h3 className="text-2xl font-bold mb-3 text-foreground">Welcome to Hospital AI Chat</h3>
                <p className="text-muted-foreground mb-8 max-w-md">
                  {canChat
                    ? 'Ask about medical data, patient statistics, or hospital insights using natural language.'
                    : 'Start a new chat to begin querying hospital data.'}
                </p>
                {canChat && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-3xl w-full">
                    {[
                      'Show me patient admission trends',
                      'What are the most common diagnoses?',
                      'How many patients were admitted last month?',
                      'Compare admission rates by department',
                    ].map((suggestion, index) => (
                      <Button
                        key={index}
                        variant="outline"
                        className="text-left justify-start h-auto p-4 whitespace-normal hover:bg-army-olive/10 hover:border-army-olive transition-all duration-200 rounded-lg border-2"
                        onClick={() => handleSuggestionClick(suggestion)}
                        disabled={currentSessionLoading}
                      >
                        {suggestion}
                      </Button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              currentSession.messages.map((message, index) => (
                <div
                  key={message.id || `msg-${index}`}
                  className={cn(
                    'flex gap-3 mb-6',
                    message.role === 'user' ? 'justify-end' : 'justify-start'
                  )}
                >
                  {message.role === 'assistant' && (
                    <div className="flex-shrink-0 w-10 h-10 rounded-full bg-gradient-to-r from-army-olive to-army-forest flex items-center justify-center shadow-md">
                      <Bot size={20} className="text-white" />
                    </div>
                  )}
                  <div
                    className={cn(
                      'group relative max-w-[85%] rounded-2xl border p-4 shadow-sm',
                      message.role === 'user'
                        ? 'border-army-olive/30 bg-gradient-to-r from-army-olive to-army-forest text-white'
                        : message.isError
                          ? 'border-red-200 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950/30 dark:text-red-100'
                          : 'border-border/70 bg-card text-card-foreground'
                    )}
                  >
                    {message.loading ? (
                      <ChatLoader />
                    ) : (
                      <div className="space-y-2">
                        {message.role === 'user' && editingMessageId === message.id ? (
                          <div className="space-y-2">
                            <Textarea
                              value={editingValue}
                              onChange={(e) => setEditingValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                  e.preventDefault();
                                  void submitEditMessage();
                                }
                                if (e.key === 'Escape') {
                                  e.preventDefault();
                                  cancelEditMessage();
                                }
                              }}
                              className="min-h-16 w-full resize-none rounded-lg border border-white/30 bg-white/10 text-sm text-white placeholder:text-white/60 focus:border-white/60"
                              rows={3}
                              autoFocus
                            />
                            <div className="flex items-center justify-end gap-2">
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                className="h-7 px-2 text-xs text-white/80 hover:bg-white/10 hover:text-white"
                                onClick={cancelEditMessage}
                              >
                                Cancel
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                className="h-7 rounded-md bg-white px-3 text-xs font-medium text-army-forest hover:bg-white/90"
                                onClick={submitEditMessage}
                                disabled={currentSessionLoading || !editingValue.trim()}
                              >
                                Ask as new
                              </Button>
                            </div>
                          </div>
                        ) : (
                          message.content && message.content.trim() && (
                            <>
                              {message.role === 'assistant' ? (
                                <div className="prose prose-sm max-w-none dark:prose-invert">
                                  <div className="markdown-content">
                                    <ReactMarkdown
                                      remarkPlugins={[remarkGfm]}
                                      rehypePlugins={[rehypeRaw]}
                                    >
                                      {String(message.content || '')}
                                    </ReactMarkdown>
                                  </div>
                                </div>
                              ) : (
                                <p className="text-sm leading-relaxed font-medium whitespace-pre-wrap">
                                  {String(message.content || '')}
                                </p>
                              )}
                              
                              {/* Show SQL query if present */}
                              {
                              // message.sqlQuery && (
                              //   <div className="mt-2 p-2 bg-blue-50 border border-blue-200 rounded-md">
                              //     <div className="text-xs font-semibold text-blue-700 mb-1">SQL Query:</div>
                              //     <pre className="text-xs text-blue-800 whitespace-pre-wrap">{message.sqlQuery}</pre>
                              //   </div>
                              // )}
                              
                              // {/* Show query result if present */}
                              // {message.queryResult && (
                              //   <div className="mt-2 p-2 bg-green-50 border border-green-200 rounded-md">
                              //     <div className="text-xs font-semibold text-green-700 mb-1">Query Results:</div>
                              //     <pre className="text-xs text-green-800 whitespace-pre-wrap">
                              //       {JSON.stringify(message.queryResult, null, 2)}
                              //     </pre>
                              //   </div>
                              // )
                              }
                            </>
                          )
                        )}
                      </div>
                    )}
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <p
                        className={cn(
                          'text-xs',
                          message.role === 'user' ? 'text-white/70' : 'text-muted-foreground'
                        )}
                      >
                        {formatTime(message.timestamp)}
                      </p>
                      <div className="flex items-center gap-1">
                        {message.role === 'user' &&
                          message.id === latestUserMessageId &&
                          !message.loading &&
                          editingMessageId !== message.id && (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-white/80 opacity-0 transition-opacity hover:bg-white/10 hover:text-white group-hover:opacity-100"
                            onClick={() => startEditMessage(message.id, message.content)}
                            disabled={currentSessionLoading}
                            title="Edit latest question and ask as new"
                          >
                            <Pencil size={12} />
                          </Button>
                        )}
                        {message.role === 'assistant' && !message.loading && message.content && (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-muted-foreground hover:bg-muted-foreground/10 hover:text-foreground"
                            onClick={() => handleCopyMessage(message.content, message.id)}
                          >
                            {copiedMessageId === message.id ? (
                              <Check size={12} className="text-green-600" />
                            ) : (
                              <Copy size={12} />
                            )}
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                  {message.role === 'user' && (
                    <div className="flex-shrink-0 w-10 h-10 rounded-full bg-gradient-to-r from-slate-100 to-slate-200 dark:from-slate-700 dark:to-slate-800 flex items-center justify-center shadow-md">
                      <User size={20} className="text-slate-600 dark:text-slate-300" />
                    </div>
                  )}
                </div>
              ))
            )}
            <div ref={messagesEndRef} />
          </div>
        </ScrollArea>

        <div className="border-t border-border/70 bg-background">
          <div className="mx-auto p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              className="flex items-end gap-2 rounded-2xl border border-border/70 bg-card p-2 shadow-sm focus-within:border-army-olive focus-within:ring-2 focus-within:ring-army-olive/20"
            >
              <Textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask about medical data, patient statistics, or hospital insights..."
                disabled={!canChat}
                rows={1}
                className="min-h-10 max-h-40 flex-1 resize-none overflow-y-auto border-0 bg-transparent px-2 py-2 shadow-none focus:border-0 focus-visible:ring-0"
              />
              <div className="flex shrink-0 items-end gap-2">
                {input.trim() && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setInput('')}
                    disabled={currentSessionLoading}
                    className="h-10 rounded-xl px-3"
                    title="Clear draft"
                  >
                    <X size={16} />
                  </Button>
                )}
                <Button
                  type="submit"
                  disabled={!input.trim() || !canChat}
                  className="h-10 rounded-xl bg-gradient-to-r from-army-olive to-army-forest px-4 shadow-md transition-all hover:opacity-90"
                  title="Send message"
                >
                  <Send size={16} />
                </Button>
              </div>
            </form>
            <p className="mt-2 text-center text-xs text-muted-foreground">
              AI models can make mistakes. Consider checking important information.
            </p>
          </div>
        </div>
      </div>
    </>
  );
};

export default HospitalChatInterface;
  
