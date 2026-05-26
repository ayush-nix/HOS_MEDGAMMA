import React from 'react';
import { Button } from './Button';
import { MessageSquare, Plus, Trash2, Clock, ChevronLeft, ChevronRight, Pencil } from 'lucide-react';
import { useHospitalChatStore } from '@/lib/stores/HospitalchatStore';
import ChatDownload from './ChatDownload';
import { cn, sessionLoggedOut } from '@/lib/utils';
import axios, { AxiosError } from 'axios';
import { useToast } from '@/Hooks/useToast';
import { useRouter } from 'next/navigation';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import { stripMarkdown } from '@/lib/chatUtils';
import { HOSPITAL_CHAT_RENAME, HOSPITAL_NEW_CHAT, HOSPITAL_CHAT_DELETE } from '@/lib/constants';

interface ChatSidebarProps {
  className?: string;
  setIsChatStarted: (started: boolean) => void;
}

const HospitalChatSidebar: React.FC<ChatSidebarProps> = ({ className, setIsChatStarted }) => {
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
    updateSessionTitle,
  } = useHospitalChatStore();
  const visibleSessions = chatSessions.filter((session) => 
    session.messages.length > 0 || session.id === currentSessionId
  );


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
      await axios.patch(HOSPITAL_CHAT_RENAME, { chat_id: sessionId, name: trimmed }, { withCredentials: true });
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
      console.log("=================================================HOSPITAL BOT")
      const response = await axios.post(HOSPITAL_NEW_CHAT, null, { withCredentials: true });
      const chat_id = response.data.chat_id;
      setChatId(chat_id);

      clearCurrentSession();
      createNewSession(chat_id);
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
      await axios.delete(`${HOSPITAL_CHAT_DELETE}?chat_id=${sessionId}`, {
        withCredentials: true,
      });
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
    <div className={cn('flex h-full shrink-0 overflow-hidden custom-scrollbar', className)}>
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
          'flex h-full flex-shrink-0 flex-col overflow-hidden rounded-2xl border border-border/70 bg-background shadow-sm transition-all duration-300 ease-in-out',
          sidebarOpen ? 'w-[24rem] min-w-[24rem] max-w-[24rem]' : 'w-0 min-w-0 border-0'
        )}
      >
        {/* Header */}
        <div className="border-b border-border/70 bg-muted/30 p-3">
          <div className="flex items-center justify-between mb-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wide text-foreground">
              <MessageSquare size={16} className="text-army-olive" />
              Chat History
            </h2>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setSidebarOpen(false)}
              className="h-7 w-7 rounded-lg p-0 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <ChevronRight size={14} />
            </Button>
          </div>
          <Button
            onClick={handleNewChat}
            className="w-full rounded-xl bg-gradient-to-r from-army-olive to-army-forest transition-all hover:opacity-90"
          >
            <Plus size={16} className="mr-2" />
            New Chat
          </Button>
        </div>

        {/* Native scroll: Radix ScrollArea’s scrollbar sat beside the viewport, breaking horizontal balance. */}

        <div className="custom-scrollbar flex-1 min-h-0 overflow-y-auto overflow-x-hidden px-3 py-2">
          <div className="space-y-2">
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
                  <div
                    key={session.id}
                    className={cn(
                      'group cursor-pointer rounded-xl border p-2.5 transition-all duration-200 w-full box-border ',
                      currentSessionId === session.id
                        ? 'border-army-olive/40 bg-army-olive/10 shadow-sm'
                        : 'border-border/70 bg-card hover:border-army-olive/30 hover:bg-muted/50 hover:shadow-sm'
                    )}
                    onClick={() => setCurrentSession(session.id)}
                  >
                    <div className="space-y-2 overflow-hidden ">
                      {/* Title */}
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1 overflow-hidden">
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
                              className="w-full min-w-0 border-b border-army-olive bg-transparent text-sm font-medium outline-none"
                              autoFocus
                            />
                          ) : (
                            <h3 className="truncate text-sm font-medium">
                              {session.title}
                            </h3>
                          )}
                        </div>
                        <div className={cn(
                          "flex flex-shrink-0 items-center gap-0.5 transition-opacity duration-200 text-muted-foreground",
                          currentSessionId === session.id ? "opacity-100" : "opacity-0 group-hover:opacity-100"
                        )}>
                          {editingSessionId !== session.id && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => handleStartRename(e, session.id, session.title)}
                              className="h-6 w-6 rounded-md p-0 hover:bg-muted hover:text-foreground transition-colors"
                              title="Rename chat"
                              aria-label="Rename chat"
                            >
                              <Pencil size={12} />
                            </Button>
                          )}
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
                              compact
                            />
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteChat(session.id);
                            }}
                            className="h-6 w-6 rounded-md p-0 hover:bg-destructive hover:text-destructive-foreground transition-colors"
                            title="Delete chat"
                            aria-label="Delete chat"
                          >
                            <Trash2 size={12} />
                          </Button>
                        </div>
                      </div>

                      {/* Metadata */}
                      <div className="flex items-center text-xs text-muted-foreground">
                        <div className="flex items-center gap-1">
                          <Clock size={10} />
                          <span>{formatRelativeTime(session.updatedAt)}</span>
                        </div>
                        {/* <Badge variant="outline" className={cn('text-xs')}>
                          {session.model.replace('model-', 'GPT-').replace('claude-3-', 'Claude ')}
                        </Badge> */}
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
                  </div>
                ))
            )}
          </div>
        </div>
      </div>

      {!sidebarOpen && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setSidebarOpen(true)}
          className="fixed right-4 top-1/2 z-50 h-11 w-11 -translate-y-1/2 rounded-full border border-border/70 bg-background p-0 shadow-md transition-all duration-200 hover:border-army-olive/40 hover:bg-army-olive/10"
        >
          <ChevronLeft size={18} className="text-army-olive" />
        </Button>
      )}
    </div>
  );
};

export default HospitalChatSidebar;
