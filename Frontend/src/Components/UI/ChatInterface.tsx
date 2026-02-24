import React, { useState, useRef, useEffect } from 'react';
import { Button } from './Button';
import { Textarea } from './TextArea';
import { ScrollArea } from './scroll-area';
import { Send, User, Bot, Copy, Check } from 'lucide-react';
import { useChatStore, ChatApiResponse } from '@/lib/stores/chatStore';
import { cn } from '@/lib/utils';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import ChatLoader from './ChatLoader';
import ModelSelector from './ModelSelector';
import { toast } from '@/Hooks/useToast';
import { getChatResponse } from '@/lib/constants';
import axios from 'axios';

interface ChatInterfaceProps {
  className?: string;
  isChatStarted: boolean;
}

const ChatInterface: React.FC<ChatInterfaceProps> = ({ className, isChatStarted }) => {
  const {
    currentSession,
    selectedModel,
    availableModels,
    addMessage,
    setIsLoading,
    setSessionLoading,
    setSelectedModel,
    chatId,
    handleApiResponse,
  } = useChatStore();

  const [input, setInput] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollAreaRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const scrollToBottom = () => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  useEffect(() => {
    scrollToBottom();
  }, [currentSession?.messages]);

  useEffect(() => {
    if (!textareaRef.current) return;
    const el = textareaRef.current;
    el.style.height = 'auto';
    const maxHeight = 160; // px ~ h-40
    const newHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${newHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
  }, [input]);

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

  const canChat = !!currentSession;
  const currentSessionLoading = currentSession?.isLoading || false;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    if (!canChat) {
      toast({
        title: 'Select or start a chat',
        description: 'Pick a chat from history or click New Chat to begin',
        variant: 'destructive',
      });
      return;
    }

    const userMessage = input.trim();
    const sessionId = currentSession.id;
    setInput('');

    addMessage(sessionId, { role: 'user', content: userMessage, model: selectedModel.id });

    const loadingMessage = {
      role: 'assistant' as const,
      content: '',
      loading: true,
      model: selectedModel.id,
    };
    addMessage(sessionId, loadingMessage);
    setSessionLoading(sessionId, true);
    setIsLoading(true);

    try {
      const response = await axios.post(
        getChatResponse,
        { chat_id: chatId, model: selectedModel.id, prompt: userMessage },
        { withCredentials: true }
      );
      const apiResponse: ChatApiResponse = response.data;
      handleApiResponse(sessionId, apiResponse);
    } catch (error) {
      let errorMessage =
        'Sorry, I encountered an error while processing your request. Please try again.';
      let toastTitle = 'Error';
      let toastDescription = 'Failed to get AI response. Please try again.';

      if (axios.isAxiosError(error) && error.response) {
        const status = error.response.status;
        if (status === 500) {
          errorMessage =
            'The AI service is temporarily unavailable. Our servers are experiencing issues. Please try again in a few moments.';
          toastTitle = 'Server Error';
          toastDescription = 'AI service temporarily unavailable (Error 500)';
        } else if (status === 401) {
          errorMessage = 'Your session has expired. Please log in again to continue.';
          toastTitle = 'Session Expired';
          toastDescription = 'Please log in again to continue chatting';
        } else if (status === 429) {
          errorMessage = 'Too many requests. Please wait a moment before sending another message.';
          toastTitle = 'Rate Limited';
          toastDescription = 'Please wait before sending another message';
        } else if (status >= 400 && status < 500) {
          errorMessage =
            'There was an issue with your request. Please check your input and try again.';
          toastTitle = 'Request Error';
          toastDescription = `Error ${status}: Please check your input`;
        }
      } else if (
        axios.isAxiosError(error) &&
        (error.code === 'NETWORK_ERROR' || !navigator.onLine)
      ) {
        errorMessage =
          'Network connection lost. Please check your internet connection and try again.';
        toastTitle = 'Connection Error';
        toastDescription = 'Please check your internet connection';
      }

      const errorResponse: ChatApiResponse = {
        answer: errorMessage,
        query_type: 'error',
        history: [],
      };
      handleApiResponse(sessionId, errorResponse);
      toast({
        title: toastTitle,
        description: toastDescription,
        variant: 'destructive',
      });
    } finally {
      setSessionLoading(sessionId, false);
      setIsLoading(false);
     setTimeout(() => {
      textareaRef.current?.focus();
     }, 500);
    }
  };

  const formatTime = (date: Date) =>
    date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  const showWelcome = !currentSession || currentSession.messages.length === 0;

  return (
    <div className={cn('flex flex-col h-full bg-background border border-gray-300 dark:border-transparent rounded-xl', className)}>
      <ScrollArea
        ref={scrollAreaRef}
        className="flex-1 p-4 overflow-y-auto custom-scrollbar max-h-[85dvh] h-[85dvh]"
      >
        <div className="max-w-4xl mx-auto space-y-6">
          {showWelcome ? (
            <div className="flex flex-col items-center justify-center h-full text-center px-4">
              <div className="w-20 h-20 rounded-full bg-gradient-to-r from-army-olive to-army-forest flex items-center justify-center mx-auto mb-6 shadow-lg">
                <Bot size={36} className="text-white" />
              </div>
              <h3 className="text-2xl font-bold mb-3 text-foreground">Welcome to AI Chat</h3>
              <p className="text-muted-foreground mb-8 max-w-md">
                {canChat
                  ? `Start a conversation with model best for ${selectedModel.description}.`
                  : 'Select a chat from history or click New Chat to begin'}
              </p>
              {isChatStarted && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-3xl w-full">
                  {[
                    'What can you help me with?',
                    'Explain quantum computing',
                    'Write a Python function',
                    'Help me brainstorm ideas',
                  ].map((suggestion, index) => (
                    <Button
                      key={index}
                      variant="outline"
                      className="text-left justify-start h-auto p-4 whitespace-normal hover:bg-army-olive/10 hover:border-army-olive transition-all duration-200 rounded-lg border-2"
                      onClick={() => {
                        if (!canChat) {
                          toast({
                            title: 'Select or start a chat',
                            description: 'Pick a chat from history or click New Chat to begin',
                            variant: 'destructive',
                          });
                          return;
                        }
                        // Directly send the suggestion as a message
                        const sessionId = currentSession.id;
                        addMessage(sessionId, { role: 'user', content: suggestion, model: selectedModel.id });

                        const loadingMessage = {
                          role: 'assistant' as const,
                          content: '',
                          loading: true,
                          model: selectedModel.id,
                        };
                        addMessage(sessionId, loadingMessage);
                        setSessionLoading(sessionId, true);
                        setIsLoading(true);

                        // Send API request
                        (async () => {
                          try {
                            const response = await axios.post(
                              getChatResponse,
                              { chat_id: chatId, model: selectedModel.id, prompt: suggestion },
                              { withCredentials: true }
                            );
                            const apiResponse: ChatApiResponse = response.data;
                            handleApiResponse(sessionId, apiResponse);
                          } catch (error) {
                            let errorMessage =
                              'Sorry, I encountered an error while processing your request. Please try again.';
                            let toastTitle = 'Error';
                            let toastDescription = 'Failed to get AI response. Please try again.';

                            if (axios.isAxiosError(error) && error.response) {
                              const status = error.response.status;
                              if (status === 500) {
                                errorMessage =
                                  'The AI service is temporarily unavailable. Our servers are experiencing issues. Please try again in a few moments.';
                                toastTitle = 'Server Error';
                                toastDescription = 'AI service temporarily unavailable (Error 500)';
                              } else if (status === 401) {
                                errorMessage =
                                  'Your session has expired. Please log in again to continue.';
                                toastTitle = 'Session Expired';
                                toastDescription = 'Please log in again to continue chatting';
                              } else if (status === 429) {
                                errorMessage =
                                  'Too many requests. Please wait a moment before sending another message.';
                                toastTitle = 'Rate Limited';
                                toastDescription = 'Please wait before sending another message';
                              } else if (status >= 400 && status < 500) {
                                errorMessage =
                                  'There was an issue with your request. Please check your input and try again.';
                                toastTitle = 'Request Error';
                                toastDescription = `Error ${status}: Please check your input`;
                              }
                            } else if (
                              axios.isAxiosError(error) &&
                              (error.code === 'NETWORK_ERROR' || !navigator.onLine)
                            ) {
                              errorMessage =
                                'Network connection lost. Please check your internet connection and try again.';
                              toastTitle = 'Connection Error';
                              toastDescription = 'Please check your internet connection';
                            }

                            const errorResponse: ChatApiResponse = {
                              answer: errorMessage,
                              query_type: 'error',
                              history: [],
                            };
                            handleApiResponse(sessionId, errorResponse);
                            toast({
                              title: toastTitle,
                              description: toastDescription,
                              variant: 'destructive',
                            });
                          } finally {
                            setSessionLoading(sessionId, false);
                            textareaRef.current?.focus();
                            setIsLoading(false);
                          }
                        })();
                      }}
                      disabled={!isChatStarted}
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
                key={index}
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
                    'max-w-[75%] rounded-xl p-4 relative shadow-sm',
                    message.role === 'user'
                      ? 'bg-gradient-to-r from-army-olive to-army-forest text-white'
                      : message.isError
                        ? 'bg-red-50 dark:bg-red-950/30 text-red-900 dark:text-red-100 border-2 border-red-200 dark:border-red-800'
                        : 'bg-card text-card-foreground border border-border/50'
                  )}
                >
                  {message.loading ? (
                    <ChatLoader />
                  ) : (
                    <div className="space-y-2">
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
                    </div>
                  )}
                  <div className="flex items-center justify-between mt-2">
                    <p
                      className={cn(
                        'text-xs',
                        message.role === 'user' ? 'text-black/70' : 'text-muted-foreground'
                      )}
                    >
                      {formatTime(message.timestamp)}
                    </p>
                    {message.role === 'assistant' && !message.loading && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-6 px-2 hover:bg-muted-foreground/10 text-muted-foreground hover:text-foreground"
                        onClick={() => handleCopyMessage(message.content, message.id)}
                      >
                        <span className="text-xs mr-1">Copy</span>
                        {copiedMessageId === message.id ? (
                          <Check size={10} className="text-green-600" />
                        ) : (
                          <Copy size={10} />
                        )}
                      </Button>
                    )}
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
      <div className="sticky bottom-0 border-t border-gray-300 dark:border-border bg-background/98 backdrop-blur-md supports-[backdrop-filter]:bg-background/80 shadow-lg">
        <div className=" mx-auto p-4">
          <div className="flex gap-4 items-end">
            <div className="max-w-[20dvw] truncate flex-shrink-0">
              <ModelSelector
                selectedModel={selectedModel}
                availableModels={availableModels}
                onModelChange={setSelectedModel}
                showLabel={true}
              />
            </div>
            <form onSubmit={handleSubmit} className="flex gap-3 flex-1">
              <Textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    void handleSubmit(e as unknown as React.FormEvent);
                  }
                }}
                placeholder={`Message ${selectedModel?.description || 'AI'}...`}
                disabled={currentSessionLoading || !canChat}
                rows={1}
                className="flex-1 px-4 rounded-xl border-2 border-gray-300 dark:border-border focus:border-army-olive transition-colors min-h-12 max-h-40 resize-none overflow-y-auto"
              />
              <Button
                type="submit"
                disabled={!input.trim() || currentSessionLoading || !canChat}
                className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all h-12 px-6 rounded-xl shadow-md"
              >
                <Send size={18} />
              </Button>
            </form>
          </div>
          <p className="text-xs text-muted-foreground mt-3 text-center font-medium">
            AI models can make mistakes. Consider checking important information.
          </p>
        </div>
      </div>
    </div>
  );
};

export default ChatInterface;
