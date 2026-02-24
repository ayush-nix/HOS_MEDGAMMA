import React, { useRef, useEffect, useState } from 'react';
import { User, Bot, FileText, Copy, Check, Download, Eye, MessageCircle } from 'lucide-react';
import { ChatMessage } from '@/lib/stores/docGeneratorStore';
import ChatLoader from './ChatLoader';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { Badge } from './Badge';
import { Button } from './Button';
import { toast } from '@/Hooks/useToast';
import { fixMarkdownIndentation } from '@/lib/chatUtils';

interface DocGeneratorChatHistoryProps {
  messages: ChatMessage[];
  onFollowUpClick?: (question: string) => void;
  onPreviewClick?: (fileUrl: string) => void;
  showCopyButton?: boolean;
  className?: string;
}

const DocGeneratorChatHistory: React.FC<DocGeneratorChatHistoryProps> = ({
  messages,
  onPreviewClick,
  showCopyButton = true,
  className = 'space-y-4 max-h-[55dvh] overflow-y-auto custom-scrollbar',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);

  const handleCopyMessage = async (content: string, messageId: string) => {
    try {
      await navigator.clipboard.writeText(content);

      setCopiedMessageId(messageId);
      toast({
        title: 'Copied to clipboard',
        description: 'Message has been copied to your clipboard',
      });

      setTimeout(() => {
        setCopiedMessageId(null);
      }, 1000);
    } catch (error) {
      console.log(error);
      toast({
        title: 'Failed to copy',
        description: 'Could not copy to clipboard',
        variant: 'destructive',
      });
    }
  };

  const handleDownloadFile = (fileUrl: string, fileName: string) => {
    const link = document.createElement('a');
    link.href = fileUrl;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    toast({
      title: 'Download started',
      description: 'Your document is being downloaded',
    });
  };

  useEffect(() => {
    if (containerRef.current) {
      const container = containerRef.current;
      container.scrollTop = container.scrollHeight;
    }
  }, [messages]);

  const renderMessage = (message: ChatMessage) => {
    if (message.loading) {
      return <ChatLoader />;
    }

    const isUser = message.type === 'question';
    const content = message.content;

    return (
      <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} mb-4`}>
        <div
          className={`flex max-w-[85%] ${
            isUser ? 'flex-row-reverse' : 'flex-row'
          } items-start space-x-2`}
        >
          <div
            className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
              isUser
                ? 'bg-muted ml-2'
                : 'bg-gradient-to-r from-army-olive to-army-forest text-white mr-2'
            }`}
          >
            {isUser ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
          </div>

          <div
            className={`rounded-lg px-4 py-2 ${
              isUser ? 'bg-muted text-foreground' : 'bg-muted text-foreground'
            }`}
          >
            {isUser ? (
              <p className="text-sm leading-relaxed whitespace-pre-wrap">{content}</p>
            ) : (
              <div className="prose prose-sm max-w-none dark:prose-invert">
                <div className="markdown-content">
                  <ReactMarkdown 
                    remarkPlugins={[remarkGfm]}
                    rehypePlugins={[rehypeRaw]}
                  >
                    {fixMarkdownIndentation(content)}
                  </ReactMarkdown>
                </div>
              </div>
            )}

            {/* File attachment for completed documents */}
            {message.fileUrl && message.fileName && (
              <div className="mt-3 p-3 bg-background/10 rounded-lg border border-border/20">
                <div className="flex items-center gap-2 mb-2">
                  <FileText className="h-4 w-4" />
                  <span className="text-sm font-medium">{message.fileName}</span>
                  <Badge variant="secondary" className="text-xs">
                    {message.fileType?.toUpperCase()}
                  </Badge>
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => onPreviewClick?.(message.fileUrl!)}
                    className="h-7 text-xs"
                  >
                    <Eye className="h-3 w-3 mr-1" />
                    Preview
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleDownloadFile(message.fileUrl!, message.fileName!)}
                    className="h-7 text-xs"
                  >
                    <Download className="h-3 w-3 mr-1" />
                    Download
                  </Button>
                </div>
              </div>
            )}

            {!isUser && showCopyButton && (
              <div className="flex justify-end mt-2">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => handleCopyMessage(content, message.id)}
                  className="h-6 w-6 p-0 hover:bg-background/20"
                >
                  {copiedMessageId === message.id ? (
                    <Check className="h-3 w-3" />
                  ) : (
                    <Copy className="h-3 w-3" />
                  )}
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div ref={containerRef} className={className}>
      {messages.length === 0 ? (
        <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
          <MessageCircle className="h-12 w-12 mb-4 opacity-50" />
          <p>No messages yet. Start a conversation!</p>
        </div>
      ) : (
        messages.map((message) => <div key={message.id}>{renderMessage(message)}</div>)
      )}
    </div>
  );
};

export default DocGeneratorChatHistory;
