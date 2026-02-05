import React, { useState, useRef, useEffect } from 'react';
import { Button } from './Button';
import { Download, FileText, File, Loader2, ChevronDown } from 'lucide-react';
import { toast } from '@/Hooks/useToast';
import { cn } from '@/lib/utils';

export interface UnifiedChatMessage {
  id: string;
  type?: 'question' | 'answer';
  role?: 'user' | 'assistant';
  content: string | string[];
  timestamp: Date;
  sourceChunks?: string[];
  loading?: boolean;
}

interface ChatDownloadProps {
  messages: UnifiedChatMessage[];
  sessionTitle?: string;
  disabled?: boolean;
  className?: string;
}

const ChatDownload: React.FC<ChatDownloadProps> = ({
  messages,
  sessionTitle = 'Chat Session',
  disabled = false,
  className = '',
}) => {
  const [isGeneratingPDF, setIsGeneratingPDF] = useState(false);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [ip, setIp] = useState<string>('');

  const completedMessages = messages.filter((msg) => !msg.loading);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

   const getIP = async ()=> {
    if(localStorage.getItem('ip')) {
      setIp(localStorage.getItem('ip') || '');
      return;
    }
    try {
      const res = await fetch('/api/ip', {
        credentials: 'include',
      });
      const ip = await res.text();
      console.log(ip);
      setIp(ip);
      localStorage.setItem('ip', ip);
    } catch (error) {
      console.error('Error getting IP:', error);
    }
   }

  useEffect(()=> {
    getIP();
  }, [])

  const formatMessageContent = (content: string | string[]): string => {
    if (Array.isArray(content)) {
      return content.join('\n');
    }
    return content;
  };

  const getMessageRole = (message: UnifiedChatMessage): 'user' | 'assistant' => {
    if (message.type === 'question') return 'user';
    if (message.type === 'answer') return 'assistant';
    if (message.role) return message.role;
    return 'user';
  };

  const formatTimestamp = (timestamp: Date): string => {
    return timestamp.toLocaleString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  const generateTextContent = (): string => {
    if (completedMessages.length === 0) {
      return 'No messages to export.';
    }

    let content = `${sessionTitle}\n`;
    content += `Generated on: ${new Date().toLocaleString()}\n`;
    content += `Total Messages: ${completedMessages.length}\n`;
    content += '=' + '='.repeat(50) + '\n\n';

    completedMessages.forEach((message, index) => {
      const role = getMessageRole(message);
      const roleLabel = role === 'user' ? 'You' : 'Assistant';
      const timestamp = formatTimestamp(message.timestamp);
      const messageContent = formatMessageContent(message.content);

      content += `[${index + 1}] ${roleLabel} - ${timestamp}\n`;
      content += '-'.repeat(40) + '\n';
      content += `${messageContent}\n`;

      if (message.sourceChunks && message.sourceChunks.length > 0) {
        content += '\nSources:\n';
        message.sourceChunks.forEach((source, i) => {
          content += `  ${i + 1}. ${source}\n`;
        });
      }

      content += '\n' + '='.repeat(50) + '\n\n';
    });

    return content;
  };

  const downloadAsText = () => {
    try {
      const content = generateTextContent();
      const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);

      const link = document.createElement('a');
      link.href = url;
      link.download = `${sessionTitle.replace(/[^a-zA-Z0-9]/g, '_')}_${new Date().toISOString().split('T')[0]}.txt`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);

      setIsDropdownOpen(false);
      toast({
        title: 'Downloaded Successfully',
        description: 'Chat exported as text file',
      });
    } catch (error) {
      console.log(error);
      toast({
        title: 'Download Failed',
        description: 'Could not export chat as text',
        variant: 'destructive',
      });
    }
  };

  const addWatermark = (doc: any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    
    // Save the current state
    const currentFont = doc.getFont();
    const currentFontSize = doc.getFontSize();
    const currentTextColor = doc.getTextColor();
    
    // Set watermark properties
    doc.setTextColor(200, 200, 200); // Light gray color
    doc.setFontSize(50);
    doc.setFont('helvetica', 'bold');
    
    // Calculate center position
    const centerX = pageWidth / 2;
    const centerY = pageHeight / 2;
    
    // Add rotated diagonal watermark
    const watermarkText = new Date().toISOString().split('T')[0] + ' ' + ip;
    doc.saveGraphicsState();
    doc.setGState(new doc.GState({ opacity: 0.15 })); // Set opacity to 15%
    
    // Rotate and add watermark text
    doc.text(watermarkText, centerX, centerY, {
      angle: 45,
      align: 'center',
      baseline: 'middle'
    });
    
    doc.restoreGraphicsState();
    
    // Restore original state
    doc.setFont(currentFont.fontName, currentFont.fontStyle);
    doc.setFontSize(currentFontSize);
    doc.setTextColor(currentTextColor);
  };

  const downloadAsPDF = async () => {
    try {
      setIsGeneratingPDF(true);

      const { jsPDF } = await import('jspdf');

      const doc = new jsPDF();
      const pageWidth = doc.internal.pageSize.getWidth();
      const pageHeight = doc.internal.pageSize.getHeight();
      const margin = 20;
      const lineHeight = 6;
      const maxWidth = pageWidth - margin * 2;

      let y = margin;
      
      // Add watermark to the first page
      addWatermark(doc);

      doc.setFontSize(16);
      doc.setFont('helvetica', 'bold');
      doc.text(sessionTitle, margin, y);
      y += lineHeight * 2;

      doc.setFontSize(10);
      doc.setFont('helvetica', 'normal');
      doc.text(`Generated on: ${new Date().toLocaleString()}`, margin, y);
      y += lineHeight;
      doc.text(`Total Messages: ${completedMessages.length}`, margin, y);
      y += lineHeight * 2;

      completedMessages.forEach((message, index) => {
        const role = getMessageRole(message);
        const roleLabel = role === 'user' ? 'You' : 'Assistant';
        const timestamp = formatTimestamp(message.timestamp);
        const messageContent = formatMessageContent(message.content);

        if (y > pageHeight - 40) {
          doc.addPage();
          addWatermark(doc);
          y = margin;
        }

        doc.setFontSize(12);
        doc.setFont('helvetica', 'bold');
        doc.text(`[${index + 1}] ${roleLabel} - ${timestamp}`, margin, y);
        y += lineHeight;

        doc.setFontSize(10);
        doc.setFont('helvetica', 'normal');

        const lines = doc.splitTextToSize(messageContent, maxWidth);
        lines.forEach((line: string) => {
          if (y > pageHeight - 20) {
            doc.addPage();
            addWatermark(doc);
            y = margin;
          }
          doc.text(line, margin, y);
          y += lineHeight;
        });

        if (message.sourceChunks && message.sourceChunks.length > 0) {
          y += lineHeight / 2;
          doc.setFont('helvetica', 'italic');
          doc.text('Sources:', margin, y);
          y += lineHeight;

          message.sourceChunks.forEach((source, i) => {
            if (y > pageHeight - 20) {
              doc.addPage();
              addWatermark(doc);
              y = margin;
            }
            const sourceText = `${i + 1}. ${source}`;
            const sourceLines = doc.splitTextToSize(sourceText, maxWidth - 10);
            sourceLines.forEach((line: string) => {
              doc.text(line, margin + 10, y);
              y += lineHeight;
            });
          });
        }

        y += lineHeight;
      });

      const fileName = `${sessionTitle.replace(/[^a-zA-Z0-9]/g, '_')}_${new Date().toISOString().split('T')[0]}.pdf`;
      doc.save(fileName);

      setIsDropdownOpen(false);
      toast({
        title: 'Downloaded Successfully',
        description: 'Chat exported as PDF file',
      });
    } catch (error) {
      console.error('PDF generation error:', error);
      toast({
        title: 'Download Failed',
        description: 'Could not export chat as PDF',
        variant: 'destructive',
      });
    } finally {
      setIsGeneratingPDF(false);
    }
  };

  const hasMessages = completedMessages.length > 0;

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setIsDropdownOpen(!isDropdownOpen)}
        disabled={disabled || !hasMessages || isGeneratingPDF}
        className="flex items-center gap-1"
      >
        {isGeneratingPDF ? (
          <>
            <Loader2 className="h-3 w-3 animate-spin" />
            Generating...
          </>
        ) : (
          <>
            <Download className="h-3 w-3" />
            Download
            <ChevronDown className={cn(
              'h-3 w-3 transition-transform',
              isDropdownOpen && 'rotate-180'
            )} />
          </>
        )}
      </Button>

      {isDropdownOpen && (
        <div className="absolute top-full left-0 mt-1 bg-popover border border-border rounded-md shadow-lg z-[9999] min-w-[120px]">
          <div className="py-1">
            <button
              onClick={downloadAsText}
              disabled={disabled || !hasMessages}
              className="flex items-center gap-2 w-full px-3 py-2 text-sm hover:bg-accent hover:text-accent-foreground transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <FileText className="h-3 w-3" />
              As Text
            </button>
            <button
              onClick={downloadAsPDF}
              disabled={disabled || !hasMessages || isGeneratingPDF}
              className="flex items-center gap-2 w-full px-3 py-2 text-sm hover:bg-accent hover:text-accent-foreground transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <File className="h-3 w-3" />
              As PDF
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default ChatDownload;
