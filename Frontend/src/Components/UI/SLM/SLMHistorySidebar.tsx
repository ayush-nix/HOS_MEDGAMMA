'use client';

import React from 'react';
import axios, { AxiosError } from 'axios';
import {
  MessageSquare,
  Trash2,
  Pencil,
  PanelRightClose,
  PanelRightOpen,
  Clock,
  Check,
  X,
  Download,
  Loader2,
} from 'lucide-react';
import { useRouter } from 'next/navigation';

import { ScrollArea } from '@/Components/UI/scroll-area';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import { toast } from '@/Hooks/useToast';
import { cn, sessionLoggedOut } from '@/lib/utils';
import { slmDelete, slmRename } from '@/lib/constants';
import { SLMType, useSLMChatStore } from '@/lib/stores/slmChatStore';
import { downloadSLMSessionAsPdf } from '@/lib/slmChatExport';

interface SLMHistorySidebarProps {
  slmType: SLMType;
  isBusy?: boolean;
}

const relativeTime = (d: Date): string => {
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)}d ago`;
  return d.toLocaleDateString();
};

const TITLE_MAX_CHARS = 32;

const truncateTitle = (title: string): string => {
  const clean = (title || '').trim();
  if (clean.length <= TITLE_MAX_CHARS) return clean;
  return clean.slice(0, TITLE_MAX_CHARS - 1).trimEnd() + '…';
};

const SLMHistorySidebar: React.FC<SLMHistorySidebarProps> = ({ slmType }) => {
  const router = useRouter();
  const {
    getSlice,
    setCurrentSession,
    deleteSession,
    renameSession,
    sidebarOpen,
    setSidebarOpen,
  } = useSLMChatStore();

  const slice = getSlice(slmType);
  const sortedSessions = React.useMemo(
    () =>
      [...slice.sessions].sort(
        (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
      ),
    [slice.sessions]
  );

  const [editingId, setEditingId] = React.useState<string | null>(null);
  const [editingName, setEditingName] = React.useState('');
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [pendingDelete, setPendingDelete] = React.useState<string | null>(null);
  const [downloadingId, setDownloadingId] = React.useState<string | null>(null);

  const startRename = (e: React.MouseEvent, id: string, current: string) => {
    e.stopPropagation();
    setEditingId(id);
    setEditingName(current);
    setTimeout(() => inputRef.current?.focus(), 0);
  };

  const saveRename = async (id: string) => {
    const trimmed = editingName.trim();
    setEditingId(null);
    if (!trimmed) return;
    renameSession(slmType, id, trimmed);
    try {
      await axios.patch(
        slmRename(slmType),
        { chat_id: id, name: trimmed },
        { withCredentials: true }
      );
    } catch (err: unknown) {
      if (err instanceof AxiosError && err.response?.status === 401) {
        sessionLoggedOut({ status: 401 }, toast, router);
        return;
      }
      toast({
        title: 'Failed to rename',
        description: err instanceof Error ? err.message : 'An unknown error occurred',
        variant: 'destructive',
      });
    }
  };

  const handleDownloadPdf = async (
    e: React.MouseEvent,
    sessionId: string,
  ) => {
    e.stopPropagation();
    const session = slice.sessions.find((sess) => sess.id === sessionId);
    if (!session) return;
    if (!session.messages.some((m) => !m.loading)) {
      toast({
        title: 'Nothing to export',
        description: 'This chat has no messages yet.',
      });
      return;
    }
    setDownloadingId(sessionId);
    try {
      await downloadSLMSessionAsPdf(session);
      toast({
        title: 'Downloaded Successfully',
        description: 'Chat exported as PDF file',
      });
    } catch (err: unknown) {
      toast({
        title: 'Download Failed',
        description: err instanceof Error ? err.message : 'Could not export chat as PDF',
        variant: 'destructive',
      });
    } finally {
      setDownloadingId(null);
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    const id = pendingDelete;
    setPendingDelete(null);
    deleteSession(slmType, id);
    try {
      await axios.delete(slmDelete(slmType, id), { withCredentials: true });
    } catch (err: unknown) {
      if (err instanceof AxiosError && err.response?.status === 401) {
        sessionLoggedOut({ status: 401 }, toast, router);
        return;
      }
      toast({
        title: 'Failed to delete',
        description: err instanceof Error ? err.message : 'An unknown error occurred',
        variant: 'destructive',
      });
    }
  };

  return (
    <>
      <div
        className={cn(
          'h-full bg-gradient-to-b from-background via-background to-muted/20 border-l border-gray-200 dark:border-gray-700 transition-all duration-300 flex flex-col',
          sidebarOpen ? 'w-72' : 'w-14'
        )}
      >
        {/* Header with toggle */}
        <div className="flex items-center justify-between px-3 h-16 flex-shrink-0 border-b border-gray-200 dark:border-gray-700 bg-gradient-to-r from-army-olive/5 to-transparent">
          {sidebarOpen && (
            <div className="flex items-center gap-2 min-w-0">
              <Clock size={14} className="text-army-olive flex-shrink-0" />
              <span className="text-sm font-semibold truncate">Chat History</span>
              {sortedSessions.length > 0 && (
                <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-army-olive/10 text-army-olive font-medium">
                  {sortedSessions.length}
                </span>
              )}
            </div>
          )}
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className={cn(
              'p-1.5 rounded-lg hover:bg-army-olive/10 text-muted-foreground hover:text-army-olive transition-colors',
              !sidebarOpen && 'mx-auto'
            )}
            title={sidebarOpen ? 'Hide history' : 'Show history'}
            aria-label={sidebarOpen ? 'Hide history' : 'Show history'}
          >
            {sidebarOpen ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}
          </button>
        </div>

        {sidebarOpen && (
          <ScrollArea className="flex-1 custom-scrollbar overflow-x-hidden">
            <ul className="p-2 pr-3 space-y-1.5">
              {sortedSessions.length === 0 ? (
                <li className="px-3 py-10 text-center text-xs text-muted-foreground flex flex-col items-center gap-2">
                  <MessageSquare size={24} className="opacity-40" />
                  <span>No chats yet</span>
                  <span className="text-[10px] opacity-70">
                    Click New Chat to begin
                  </span>
                </li>
              ) : (
                sortedSessions.map((s) => {
                  const active = s.id === slice.currentSessionId;
                  return (
                    <li
                      key={s.id}
                      onClick={() => setCurrentSession(slmType, s.id)}
                      className={cn(
                        'group rounded-xl px-2.5 py-2 cursor-pointer flex items-center gap-2 border transition-all min-w-0 overflow-hidden',
                        active
                          ? 'bg-gradient-to-r from-army-olive/10 to-army-forest/5 border-army-olive/40 shadow-sm'
                          : 'border-transparent hover:bg-muted/50 hover:border-gray-200 dark:hover:border-gray-700'
                      )}
                    >
                      <div
                        className={cn(
                          'flex-shrink-0 w-6 h-6 rounded-lg flex items-center justify-center',
                          active
                            ? 'bg-army-olive text-white'
                            : 'bg-muted text-muted-foreground'
                        )}
                      >
                        <MessageSquare size={12} />
                      </div>
                      <div className="flex-1 min-w-0 overflow-hidden">
                        {editingId === s.id ? (
                          <div className="flex items-center gap-1">
                            <input
                              ref={inputRef}
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              onBlur={() => saveRename(s.id)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') saveRename(s.id);
                                if (e.key === 'Escape') setEditingId(null);
                              }}
                              onClick={(e) => e.stopPropagation()}
                              className="flex-1 min-w-0 bg-background border border-army-olive/40 rounded-lg px-2 py-1 text-sm focus:outline-none focus:ring-1 focus:ring-army-olive"
                            />
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                saveRename(s.id);
                              }}
                              className="flex-shrink-0 p-1 rounded-md hover:bg-green-100 dark:hover:bg-green-900/30 text-green-600"
                            >
                              <Check size={12} />
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                setEditingId(null);
                              }}
                              className="flex-shrink-0 p-1 rounded-md hover:bg-red-100 dark:hover:bg-red-900/30 text-red-600"
                            >
                              <X size={12} />
                            </button>
                          </div>
                        ) : (
                          <>
                            <div
                              className={cn(
                                'text-sm font-medium block break-all line-clamp-1',
                                active && 'text-army-olive'
                              )}
                              title={s.title}
                            >
                              {truncateTitle(s.title)}
                            </div>
                            <div className="text-[10px] text-muted-foreground mt-0.5 truncate">
                              {relativeTime(new Date(s.updatedAt))}
                            </div>
                          </>
                        )}
                      </div>
                      {editingId !== s.id && (
                        <div className="flex-shrink-0 opacity-0 group-hover:opacity-100 flex gap-0.5 transition-opacity ml-1">
                          <button
                            title="Download as PDF"
                            onClick={(e) => handleDownloadPdf(e, s.id)}
                            disabled={downloadingId === s.id}
                            className="p-1 rounded-md hover:bg-army-olive/10 text-muted-foreground hover:text-army-olive disabled:opacity-60 disabled:cursor-wait"
                          >
                            {downloadingId === s.id ? (
                              <Loader2 size={12} className="animate-spin" />
                            ) : (
                              <Download size={12} />
                            )}
                          </button>
                          <button
                            title="Rename"
                            onClick={(e) => startRename(e, s.id, s.title)}
                            className="p-1 rounded-md hover:bg-army-olive/10 text-muted-foreground hover:text-army-olive"
                          >
                            <Pencil size={12} />
                          </button>
                          <button
                            title="Delete"
                            onClick={(e) => {
                              e.stopPropagation();
                              setPendingDelete(s.id);
                            }}
                            className="p-1 rounded-md hover:bg-red-100 dark:hover:bg-red-900/40 text-muted-foreground hover:text-red-600"
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })
              )}
            </ul>
          </ScrollArea>
        )}
      </div>

      <ConfirmDialog
        isOpen={!!pendingDelete}
        onClose={() => setPendingDelete(null)}
        onConfirm={confirmDelete}
        title="Delete chat?"
        description="This will permanently remove the chat history."
        confirmText="Delete"
        variant="danger"
      />
    </>
  );
};

export default SLMHistorySidebar;
