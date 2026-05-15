import React, { useState, useRef, useEffect } from 'react';
import { Button } from './Button';
import { Textarea } from './TextArea';
import { ScrollArea } from './scroll-area';
import {
  Send,
  User,
  Bot,
  Cpu,
  Shield,
  Copy,
  Check,
  Image as ImageIcon,
  X,
  ZoomIn,
  Download,
  Sparkles,
  RotateCcw,
  Eraser,
  Pencil,
  Paperclip,
} from 'lucide-react';
import Link from 'next/link';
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
}

interface ImageFile {
  file: File;
  preview: string;
  id: string;
  dataUrl?: string;
}

interface ImageModalProps {
  src: string;
  alt: string;
  onClose: () => void;
}

const ImageModal: React.FC<ImageModalProps> = ({ src, alt, onClose }) => {
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleEsc);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', handleEsc);
      document.body.style.overflow = 'unset';
    };
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4"
      onClick={onClose}
    >
      <button
        onClick={onClose}
        className="absolute right-6 top-6 z-10 text-white hover:text-gray-300 transition-colors"
      >
        <X size={28} />
      </button>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt={alt}
        className="max-h-[90vh] max-w-[90vw] rounded-lg object-contain"
        onClick={(e) => e.stopPropagation()}
      />
    </div>
  );
};

