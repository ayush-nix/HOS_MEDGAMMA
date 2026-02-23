import React, { useEffect, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Badge } from '@/Components/UI/Badge';
import { ScrollArea } from '@/Components/UI/scroll-area';
import { X, Clock, MessageSquare, ArrowRight } from 'lucide-react';
import type { Category as StoreCategory } from '@/lib/stores/sopStore';
import axios from 'axios';
import { URL } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { isSynopsisQuery } from '@/lib/chatUtils';
import { useToast } from '@/Hooks/useToast';
import { useRouter } from 'next/navigation';

interface ContextItem {
  id: string;
  metadata: Record<string, unknown>;
  page_content: string;
  type: string;
}

interface Domain {
  name: string;
  description: string | null;
  category: {
    name: string;
  };
  files: unknown[];
  is_published: boolean;
}

interface Category {
  name: string;
}

interface HistoryEntry {
  id: string;
  query: string;
  context: ContextItem[];
  answer: string;
  timestamp: string;
  domain: Domain;
  category: Category;
}

interface ChatSession {
  _id: string;
  user_id: string;
  chat_id: string;
  created_at: string;
  files: unknown[];
  history: HistoryEntry[];
}

interface SOPQueryHistoryProps {
  selectedCategory: StoreCategory | null;
  onClose: () => void;
  onLoadSession: (session: ChatSession) => void;
}

const SOPQueryHistory: React.FC<SOPQueryHistoryProps> = ({
  selectedCategory,
  onClose,
  onLoadSession,
}) => {
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([]);
  const [selectedChatId, setSelectedChatId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const { toast } = useToast();
  const router = useRouter();

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        const params: Record<string, string> = {};
        if (selectedCategory?.id) {
          params.domain = selectedCategory.id;
        }
        const res = await axios.get(`${URL}/api/backend/sop/chats`, {
          params,
          withCredentials: true,
        });
        setChatSessions(res.data);
      } catch (error) {
        console.error('Failed to fetch chat sessions', error);
        sessionLoggedOut(error, toast, router);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCategory?.id]);

  const formatDate = (date: Date): string => {
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
    const diffDays = Math.floor(diffHours / 24);

    if (diffHours < 1) return 'Just now';
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  // Sessions are already filtered by domain on the server side.
  const filteredSessions = chatSessions;

  const handleLoadSession = (session: ChatSession) => {
    setSelectedChatId(session.chat_id);

    // Narrow the session's history to only entries that belong to the currently
    // selected bot before handing it off to the store.  This prevents messages
    // from other bots (queried inside the same chat session) from appearing in
    // the chat panel after the session is loaded.
    const filteredSession: ChatSession = selectedCategory?.id
      ? {
          ...session,
          history: session.history.filter(
            (entry) => entry.domain.name === selectedCategory.id
          ),
        }
      : session;

    onLoadSession(filteredSession);
    toast({
      title: 'Chat loaded',
      description: 'Previous conversation loaded in main panel',
    });
    onClose();
  };

  return (
    <Card className="flex flex-col h-full">
      <CardHeader className="pb-3 flex-shrink-0">
        <div className="flex items-center justify-between">
          <CardTitle className="text-base">
            Query History
            {selectedCategory && (
              <span className="text-sm font-normal text-muted-foreground ml-2">
                - {selectedCategory.name}
              </span>
            )}
          </CardTitle>
          <Button variant="ghost" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="flex-1 pt-0 overflow-hidden">
        <ScrollArea className="h-full custom-scrollbar max-h-[calc(100vh-200px)]">
          <div className="space-y-4">
            {loading ? (
              <div className="text-center py-8">
                <Clock className="h-8 w-8 mx-auto mb-2 text-muted-foreground/50 animate-pulse" />
                <p className="text-sm text-muted-foreground">Loading query history...</p>
              </div>
            ) : filteredSessions.length > 0 ? (
              filteredSessions.map((session) => (
                <div
                  key={session.chat_id}
                  className={`border rounded-lg p-4 my-2 transition-all cursor-pointer hover:bg-muted/50 hover:border-army-olive/50 ${
                    selectedChatId === session.chat_id
                      ? 'border-army-olive bg-army-olive/5'
                      : ''
                  }`}
                  onClick={() => handleLoadSession(session)}
                >
                  <div className="flex items-start gap-3">
                    <div className="flex-shrink-0 p-2 rounded-full bg-army-olive/10">
                      <MessageSquare className="h-4 w-4 text-army-olive" />
                    </div>
                    <div className="flex-1">
                      {(() => {
                        // Only show history entries that belong to the currently selected bot.
                        // A single chat session can contain entries from multiple bots (when the
                        // user switched bots without starting a new chat), so we must scope all
                        // display values — badge, preview, exchange count — to the relevant bot.
                        const botEntries = selectedCategory?.id
                          ? session.history.filter(
                              (e) => e.domain.name === selectedCategory.id
                            )
                          : session.history;
                        const firstBotEntry = botEntries[0];
                        const lastBotEntry = botEntries[botEntries.length - 1];

                        return (
                          <>
                            <div className="flex items-center gap-2 text-xs text-muted-foreground mb-2">
                              <Clock className="h-3 w-3" />
                              <span>{formatDate(new Date(session.created_at))}</span>
                              {firstBotEntry && (
                                <>
                                  <span>•</span>
                                  <Badge variant="secondary" className="text-xs">
                                    {firstBotEntry.domain.name}
                                  </Badge>
                                  <Badge variant="outline" className="text-xs">
                                    {firstBotEntry.category.name}
                                  </Badge>
                                </>
                              )}
                            </div>
                            {lastBotEntry && (() => {
                              const isSynopsis = isSynopsisQuery(lastBotEntry.query);
                              const displayContent = isSynopsis ? lastBotEntry.answer : lastBotEntry.query;
                              const displayLabel = isSynopsis ? 'Synopsis' : 'Question:';
                              return (
                                <div className="bg-army-olive/5 rounded-lg p-3">
                                  <div className="flex gap-2 mb-1">
                                    <span className="text-sm font-medium text-army-olive">
                                      {displayLabel}
                                    </span>
                                  </div>
                                  <p className="text-sm line-clamp-2">{displayContent}</p>
                                  <div className="flex items-center justify-between mt-2">
                                    <span className="text-xs text-muted-foreground">
                                      {botEntries.length}{' '}
                                      {botEntries.length === 1 ? 'exchange' : 'exchanges'}
                                    </span>
                                    <div className="flex items-center gap-1 text-xs text-army-olive font-medium">
                                      <span>Load conversation</span>
                                      <ArrowRight className="w-3 h-3" />
                                    </div>
                                  </div>
                                </div>
                              );
                            })()}
                          </>
                        );
                      })()}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-center py-8">
                <MessageSquare className="h-8 w-8 mx-auto mb-2 text-muted-foreground/50" />
                <p className="text-sm text-muted-foreground">
                  {selectedCategory
                    ? `No chat sessions found for ${selectedCategory.name}`
                    : 'No chat history available'}
                </p>
                <p className="text-xs text-muted-foreground mt-1">
                  Start asking questions and your conversations will appear here.
                </p>
              </div>
            )}
          </div>
        </ScrollArea>
      </CardContent>
    </Card>
  );
};

export default SOPQueryHistory;
