import React, { useRef, useEffect, useState } from 'react';
import { User, Bot, FileText, Copy, Check, MessageCircle, ThumbsUp, ThumbsDown, ChevronDown, ChevronUp } from 'lucide-react';
import { ChatMessage } from '@/lib/stores/docQueryStore';
import ChatLoader from './ChatLoader';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { Badge } from './Badge';
import { Button } from './Button';
import { toast } from '@/Hooks/useToast';
import { parseMessageContent, fixMarkdownIndentation, sanitizeHtmlContent } from '@/lib/chatUtils';

interface ChatHistoryProps {
  messages: Array<ChatMessage & { sourceChunks?: string[]; sourceTooltips?: string[] }>;
  onFollowUpClick?: (question: string) => void;
  onSourceClick?: (chunk: string) => void;
  onFeedback?: (messageId: string, feedback: number) => void;
  feedbackEnabled?: (messageId: string) => boolean;  // Function to check if feedback is enabled for a message
  showCopyButton?: boolean;
  className?: string;
}

const ChatHistory: React.FC<ChatHistoryProps> = ({
  messages,
  onFollowUpClick,
  onSourceClick,
  onFeedback,
  feedbackEnabled,
  showCopyButton = true,
  className = 'space-y-4 max-h-[59dvh] overflow-y-auto custom-scrollbar',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [feedbackStates, setFeedbackStates] = useState<Record<string, number>>({});
  const [expandedSources, setExpandedSources] = useState<Record<string, boolean>>({});

  // Helper function to deduplicate sources based on filename + page
  const deduplicateSources = (sources: string[], tooltips?: string[]) => {
    const seen = new Set<string>();
    const deduplicated: Array<{ source: string; tooltip?: string }> = [];
    
    sources.forEach((source, index) => {
      if (!seen.has(source)) {
        seen.add(source);
        deduplicated.push({
          source,
          tooltip: tooltips?.[index],
        });
      }
    });
    
    return deduplicated;
  };

  const toggleSourcesExpanded = (messageId: string) => {
    setExpandedSources(prev => ({
      ...prev,
      [messageId]: !prev[messageId],
    }));
  };
  
  const handleCopyMessage = async (content: string | string[], messageId: string) => {
    try {
      const textToCopy = Array.isArray(content) ? content.join('\n') : content;
      await navigator.clipboard.writeText(textToCopy);

      setCopiedMessageId(messageId);
      toast({
        title: 'Copied to clipboard',
        description: 'Answer has been copied to your clipboard',
      });

      setTimeout(() => {
        setCopiedMessageId(null);
      }, 1000);
    } catch {
      toast({
        title: 'Failed to copy',
        description: 'Could not copy to clipboard',
        variant: 'destructive',
      });
    }
  };

  const handleFollowUpClick = (question: string) => {
    if (onFollowUpClick) {
      onFollowUpClick(question);
    }
  };

  const handleFeedback = (messageId: string, feedback: number) => {
    // Toggle feedback: if same value clicked, reset to 0
    const currentFeedback = feedbackStates[messageId] || 0;
    const newFeedback = currentFeedback === feedback ? 0 : feedback;
    
    setFeedbackStates(prev => ({
      ...prev,
      [messageId]: newFeedback,
    }));

    if (onFeedback) {
      onFeedback(messageId, newFeedback);
    }
  };

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages]);

  return (
    <div ref={containerRef} className={className}>
      {messages.map((message) => (
        <div
          key={message.id}
          className={`flex gap-3 ${message.type === 'question' ? 'justify-end' : 'justify-start'}`}
        >
          {message.type === 'answer' && (
            <div className="flex-shrink-0 w-8 h-8 flex items-center justify-center rounded-full bg-gradient-to-r from-army-olive to-army-forest text-white">
              <Bot size={16} />
            </div>
          )}

          <div
            className={`max-w-[75%] rounded-lg p-4 relative ${
              message.type === 'question' ? 'bg-muted text-foreground' : 'bg-muted text-foreground'
            }`}
          >
            {message.type === 'answer' ? (
              (() => {
                if (message.loading) {
                  return <ChatLoader />;
                }
                const contentStr = Array.isArray(message.content)
                  ? message.content.join('\n')
                  : message.content;

                const parsedContent = parseMessageContent(contentStr);
                const fixedMainContent = sanitizeHtmlContent(fixMarkdownIndentation(parsedContent.mainContent));

                return (
                  <div className="space-y-3">
                    {/* Main Content */}
                    <div className="markdown-content">
                      <ReactMarkdown 
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeRaw]}
                      >
                        {fixedMainContent}
                      </ReactMarkdown>
                    </div>

                    {/* Sources Section - Handle both parsed sources and sourceChunks with deduplication */}
                    {(() => {
                      // Collect all sources (both parsed and sourceChunks)
                      const allSources = [
                        ...parsedContent.sources,
                        ...((message as { sourceChunks?: string[] }).sourceChunks || []),
                      ];
                      const allTooltips = (message as { sourceTooltips?: string[] }).sourceTooltips;
                      
                      if (allSources.length === 0) return null;
                      
                      // Deduplicate sources based on filename + page
                      const deduplicated = deduplicateSources(allSources, allTooltips);
                      const isExpanded = expandedSources[message.id];
                      
                      return (
                        <div className="pt-3 border-t border-muted-foreground/20">
                          {/* Sources Toggle Button */}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => toggleSourcesExpanded(message.id)}
                            className="h-auto p-0 hover:bg-transparent text-muted-foreground hover:text-foreground mb-2 flex items-center gap-1"
                          >
                            <FileText size={12} />
                            <span className="text-xs font-medium">
                              Sources ({deduplicated.length})
                            </span>
                            {isExpanded ? (
                              <ChevronUp size={12} />
                            ) : (
                              <ChevronDown size={12} />
                            )}
                          </Button>
                          
                          {/* Sources List - Only show when expanded */}
                          {isExpanded && (
                            <div className="flex flex-wrap gap-1 mt-2">
                              {deduplicated.map((item, index) => (
                                <Badge
                                  key={`source-${index}`}
                                  variant="outline"
                                  className="text-xs font-normal cursor-pointer hover:bg-muted/50 truncate max-w-full"
                                  onClick={() => onSourceClick && onSourceClick(item.source)}
                                  title={item.tooltip || item.source}
                                >
                                  {item.source}
                                </Badge>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })()}

                    {/* Follow-up Questions Section */}
                    {parsedContent.followUpQuestions.length > 0 && (
                      <div className="pt-3 border-t border-muted-foreground/20">
                        <p className="text-xs font-medium text-muted-foreground mb-2 flex items-center gap-1">
                          <MessageCircle size={12} />
                          Follow-up questions:
                        </p>
                        <div className="space-y-2">
                          {parsedContent.followUpQuestions.map((question, index) => (
                            <Button
                              key={index}
                              variant="outline"
                              size="sm"
                              className="text-xs h-auto p-2 text-left w-full justify-start hover:bg-muted-foreground/10 whitespace-normal break-words"
                              onClick={() => handleFollowUpClick(question)}
                            >
                              <span className="text-left leading-relaxed">{question}</span>
                            </Button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })()
            ) : (
              <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
            )}

            <div className="flex items-center justify-between mt-2">
              <p
                className={`text-xs ${
                  message.type === 'question' ? 'text-foreground/60' : 'text-muted-foreground'
                }`}
              >
                {message.timestamp.toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </p>

              {message.type === 'answer' && !message.loading && (
                <div className="flex items-center gap-1">
                  {/* Like/Dislike buttons - only show if feedback is enabled for this message */}
                  {(!feedbackEnabled || feedbackEnabled(message.id)) && (
                    <>
                      {/* Show like button only if not disliked */}
                      {feedbackStates[message.id] !== -1 && (
                        <Button
                          variant="ghost"
                          size="sm"
                          className={`h-6 px-2 hover:bg-muted-foreground/10 ${
                            feedbackStates[message.id] === 1
                              ? 'text-green-600 hover:text-green-700'
                              : 'text-muted-foreground hover:text-foreground'
                          }`}
                          onClick={() => handleFeedback(message.id, 1)}
                          title="Like this answer"
                        >
                          <ThumbsUp size={12} fill={feedbackStates[message.id] === 1 ? 'currentColor' : 'none'} />
                        </Button>
                      )}
                      {/* Show dislike button only if not liked */}
                      {feedbackStates[message.id] !== 1 && (
                        <Button
                          variant="ghost"
                          size="sm"
                          className={`h-6 px-2 hover:bg-muted-foreground/10 ${
                            feedbackStates[message.id] === -1
                              ? 'text-red-600 hover:text-red-700'
                              : 'text-muted-foreground hover:text-foreground'
                          }`}
                          onClick={() => handleFeedback(message.id, -1)}
                          title="Dislike this answer"
                        >
                          <ThumbsDown size={12} fill={feedbackStates[message.id] === -1 ? 'currentColor' : 'none'} />
                        </Button>
                      )}
                    </>
                  )}
                  
                  {/* Copy button */}
                  {showCopyButton && (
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
              )}
            </div>
          </div>

          {message.type === 'question' && (
            <div className="flex-shrink-0 w-8 h-8 flex items-center justify-center rounded-full bg-muted mr-2">
              <User size={16} />
            </div>
          )}
        </div>
      ))}
    </div>
  );
};

export default ChatHistory;
