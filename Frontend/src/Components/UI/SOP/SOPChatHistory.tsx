import React from 'react';
import ChatHistory from '../ChatHistory';
import { ChatMessage } from '@/lib/stores/docQueryStore';

interface SOPChatHistoryProps {
  messages: Array<ChatMessage & { sourceChunks?: string[]; sourceTooltips?: string[] }>;
  onFollowUpClick?: (question: string) => void;
  onSourceClick?: (chunk: string) => void;
  onFeedback?: (messageId: string, feedback: number) => void;
  feedbackEnabled?: (messageId: string) => boolean;
}

const SOPChatHistory: React.FC<SOPChatHistoryProps> = ({ 
  messages, 
  onFollowUpClick, 
  onSourceClick, 
  onFeedback,
  feedbackEnabled 
}) => {
  return (
    <div className="h-full overflow-hidden">
      <ChatHistory
        messages={messages}
        onFollowUpClick={onFollowUpClick}
        onSourceClick={onSourceClick}
        onFeedback={onFeedback}
        feedbackEnabled={feedbackEnabled}
        className="space-y-4 h-full max-h-[67dvh] overflow-y-auto custom-scrollbar pr-2 pb-4 pl-2"
      />
    </div>
  );
};

export default SOPChatHistory;
