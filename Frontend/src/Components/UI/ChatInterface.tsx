import React, { useState, useRef, useEffect } from 'react';
import Image from 'next/image';
import { Button } from './Button';
import { Textarea } from './TextArea';
import { ScrollArea } from './scroll-area';
import { Send, User, Bot, Copy, Check, Image as ImageIcon, X, ZoomIn, Download } from 'lucide-react';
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

// Image Modal Component for full-screen view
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
      className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div className="relative max-w-[90vw] max-h-[90vh]">
        <Image
          src={src}
          alt={alt}
          fill
          className="object-contain rounded-lg"
          onClick={(e) => e.stopPropagation()}
        />
        <button
          onClick={onClose}
          className="absolute -top-10 right-0 text-white hover:text-gray-300 transition-colors"
        >
          <X size={24} />
        </button>
      </div>
    </div>
  );
};

const ChatInterface: React.FC<ChatInterfaceProps> = ({ className, isChatStarted }) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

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
  const [selectedImages, setSelectedImages] = useState<ImageFile[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [imageLoadErrors, setImageLoadErrors] = useState<Set<string>>(new Set());
  const [modalImage, setModalImage] = useState<{ src: string; alt: string } | null>(null);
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

  const handleImageSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const imageFiles = files.filter(file => file.type.startsWith('image/'));
    
    if (imageFiles.length === 0) {
      toast({
        title: 'Invalid file type',
        description: 'Please select image files (PNG, JPEG, etc.)',
        variant: 'destructive',
      });
      return;
    }

    // Limit to 5 images per message
    if (selectedImages.length + imageFiles.length > 5) {
      toast({
        title: 'Too many images',
        description: 'Maximum 5 images per message',
        variant: 'destructive',
      });
      return;
    }

    // Convert images to data URLs for persistence
    const newImages: ImageFile[] = [];
    for (const file of imageFiles) {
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
    
    // Clear file input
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

  const sendMessageToAPI = async (messageText: string, images: ImageFile[]) => {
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
    const sessionId = currentSession.id;
    
    // Create a copy of images to use in the API call
    const imagesToSend = [...images];
    
    // Add user message with images - store data URLs for persistence
    addMessage(sessionId, { 
      role: 'user', 
      content: messageText,
      images: imagesToSend.map(img => img.dataUrl || img.preview),
      model: selectedModel.id 
    });

    // Add loading message
    const loadingMessage = {
      role: 'assistant' as const,
      content: '',
      loading: true,
      model: selectedModel.id,
    };
    addMessage(sessionId, loadingMessage);
    setSessionLoading(sessionId, true);
    setIsLoading(true);
    setIsUploading(true);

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
          headers: {
            'Content-Type': 'multipart/form-data',
          },
          timeout: 30000,
        }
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

    await sendMessageToAPI(suggestion, []);
  };

  const formatTime = (date: Date) =>
    date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  const showWelcome = !currentSession || currentSession.messages.length === 0;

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

  // Component to render images in a single horizontal line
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
                  <Image
                    src={img}
                    alt={`Uploaded ${imgIndex + 1}`}
                    width={128}
                    height={128}
                    className="w-32 h-32 rounded-lg object-cover cursor-pointer transition-all duration-200 hover:opacity-90 hover:shadow-lg border-2 border-transparent hover:border-army-olive"
                    onError={() => handleImageError(img)}
                    onClick={() => setModalImage({ src: img, alt: `Image ${imgIndex + 1}` })}
                    loading="lazy"
                  />
                  {/* Image action buttons overlay */}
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
                  {/* Image counter badge for multiple images */}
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
                        onClick={() => handleSuggestionClick(suggestion)}
                        disabled={!isChatStarted || currentSessionLoading}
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
                      'max-w-[85%] rounded-xl p-4 relative shadow-sm',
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
                        {/* Display images in horizontal line */}
                        {message.images && message.images.length > 0 && (
                          <MessageImages images={message.images} />
                        )}
                        
                        {message.content && message.content.trim() && (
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
                        )}
                      </div>
                    )}
                    <div className="flex items-center justify-between mt-2">
                      <p
                        className={cn(
                          'text-xs',
                          message.role === 'user' ? 'text-white/70' : 'text-muted-foreground'
                        )}
                      >
                        {formatTime(message.timestamp)}
                      </p>
                      {message.role === 'assistant' && !message.loading && message.content && (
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
          <div className="mx-auto p-4">
            {/* Image Preview Area - Horizontal line */}
            {selectedImages.length > 0 && (
              <div className="flex flex-row gap-3 mb-4 pb-3 border-b border-gray-200 dark:border-border overflow-x-auto">
                {selectedImages.map((image, index) => (
                  <div key={image.id} className="relative group flex-shrink-0">
                    <div className="relative">
                      <Image
                        src={image.preview}
                        alt={`Preview ${index + 1}`}
                        width={80}
                        height={80}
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
                {/* Image Upload Button */}
                <input
                  type="file"
                  ref={fileInputRef}
                  accept="image/png, image/jpeg, image/jpg, image/gif, image/webp"
                  multiple
                  className="hidden"
                  onChange={handleImageSelect}
                  disabled={currentSessionLoading || !canChat || isUploading}
                />

                <Button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="relative h-12 w-12 rounded-xl border-2 border-gray-300 dark:border-border flex items-center justify-center hover:bg-army-olive/10 transition-colors"
                  disabled={currentSessionLoading || !canChat || isUploading || selectedImages.length >= 5}
                  title={selectedImages.length >= 5 ? "Maximum 5 images reached" : "Upload images"}
                >
                  <ImageIcon size={18} />
                  {selectedImages.length > 0 && (
                    <span className="absolute -top-1 -right-1 bg-army-olive text-white text-xs rounded-full w-5 h-5 flex items-center justify-center">
                      {selectedImages.length}
                    </span>
                  )}
                </Button>

                {/* Textarea */}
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
                  placeholder={`Message ${selectedModel?.description || 'AI'}... ${selectedImages.length > 0 ? `(${selectedImages.length} image${selectedImages.length > 1 ? 's' : ''} selected)` : ''}`}
                  disabled={currentSessionLoading || !canChat || isUploading}
                  rows={1}
                  className="flex-1 px-4 rounded-xl border-2 border-gray-300 dark:border-border focus:border-army-olive transition-colors min-h-12 max-h-40 resize-none overflow-y-auto"
                />

                {/* Send Button */}
                <Button
                  type="submit"
                  disabled={(!input.trim() ) || currentSessionLoading || !canChat || isUploading}
                  className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all h-12 px-6 rounded-xl shadow-md"
                >
                  {isUploading ? (
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : (
                    <Send size={18} />
                  )}
                </Button>
              </form>
            </div>
            
            <p className="text-xs text-muted-foreground mt-3 text-center font-medium">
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