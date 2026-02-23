import React, { useEffect, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from './Button';
import { ScrollArea } from './scroll-area';
import { History, MessageSquare, Clock, FileText, ArrowRight } from 'lucide-react';
import axios from 'axios';
import Lottie from 'lottie-react';
import no_data from '../../../public/animations/no_data.json';
import { toast } from '@/Hooks/useToast';
import { URL } from '@/lib/constants';
import { isSynopsisQuery } from '@/lib/chatUtils';
import ReactMarkdown from 'react-markdown';

interface FileItem {
  filename: string;
  mimetype: string;
}

interface QA {
  query: string;
  answer: string;
  timestamp: string;
}

interface ChatSession {
  _id: string;
  chat_id: string;
  user_id: string;
  created_at: string;
  files: FileItem[];
  history: QA[];
}

interface QueryHistoryProps {
  onClose: () => void;
  onLoadSession: (session: ChatSession) => void;
}

const QueryHistory: React.FC<QueryHistoryProps> = ({ onClose, onLoadSession }) => {
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([]);
  const [selectedChatId, setSelectedChatId] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await axios.get(`${URL}/api/backend/chats`, { withCredentials: true });
        setChatSessions(res.data);
        console.log(res.data);
      } catch (error) {
        console.error('Failed to fetch chat sessions', error);
      }
    };
    fetchData();
  }, []);

  const handleLoadSession = (session: ChatSession) => {
    setSelectedChatId(session.chat_id);
    onLoadSession(session);
    toast({
      title: 'Chat loaded',
      description: 'Previous conversation loaded in main panel',
    });
    onClose();
  };

  const formatDate = (isoDate: string): string => {
    const date = new Date(isoDate);
    const now = new Date();
    const diffInHours = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60));

    if (diffInHours < 24) {
      return `${diffInHours}h ago`;
    } else {
      const diffInDays = Math.floor(diffInHours / 24);
      return `${diffInDays}d ago`;
    }
  };

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-lg">
            <History className="h-4 w-4 text-army-olive" />
            Query Sessions
          </CardTitle>
          <Button variant="ghost" size="sm" onClick={onClose}>
            ✕
          </Button>
        </div>
      </CardHeader>

      <CardContent className="p-0 h-[calc(80dvh-8rem)]">
        <ScrollArea className="h-full px-4 pb-4 space-y-4">
          {chatSessions.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full py-12 animate-fadeIn">
              <Lottie animationData={no_data} loop={true} className="w-60 h-60" />
              <div className="mt-6 text-lg font-semibold text-army-olive">No history yet!</div>
              <div className="text-muted-foreground mt-2 text-sm text-center">
                Start asking questions about your documents and your history will appear here.
              </div>
            </div>
          ) : (
            chatSessions.map((session) => (
              <div
                key={session.chat_id}
                className={`border rounded-lg p-4 my-2 transition-all cursor-pointer hover:bg-muted/50 hover:border-army-olive/50 ${
                  selectedChatId === session.chat_id ? 'border-army-olive bg-army-olive/5' : ''
                }`}
                onClick={() => handleLoadSession(session)}
              >
                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0 p-2 rounded-full bg-army-olive/10">
                    <MessageSquare className="h-4 w-4 text-army-olive" />
                  </div>
                  <div className="flex-1">
                    <div className="flex items-center gap-2 text-xs text-muted-foreground mb-2">
                      <Clock className="h-3 w-3" />
                      <span>{formatDate(session.created_at)}</span>
                      {session.files.length > 0 && (
                        <>
                          <span>•</span>
                          <FileText className="h-3 w-3" />
                          <span className="truncate max-w-[200px]">
                            {session.files.map((f) => f.filename).join(', ')}
                          </span>
                        </>
                      )}
                    </div>
                    {session.history.length > 0 && (() => {
                      const lastEntry = session.history[session.history.length - 1];
                      const isSynopsis = isSynopsisQuery(lastEntry.query);
                      const displayContent = isSynopsis ? lastEntry.answer : lastEntry.query;
                      const displayLabel = isSynopsis ? 'Synopsis' : 'Question:';
                      return (
                      <div className="bg-army-olive/5 rounded-lg p-3">
                        <div className="flex gap-2 mb-1">
                          <span className="text-sm font-medium text-army-olive">
                            {displayLabel}
                          </span>
                        </div>
                        <p className="text-sm line-clamp-2"> <ReactMarkdown>{displayContent}</ReactMarkdown></p>
                        <div className="flex items-center justify-between mt-2">
                          <span className="text-xs text-muted-foreground">
                            {session.history.length}{' '}
                            {session.history.length === 1 ? 'exchange' : 'exchanges'}
                          </span>
                          <div className="flex items-center gap-1 text-xs text-army-olive font-medium">
                            <span>Load conversation</span>
                            <ArrowRight className="w-3 h-3" />
                          </div>
                        </div>
                      </div>
                    ); })()}
                  </div>
                </div>
              </div>
            ))
          )}
        </ScrollArea>
      </CardContent>
    </Card>
  );
};

export default QueryHistory;
