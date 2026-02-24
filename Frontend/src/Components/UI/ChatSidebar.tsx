import React from 'react';
import { Button } from './Button';
import { ScrollArea } from './scroll-area';
import { Card } from './Card';
import { MessageSquare, Plus, Trash2, Clock, ChevronLeft, ChevronRight, Pencil } from 'lucide-react';
import { useChatStore } from '@/lib/stores/chatStore';
import ChatDownload from './ChatDownload';
import { cn, sessionLoggedOut } from '@/lib/utils';
import axios, { AxiosError } from 'axios';
import { createChatSession, deleteChat, renameChat } from '@/lib/constants';
import { useToast } from '@/Hooks/useToast';
import { useRouter } from 'next/navigation';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import { stripMarkdown } from '@/lib/chatUtils';

interface ChatSidebarProps {
  className?: string;
  setIsChatStarted: (started: boolean) => void;
}

const ChatSidebar: React.FC<ChatSidebarProps> = ({ className, setIsChatStarted }) => {
  const {
    chatSessions,
    currentSessionId,
    sidebarOpen,
    setCurrentSession,
    deleteSession,
    setSidebarOpen,
    setChatId,
    clearCurrentSession,
    createNewSession,
    selectedModel,
    updateSessionTitle,
  } = useChatStore();
  const visibleSessions = chatSessions.filter((session) => session.messages.length > 0);

  const { toast } = useToast();
  const router = useRouter();

  const [editingSessionId, setEditingSessionId] = React.useState<string | null>(null);
  const [editingName, setEditingName] = React.useState('');
  const inputRef = React.useRef<HTMLInputElement>(null);

  const handleStartRename = (e: React.MouseEvent, sessionId: string, currentTitle: string) => {
    e.stopPropagation();
    setEditingSessionId(sessionId);
    setEditingName(currentTitle);
    setTimeout(() => inputRef.current?.focus(), 0);
  };

  const handleSaveRename = async (sessionId: string) => {
    const trimmed = editingName.trim();
    if (!trimmed) {
      setEditingSessionId(null);
      return;
    }
    setEditingSessionId(null);
    updateSessionTitle(sessionId, trimmed);
    try {
      await axios.patch(renameChat, { chat_id: sessionId, name: trimmed }, { withCredentials: true });
    } catch (error: unknown) {
      if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      }
    }
  };

  const handleCancelRename = () => {
    setEditingSessionId(null);
  };

  const [confirmDialog, setConfirmDialog] = React.useState<{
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

  const handleNewChat = async () => {
    try {
      const response = await axios.post(createChatSession, null, { withCredentials: true });
      const chat_id = response.data.chat_id;
      setChatId(chat_id);

      clearCurrentSession();
      createNewSession(selectedModel, chat_id);
      setIsChatStarted(true);
    } catch (error: unknown) {
      if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        toast({
          title: 'Failed to start new chat',
          description: error instanceof Error ? error.message : 'An unknown error occurred',
          variant: 'destructive',
        });
      }
    }
  };

  const formatRelativeTime = (date: Date) => {
    const now = new Date();
    const diffInHours = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60));
    if (diffInHours < 1) return 'Just now';
    if (diffInHours < 24) return `${diffInHours}h ago`;
    const diffInDays = Math.floor(diffInHours / 24);
    if (diffInDays < 7) return `${diffInDays}d ago`;
    return date.toLocaleDateString();
  };

  const handleDeleteChat = async (sessionId: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete Chat',
      description: 'Are you sure you want to delete this chat? This action cannot be undone.',
      onConfirm: () => executeDeleteChat(sessionId),
    });
  };

  const executeDeleteChat = async (sessionId: string) => {
    try {
      const response = await axios.delete(`${deleteChat}/?chat_id=${sessionId}`, {
        withCredentials: true,
      });
      console.log('Deleted from server', response.data);
      // Delete from local state only after successful server deletion
      deleteSession(sessionId);
    } catch (error: unknown) {
      if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        toast({
          title: 'Failed to delete chat',
          description: error instanceof Error ? error.message : 'An unknown error occurred',
          variant: 'destructive',
        });
      }
    }
  };

  return (
    <div className={cn('flex h-full overflow-y-auto custom-scrollbar', className)}>
      <ConfirmDialog
        isOpen={confirmDialog.isOpen}
        onClose={() => setConfirmDialog({ ...confirmDialog, isOpen: false })}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant="danger"
      />

      {/* Sidebar */}
      <div
        className={cn(
          'transition-all duration-300 ease-in-out bg-card border-l border-border flex flex-col h-full max-h-[95vh]',
          sidebarOpen ? 'max-w-80 min-w-80 w-80 overflow-x-hidden' : 'w-0 overflow-y-hidden'
        )}
      >
        {/* Header */}
        <div className="p-3 border-b border-border">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold flex items-center gap-2">
              <MessageSquare size={18} className="text-primary" />
              Chat History
            </h2>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setSidebarOpen(false)}
              className="h-7 w-7 p-0"
            >
              <ChevronRight size={14} />
            </Button>
          </div>
          <Button
            onClick={handleNewChat}
            className="w-full bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
          >
            <Plus size={16} className="mr-2" />
            New Chat
          </Button>
        </div>

        {/* Chat Sessions List */}

        <ScrollArea className="flex-1 p-2 max-h-[calc(95vh-140px)] max-w-80 w-80 overflow-y-hidden">
          <div className="space-y-2 overflow-y-hidden w-[312px] pr-2">
            {visibleSessions.length === 0 ? (
              <div className="text-center py-8">
                <MessageSquare size={48} className="mx-auto text-muted-foreground mb-3" />
                <p className="text-muted-foreground text-sm">
                  No chat sessions yet.
                  <br />
                  Start a new conversation!
                </p>
              </div>
            ) : (
              visibleSessions
                .sort((a, b) => b.updatedAt.getTime() - a.updatedAt.getTime())
                .map((session) => (
                  <Card
                    key={session.id}
                    className={cn(
                      'p-3 transition-all duration-200 group cursor-pointer rounded-lg',
                      currentSessionId === session.id
                        ? 'bg-army-olive/10 border-army-olive/30 shadow-md'
                        : 'hover:bg-muted/50 hover:border-army-olive/20 hover:shadow-sm'
                    )}
                    onClick={() => setCurrentSession(session.id)}
                  >
                    <div className="space-y-2 overflow-hidden">
                      {/* Title */}
                      <div className="flex items-center gap-1">
                        <div className="min-w-0 flex-1">
                          {editingSessionId === session.id ? (
                            <input
                              ref={inputRef}
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') handleSaveRename(session.id);
                                if (e.key === 'Escape') handleCancelRename();
                              }}
                              onBlur={() => handleSaveRename(session.id)}
                              onClick={(e) => e.stopPropagation()}
                              className="font-medium text-sm w-full bg-transparent border-b border-primary outline-none"
                              autoFocus
                            />
                          ) : (
                            <h3 className="font-medium text-sm truncate max-w-[150px]">
                              {session.title}
                            </h3>
                          )}
                        </div>
                        <div className="flex items-center gap-1 flex-shrink-0">
                          {editingSessionId !== session.id && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => handleStartRename(e, session.id, session.title)}
                              className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100 hover:bg-muted"
                            >
                              <Pencil size={10} />
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteChat(session.id);
                            }}
                            className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100 hover:bg-destructive hover:text-destructive-foreground"
                          >
                            <Trash2 size={10} />
                          </Button>
                        </div>
                      </div>

                      {/* Metadata */}
                      <div className="flex items-center justify-between text-xs text-muted-foreground">
                        <div className="flex items-center gap-1">
                          <Clock size={10} />
                          <span>{formatRelativeTime(session.updatedAt)}</span>
                        </div>
                        {/* <Badge variant="outline" className={cn('text-xs')}>
                          {session.model.replace('model-', 'GPT-').replace('claude-3-', 'Claude ')}
                        </Badge> */}
                        <div onClick={(e) => e.stopPropagation()}>
                          <ChatDownload
                            messages={
                              session?.messages.map((msg) => ({
                                ...msg,
                                content: msg.content,
                              })) || []
                            }
                            sessionTitle={session?.title || 'LLM Chat'}
                            disabled={!session || session.messages.length === 0}
                            className="opacity-0 group-hover:opacity-100 pr-3"
                          />
                        </div>
                      </div>

                      {/* Message count */}
                      {/* {session.messages.length > 0 && (
                        <p className="text-xs text-muted-foreground">
                          {session.messages.length / 2} message
                          {session.messages.length !== 1 ? 's' : ''}
                        </p>
                      )} */}

                      {/* Last message preview */}
                      {session.messages.length > 0 && (
                        <p className="text-xs text-muted-foreground truncate">
                          {stripMarkdown(
                            String(session.messages[session.messages.length - 1].content || '')
                          ).slice(0, 60)}
                          {stripMarkdown(
                            String(session.messages[session.messages.length - 1].content || '')
                          ).length > 60
                            ? '...'
                            : ''}
                        </p>
                      )}
                    </div>
                  </Card>
                ))
            )}
          </div>
        </ScrollArea>
      </div>

      {!sidebarOpen && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setSidebarOpen(true)}
          className="h-12 w-12 p-0 fixed top-1/2 -translate-y-1/2 right-4 z-50 bg-card border-2 border-army-olive/20 shadow-lg hover:bg-army-olive/10 hover:border-army-olive/40 transition-all duration-200 rounded-full"
        >
          <ChevronLeft size={18} className="text-army-olive" />
        </Button>
      )}
    </div>
  );
};

export default ChatSidebar;