const ChatInterface: React.FC<ChatInterfaceProps> = ({ className }) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const {
    currentSession,
    selectedModel,
    availableModels,
    addMessage,
    truncateMessagesAfter,
    setIsLoading,
    setSessionLoading,
    setSelectedModel,
    chatId,
    handleApiResponse,
  } = useChatStore();

  const [input, setInput] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [selectedImages, setSelectedImages] = useState<ImageFile[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [imageLoadErrors, setImageLoadErrors] = useState<Set<string>>(new Set());
  const [modalImage, setModalImage] = useState<{ src: string; alt: string } | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingValue, setEditingValue] = useState('');
  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollAreaRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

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

  // Ensure a model is always selected
  useEffect(() => {
    if (!selectedModel && availableModels.length > 0) {
      setSelectedModel(availableModels[0]);
    }
  }, [selectedModel, availableModels, setSelectedModel]);

  useEffect(() => {
    if (!textareaRef.current) return;
    const el = textareaRef.current;
    el.style.height = 'auto';
    const maxHeight = 160;
    const newHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${newHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
  }, [input]);

  // Cleanup preview URLs on unmount
  useEffect(() => {
    return () => {
      selectedImages.forEach(image => {
        if (image.preview && image.preview.startsWith('blob:')) {
          URL.revokeObjectURL(image.preview);
        }
      });
    };
  }, [selectedImages]);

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

  // Convert file to base64 data URL for persistence
  const fileToDataUrl = (file: File): Promise<string> => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as string);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  };

  const ALLOWED_TYPES = ['image/png', 'image/jpeg', 'image/jpg', 'image/gif', 'image/webp', 'image/svg+xml', 'image/bmp'];
  const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB

  const handleImageSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const imageFiles = files.filter(file => ALLOWED_TYPES.includes(file.type));

    if (imageFiles.length === 0) {
      toast({
        title: 'Invalid file type',
        description: 'Only PNG, JPEG, GIF, WebP, SVG and BMP images are allowed.',
        variant: 'destructive',
      });
      return;
    }

    if (imageFiles.length < files.length) {
      toast({
        title: 'Some files skipped',
        description: 'Only image files (PNG, JPEG, GIF, WebP, SVG, BMP) are accepted.',
      });
    }

    const oversized = imageFiles.filter(f => f.size > MAX_FILE_SIZE);
    if (oversized.length > 0) {
      toast({
        title: 'File too large',
        description: `${oversized.map(f => f.name).join(', ')} exceed${oversized.length === 1 ? 's' : ''} the 10 MB limit. Please compress or resize.`,
        variant: 'destructive',
      });
      const valid = imageFiles.filter(f => f.size <= MAX_FILE_SIZE);
      if (valid.length === 0) return;
    }

    const validFiles = imageFiles.filter(f => f.size <= MAX_FILE_SIZE);

    if (selectedImages.length + validFiles.length > 5) {
      toast({
        title: 'Too many images',
        description: 'Maximum 5 images per message.',
        variant: 'destructive',
      });
      return;
    }

    const newImages: ImageFile[] = [];
    for (const file of validFiles) {
      try {
        const dataUrl = await fileToDataUrl(file);
        newImages.push({
          file,
          preview: dataUrl,
          id: `${Date.now()}-${Math.random()}-${file.name}`,
          dataUrl
        });
      } catch (error) {
        console.error('Failed to convert image to data URL:', error);
        toast({
          title: 'Image processing failed',
          description: `Failed to process ${file.name}`,
          variant: 'destructive',
        });
      }
    }

    setSelectedImages(prev => [...prev, ...newImages]);

    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const removeImage = (index: number) => {
    setSelectedImages(prev => {
      const newImages = [...prev];
      newImages.splice(index, 1);
      return newImages;
    });
  };

  const canChat = !!currentSession;
  const currentSessionLoading = currentSession?.isLoading || false;

  const getLastUserMessage = () => {
    if (!currentSession) return null;
    const messages = [...currentSession.messages].reverse();
    const lastUserMessage = messages.find((m) => m.role === 'user' && m.content?.trim());
    return lastUserMessage || null;
  };

  const sendMessageToAPI = async (
    messageText: string,
    images: ImageFile[],
    options: { addUserMessage?: boolean } = {}
  ) => {
    const { addUserMessage = true } = options;

    if (!currentSession) {
      toast({
        title: 'No active chat',
        description: 'Start or select a chat session before sending a message.',
        variant: 'destructive',
      });
      return;
    }
    if (!chatId) {
      toast({
        title: 'Chat not ready',
        description: 'Please wait for the chat session to initialize, then try again.',
        variant: 'destructive',
      });
      return;
    }
    if (currentSessionLoading) {
      toast({
        title: 'Response in progress',
        description: 'Please wait for the current answer to finish before sending another question.',
      });
      return;
    }
    const sessionId = currentSession.id;

    const imagesToSend = [...images];

    if (addUserMessage) {
      addMessage(sessionId, {
        role: 'user',
        content: messageText,
        images: imagesToSend.map(img => img.dataUrl || img.preview),
        model: selectedModel.id
      });
    }

    const loadingMessage = {
      role: 'assistant' as const,
      content: '',
      loading: true,
      model: selectedModel.id,
    };
    addMessage(sessionId, loadingMessage);
    queueScrollToBottom();
    setSessionLoading(sessionId, true);
    setIsLoading(true);
    setIsUploading(true);
    abortControllerRef.current = new AbortController();

    try {
      // Create form data for multipart upload
      const formData = new FormData();
      formData.append('chat_id', chatId);
      formData.append('model', selectedModel.id);
      formData.append('prompt', messageText);
      
      // Append images with proper field name
      imagesToSend.forEach((image) => {
        formData.append(`images`, image.file);
      });

      const response = await axios.post(
        getChatResponse,
        formData,
        {
          withCredentials: true,
          signal: abortControllerRef.current.signal,
          headers: {
            'Content-Type': 'multipart/form-data',
          }
        }
      );
      
      const apiResponse: ChatApiResponse = response.data;
      handleApiResponse(sessionId, apiResponse);
    } catch (error) {
      if (axios.isCancel(error)) {
        const cancelledResponse: ChatApiResponse = {
          answer: 'Response stopped. You can regenerate to try again.',
          query_type: 'error',
          history: [],
        };
        handleApiResponse(sessionId, cancelledResponse);
        toast({
          title: 'Generation stopped',
          description: 'AI response has been cancelled.',
        });
        return;
      }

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
        } else if (status === 413) {
          errorMessage = 'The uploaded images are too large. Please use smaller images.';
          toastTitle = 'File Too Large';
          toastDescription = 'Please compress your images or use smaller files';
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
      abortControllerRef.current = null;
      setSessionLoading(sessionId, false);
      setIsLoading(false);
      setIsUploading(false);
      // Clear images after sending
      setSelectedImages([]);
      setTimeout(() => {
        textareaRef.current?.focus();
      }, 500);
    }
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
      await sendMessageToAPI(lastUserMessage.content, [], { addUserMessage: false });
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

    if (currentSessionLoading) {
      toast({
        title: 'Response in progress',
        description: 'Please wait for the current answer to finish before sending the edited question.',
      });
      return;
    }

    if (latestUserMessage.content.trim() === newContent) {
      cancelEditMessage();
      return;
    }

    setEditingMessageId(null);
    setEditingValue('');
    await sendMessageToAPI(newContent, []);
    queueScrollToBottom();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!input.trim() ) {
      toast({
        title: 'Empty message',
        description: 'Please enter a message',
        variant: 'destructive',
      });
      return;
    }
    
    if (!canChat) {
      toast({
        title: 'Select or start a chat',
        description: 'Pick a chat from history or click New Chat to begin',
        variant: 'destructive',
      });
      return;
    }
    if (currentSessionLoading) {
      toast({
        title: 'Response in progress',
        description: 'Please wait for the current answer to finish before sending another question.',
      });
      return;
    }

    const messageText = input.trim();
    const imagesToSend = [...selectedImages];
    
    setInput('');
    await sendMessageToAPI(messageText, imagesToSend);
  };

  const handleSuggestionClick = async (suggestion: string) => {
    if (!canChat) {
      toast({
        title: 'Select or start a chat',
        description: 'Pick a chat from history or click New Chat to begin',
        variant: 'destructive',
      });
      return;
    }
    if (currentSessionLoading) return;

    await sendMessageToAPI(suggestion, []);
  };

  const formatTime = (date: Date) =>
    date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  const showWelcome = !currentSession || currentSession.messages.length === 0;
  const latestUserMessageId = getLastUserMessage()?.id;

  const handleImageError = (imageUrl: string) => {
    setImageLoadErrors(prev => new Set(prev).add(imageUrl));
  };

  const downloadImage = async (imageUrl: string, index: number) => {
    try {
      const response = await fetch(imageUrl);
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `image-${index + 1}.jpg`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
      toast({
        title: 'Image downloaded',
        description: 'Image has been saved to your device',
      });
    } catch (error) {
      console.error('Failed to download image:', error);
      toast({
        title: 'Download failed',
        description: 'Could not download the image',
        variant: 'destructive',
      });
    }
  };

  const MessageImages = ({ images }: { images: string[] }) => {
    if (!images || images.length === 0) return null;

    return (
      <div className="flex flex-row gap-3 mb-3 overflow-x-auto pb-2 custom-scrollbar">
        {images.map((img, imgIndex) => {
          const hasError = imageLoadErrors.has(img);

          return (
            <div key={imgIndex} className="relative group flex-shrink-0">
              {hasError ? (
                <div className="w-32 h-32 rounded-lg bg-gray-100 dark:bg-gray-800 flex flex-col items-center justify-center border border-gray-200 dark:border-gray-700">
                  <ImageIcon size={32} className="text-gray-400 mb-2" />
                  <p className="text-xs text-gray-500 text-center px-2">Failed to load</p>
                </div>
              ) : (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={img}
                    alt={`Uploaded ${imgIndex + 1}`}
                    className="w-32 h-32 rounded-lg object-cover cursor-pointer transition-all duration-200 hover:opacity-90 hover:shadow-lg border-2 border-transparent hover:border-army-olive"
                    onError={() => handleImageError(img)}
                    onClick={() => setModalImage({ src: img, alt: `Image ${imgIndex + 1}` })}
                    loading="lazy"
                  />
                  <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity flex gap-1">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setModalImage({ src: img, alt: `Image ${imgIndex + 1}` });
                      }}
                      className="bg-black/50 hover:bg-black/70 text-white rounded-full p-1.5 transition-colors"
                      title="Zoom in"
                    >
                      <ZoomIn size={14} />
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        downloadImage(img, imgIndex);
                      }}
                      className="bg-black/50 hover:bg-black/70 text-white rounded-full p-1.5 transition-colors"
                      title="Download"
                    >
                      <Download size={14} />
                    </button>
                  </div>
                  {images.length > 1 && (
                    <div className="absolute bottom-2 right-2 bg-black/60 text-white text-xs px-2 py-0.5 rounded-full">
                      {imgIndex + 1}/{images.length}
                    </div>
                  )}
                </>
              )}
            </div>
          );
        })}
      </div>
    );
  };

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
              <h2 className="text-sm font-semibold tracking-wide text-foreground">AI Assistant</h2>
              {/* <p className="text-xs text-muted-foreground">
                {selectedModel.description ? `${selectedModel.description} model active` : 'Chat-ready assistant'}
              </p> */}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={handleRegenerateResponse}
              disabled={currentSessionLoading || !canChat || isRegenerating}
              className="h-9 rounded-lg px-3 text-xs hidden"
            >
              <RotateCcw size={14} className="mr-1.5" />
              {isRegenerating ? 'Regenerating...' : 'Regenerate'}
            </Button>
            {/* {currentSessionLoading && (
              <Button
                type="button"
                variant="outline"
                onClick={handleStopGeneration}
                className="h-9 rounded-lg border-red-300 bg-red-50 px-3 text-xs text-red-700 hover:bg-red-100 dark:border-red-700 dark:bg-red-900/30 dark:text-red-100"
              >
                <Square size={12} className="mr-1.5 fill-current" />
                Stop
              </Button>
            )} */}
          </div>
        </div>

        <ScrollArea
          ref={scrollAreaRef}
          className="custom-scrollbar min-h-0 flex-1 overflow-y-auto p-5"
        >
          <div className="max-w-4xl mx-auto space-y-6">
            {showWelcome ? (
              <div className="flex flex-col items-center justify-center h-full text-center px-4">
                <div className="w-20 h-20 rounded-full bg-gradient-to-r from-army-olive to-army-forest flex items-center justify-center mx-auto mb-6 shadow-lg">
                  <Bot size={36} className="text-white" />
                </div>
                <h3 className="text-2xl font-bold mb-3 text-foreground">Welcome to AI Chat</h3>
                {canChat ? (
                  <div className="mb-8 max-w-2xl w-full rounded-2xl border border-border/70 bg-muted/30 px-5 py-4 text-left">
                    <p className="text-sm text-foreground">
                      This is a{' '}
                      <span className="font-semibold">generalised chatbot</span>. For domain-specific
                      knowledge, please use our <span className="font-semibold">SLMs</span> or{' '}
                      <span className="font-semibold">MILBots</span>.
                    </p>
                    <div className="mt-4 flex flex-wrap items-center gap-3">
                      <Link href="/slm" className="inline-flex">
                        <Button
                          type="button"
                          className="h-9 rounded-full bg-army-forest px-4 text-xs font-semibold text-white hover:bg-army-forest/90"
                        >
                          <Cpu size={14} className="mr-2" />
                          SLMs
                          <span className="ml-2 rounded-full bg-white/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider">
                            New
                          </span>
                        </Button>
                      </Link>
                      <Link href="/sop-compendium" className="inline-flex">
                        <Button
                          type="button"
                          className="h-9 rounded-full bg-army-forest px-4 text-xs font-semibold text-white hover:bg-army-forest/90"
                        >
                          <Shield size={14} className="mr-2" />
                          MILBots
                        </Button>
                      </Link>
                    </div>
                  </div>
                ) : (
                  <p className="text-muted-foreground mb-8 max-w-md">
                    Select a chat from history or click New Chat to begin
                  </p>
                )}
                {canChat && (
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
                        className="text-left justify-start h-auto p-4 whitespace-normal rounded-xl border border-border/70 bg-background hover:bg-muted/40 transition-all duration-200"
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
                  key={`${message.id || index}-${message.timestamp}`}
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
                        {message.images && message.images.length > 0 && (
                          <MessageImages images={message.images} />
                        )}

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
                            <span className="mr-1 text-xs">Copy</span>
                            {copiedMessageId === message.id ? (
                              <Check size={10} className="text-green-600" />
                            ) : (
                              <Copy size={10} />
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
            {selectedImages.length > 0 && (
              <div className="mb-3 flex flex-row gap-3 overflow-x-auto border-b border-border/70 pb-3">
                {selectedImages.map((image, index) => (
                  <div key={image.id} className="relative group flex-shrink-0">
                    <div className="relative">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={image.preview}
                        alt={`Preview ${index + 1}`}
                        className="w-20 h-20 rounded-lg object-cover border-2 border-army-olive shadow-sm hover:shadow-md transition-shadow"
                      />
                      {!isUploading && (
                        <button
                          onClick={() => removeImage(index)}
                          className="absolute -top-2 -right-2 bg-red-500 hover:bg-red-600 text-white rounded-full p-1 opacity-0 group-hover:opacity-100 transition-all duration-200 shadow-md"
                          disabled={isUploading}
                          title="Remove image"
                        >
                          <X size={14} />
                        </button>
                      )}
                    </div>
                    <p className="text-xs text-center mt-1 text-muted-foreground truncate max-w-20">
                      {image.file.name.length > 15
                        ? `${image.file.name.substring(0, 12)}...`
                        : image.file.name}
                    </p>
                  </div>
                ))}
              </div>
            )}

            <form
              onSubmit={handleSubmit}
              className="flex items-end gap-2 rounded-2xl border border-border/70 bg-card p-2 shadow-sm focus-within:border-army-olive focus-within:ring-2 focus-within:ring-army-olive/20"
            >
              <input
                type="file"
                ref={fileInputRef}
                accept="image/png,image/jpeg,image/gif,image/webp,image/svg+xml,image/bmp"
                multiple
                className="hidden"
                onChange={handleImageSelect}
                disabled={currentSessionLoading || !canChat || isUploading}
              />

              {selectedModel?.multiModal && (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => fileInputRef.current?.click()}
                  className="relative h-10 w-10 shrink-0 rounded-xl text-muted-foreground hover:bg-army-olive/10 hover:text-army-forest"
                  disabled={currentSessionLoading || !canChat || isUploading || selectedImages.length >= 5}
                  title={selectedImages.length >= 5 ? "Maximum 5 images reached" : "Attach images"}
                >
                  <Paperclip size={18} />
                  {selectedImages.length > 0 && (
                    <span className="absolute -top-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full bg-army-olive text-xs text-white">
                      {selectedImages.length}
                    </span>
                  )}
                </Button>
              )}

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
                placeholder={
                  selectedModel?.multiModal
                    ? selectedImages.length > 0
                      ? `Ask about your image${selectedImages.length > 1 ? 's' : ''}... (${selectedImages.length} selected)`
                      : 'Type your question... (optionally attach images)'
                    : `Please type your query ...`
                }
                disabled={currentSessionLoading || !canChat || isUploading}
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
                    <Eraser size={16} />
                  </Button>
                )}

                <div className="hidden sm:block">
                  <ModelSelector
                    selectedModel={selectedModel}
                    availableModels={availableModels}
                    onModelChange={(model) => {
                      setSelectedModel(model);
                      if (!model.multiModal) {
                        setSelectedImages([]);
                      }
                    }}
                    showLabel={false}
                  />
                </div>

                <Button
                  type="submit"
                  disabled={
                    !input.trim() ||
                    currentSessionLoading ||
                    !canChat ||
                    isUploading
                  }
                  className="h-10 rounded-xl bg-gradient-to-r from-army-olive to-army-forest px-4 shadow-md transition-all hover:opacity-90"
                  title="Send message"
                >
                  {isUploading ? (
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  ) : (
                    <Send size={16} />
                  )}
                </Button>
              </div>
            </form>

            <p className="mt-2 text-center text-xs text-muted-foreground">
              AI models can make mistakes. Consider checking important information.
              {selectedImages.length > 0 && ` • ${selectedImages.length} image${selectedImages.length > 1 ? 's' : ''} ready to send`}
            </p>
          </div>
        </div>
      </div>

      {/* Image Modal */}
      {modalImage && (
        <ImageModal
          src={modalImage.src}
          alt={modalImage.alt}
          onClose={() => setModalImage(null)}
        />
      )}
    </>
  );
};

export default ChatInterface;