import React, { useEffect, useState, useRef } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from './Button';
import { ScrollArea } from './scroll-area';
import { History, MessageSquare, Clock, FileText, ArrowRight, Pencil, Trash2 } from 'lucide-react';
import axios from 'axios';
import Lottie from 'lottie-react';
import no_data from '../../../public/animations/no_data.json';
import { toast } from '@/Hooks/useToast';
import { URL } from '@/lib/constants';
import { isSynopsisQuery } from '@/lib/chatUtils';
import ReactMarkdown from 'react-markdown';
import { useDocQueryStore } from '@/lib/stores/docQueryStore';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';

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
  name?: string;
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
  const [editingChatId, setEditingChatId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const { chatId: currentChatId, chatName, setChatName } = useDocQueryStore();
  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({
    isOpen: false,
    title: '',
    description: '',
    onConfirm: () => {},
  });

  // Sync: when chatName changes from the header, update the matching session in local state
  useEffect(() => {
    if (currentChatId && chatName) {
      setChatSessions(prev =>
        prev.map(s =>
          s.chat_id === String(currentChatId) ? { ...s, name: chatName } : s
        )
      );
    }
  }, [currentChatId, chatName]);

  const getSessionTitle = (session: ChatSession) => {
    if (session.name) return session.name;
    const firstRealQuestion = session.history.find(h => h.query?.trim().toLowerCase() !== 'give me the synopsis');
    if (firstRealQuestion) return firstRealQuestion.query.slice(0, 50);
    return 'New Chat';
  };

  const handleStartRename = (e: React.MouseEvent, session: ChatSession) => {
    e.stopPropagation();
    setEditingChatId(session.chat_id);
    setEditingName(getSessionTitle(session));
    setTimeout(() => inputRef.current?.focus(), 0);
  };

  const handleSaveRename = async (chatId: string) => {
    const trimmed = editingName.trim();
    if (!trimmed) {
      setEditingChatId(null);
      return;
    }
    setEditingChatId(null);
    setChatSessions(prev => prev.map(s => s.chat_id === chatId ? { ...s, name: trimmed } : s));
    // Sync to store if this is the currently active chat
    if (String(currentChatId) === chatId) {
      setChatName(trimmed);
    }
    try {
      await axios.patch(`${URL}/api/backend/${chatId}/rename`, { name: trimmed }, { withCredentials: true });
    } catch (error) {
      console.error('Failed to rename chat', error);
    }
  };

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
    // Ensure timezone-naive strings (no Z / +offset) are treated as UTC,
    // not as local time — which caused a ~6h offset in production.
    const normalized =
      isoDate && !isoDate.endsWith('Z') && !/[+-]\d{2}:\d{2}$/.test(isoDate)
        ? isoDate + 'Z'
        : isoDate;
    const date = new Date(normalized);
    const now = new Date();
    const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);
    const diffInMinutes = Math.floor(diffInSeconds / 60);
    const diffInHours = Math.floor(diffInMinutes / 60);
    const diffInDays = Math.floor(diffInHours / 24);

    if (diffInMinutes < 1) {
      return 'just now';
    } else if (diffInMinutes < 60) {
      return `${diffInMinutes}m ago`;
    } else if (diffInHours < 24) {
      return `${diffInHours}h ago`;
    } else {
      return `${diffInDays}d ago`;
    }
  };

  const executeDeleteSession = async (chatId: string) => {
    try {
      await axios.delete(`${URL}/api/backend/chats/${chatId}`, { withCredentials: true });
      setChatSessions((prev) => prev.filter((session) => session.chat_id !== chatId));
      if (selectedChatId === chatId) {
        setSelectedChatId(null);
      }
      toast({
        title: 'Chat deleted',
        description: 'The selected session was deleted successfully.',
      });
    } catch (error) {
      console.error('Failed to delete chat session', error);
      toast({
        title: 'Delete failed',
        description: 'Could not delete this chat session. Please try again.',
        variant: 'destructive',
      });
    }
  };

  const handleDeleteSession = (chatId: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete Chat',
      description: 'Are you sure you want to delete this chat',
      onConfirm: () => executeDeleteSession(chatId),
    });
  };

  return (
    <>
      <ConfirmDialog
        isOpen={confirmDialog.isOpen}
        onClose={() => setConfirmDialog({ ...confirmDialog, isOpen: false })}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant="danger"
      />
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
                  className={`group border rounded-lg p-4 my-2 transition-all cursor-pointer hover:bg-muted/50 hover:border-brand-purple/50 ${selectedChatId === session.chat_id ? 'border-brand-purple bg-brand-purple/5' : ''
                    }`}
                  onClick={() => handleLoadSession(session)}
                >
                  <div className="flex items-start gap-3">
                    <div className="flex-shrink-0 p-2 rounded-full bg-brand-purple/10">
                      <MessageSquare className="h-4 w-4 text-army-olive" />
                    </div>
                    <div className="flex-1 min-w-0">
                      {/* Title row */}
                      <div className="flex items-center gap-1 mb-2">
                        <div className="min-w-0 flex-1">
                          {editingChatId === session.chat_id ? (
                            <input
                              ref={inputRef}
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') handleSaveRename(session.chat_id);
                                if (e.key === 'Escape') setEditingChatId(null);
                              }}
                              onBlur={() => handleSaveRename(session.chat_id)}
                              onClick={(e) => e.stopPropagation()}
                              className="text-sm font-medium w-full bg-transparent border-b border-brand-purple outline-none"
                              autoFocus
                            />
                          ) : (
                            <h3 className="text-sm font-medium truncate max-w-[200px]">
                              {getSessionTitle(session)}
                            </h3>
                          )}
                        </div>
                        {editingChatId !== session.chat_id && (
                          <>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => handleStartRename(e, session)}
                              className="h-6 w-6 p-0 flex-shrink-0 opacity-0 group-hover:opacity-100 hover:bg-muted"
                            >
                              <Pencil size={10} />
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDeleteSession(session.chat_id);
                              }}
                              className="h-6 w-6 p-0 flex-shrink-0 opacity-0 group-hover:opacity-100 hover:bg-destructive hover:text-destructive-foreground"
                            >
                              <Trash2 size={10} />
                            </Button>
                          </>
                        )}
                      </div>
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
    </>
  );
};

export default QueryHistory;
