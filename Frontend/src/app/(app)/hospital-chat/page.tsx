'use client';

import { useEffect, useRef, useState } from 'react';
import HospitalChatInterface from '@/Components/UI/HospitalChatInterface';
import HospitalChatSidebar from '@/Components/UI/HospitalChatSidebar';
import { HospitalChatMessage, HospitalChatSession, useHospitalChatStore } from '@/lib/stores/HospitalchatStore';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import axios, { AxiosError } from 'axios';
import { HOSPITAL_CHAT_SESSION,HOSPITAL_CHAT_HISTORY} from '@/lib/constants';

import { sessionLoggedOut } from '@/lib/utils';
import { toast } from '@/Hooks/useToast';
import { useRouter } from 'next/navigation';
import { ShieldAlert } from 'lucide-react';

const parsePossiblyNaiveUtc = (value: string): Date => {
    const hasTimezone = /([zZ]|[+-]\d{2}:\d{2})$/.test(value);
    return new Date(hasTimezone ? value : `${value}Z`);
};

const ChatPage = () => {
    const {
        setChatId,
        clearCurrentSession,
        createNewSession,
        setSidebarOpen,
        setChatSessions,
        setCurrentSession,
    } = useHospitalChatStore();

    useEffect(
        () => setSidebarOpen(true),
        // eslint-disable-next-line react-hooks/exhaustive-deps
        []
    );

    const router = useRouter();
    const [isChatStarted, setIsChatStarted] = useState(false);
    const [hasAccess, setHasAccess] = useState<boolean | null>(null);
    const isInitialAutoStart = useRef(true);
    // Set to true before the async login-create so loadHistory doesn't override it
    const sessionCreatedByLogin = useRef(false);

    useEffect(() => {
        const checkAccess = async () => {
            try {
                const response = await axios.get('/api/hospital/chat/access', { withCredentials: true });
                setHasAccess(response.data.has_access);
            } catch (error) {
                setHasAccess(false);
            }
        };
        checkAccess();
    }, []);

    useEffect(() => {
        if (hasAccess !== true) return;
        if (!isInitialAutoStart.current) return;
        isInitialAutoStart.current = false;
        (async () => {
            try {
                const entrySource = sessionStorage.getItem('entrySource');
                const isNewLogin = sessionStorage.getItem('newLogin_chat') === 'true';
                if (entrySource === 'login' || entrySource === 'sessionLoggedOut' || isNewLogin) {
                    sessionStorage.removeItem('entrySource');
                    sessionStorage.removeItem('newLogin_chat');
                    sessionCreatedByLogin.current = true; // flag before async so loadHistory sees it
                    try {
                        const response = await axios.post(HOSPITAL_CHAT_SESSION, null, { withCredentials: true });
                        const chat_id = response.data.chat_id;
                        setChatId(chat_id);
                        clearCurrentSession();
                        createNewSession(chat_id);
                        setIsChatStarted(true);
                    } catch (error: unknown) {
                        sessionCreatedByLogin.current = false;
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
                }
            } catch { }
        })();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [hasAccess]);

    useEffect(() => {
        if (hasAccess !== true) return;
        const loadHistory = async () => {
            try {
                const response = await axios.get(HOSPITAL_CHAT_HISTORY, { withCredentials: true });
                const data = response.data as {
                    user_id: string;
                    chats: Array<{
                        chat_id: string;
                        created_at: string;
                        updated_at?: string | null;
                        name?: string | null;
                        messages: Array<{
                            role: 'user' | 'assistant';
                            content: string;
                            sql_query?: string | null;
                            query_result?: unknown | null;
                        }>;
                    }>;
                };

                const sessions: HospitalChatSession[] = data.chats.map((c) => {
                    const created = parsePossiblyNaiveUtc(c.created_at);
                    const updated = c.updated_at ? parsePossiblyNaiveUtc(c.updated_at) : created;
                    const messages: HospitalChatMessage[] = (c.messages || []).map((m, idx) => ({
                        id: `${c.chat_id}-${idx}`,
                        role: m.role,
                        content: String(m.content || ''),
                        timestamp: new Date(created.getTime() + idx * 1000),
                        loading: false,
                        sqlQuery: m.sql_query,
                        queryResult: m.query_result,
                    }));

                    const title = c.name
                        ? c.name
                        : (() => {
                            const titleBase = messages.find((m) => m.role === 'user')?.content || 'New Chat';
                            return String(titleBase).slice(0, 50) + (String(titleBase).length > 50 ? '...' : '');
                        })();

                    return {
                        id: c.chat_id,
                        title,
                        messages,
                        createdAt: created,
                        updatedAt: updated,
                    };
                });

                const nonEmptySessions = sessions.filter((s) => s.messages.length > 0 || s.id === useHospitalChatStore.getState().currentSessionId);
                setChatSessions(nonEmptySessions);

                // Login already created a fresh session — just load history into sidebar, don't switch
                if (sessionCreatedByLogin.current) return;

                const runningSessionId = useHospitalChatStore.getState().currentSessionId;
                const hasRunningSession = Boolean(runningSessionId);

                // No running session (even if history exists) — auto-create a blank session
                if (!hasRunningSession) {
                    try {
                        const res = await axios.post(HOSPITAL_CHAT_SESSION, null, { withCredentials: true });
                        const chat_id = res.data.chat_id;
                        setChatId(chat_id);
                        clearCurrentSession();
                        createNewSession(chat_id);
                        setIsChatStarted(true);
                    } catch (err: unknown) {
                        if (err instanceof AxiosError && err.response?.status === 401) {
                            sessionLoggedOut(err, toast, router);
                        }
                    }
                    return;
                }

                // Revisit within the same running session — restore the most recent session
                const recent = [...nonEmptySessions]
                    .sort((a, b) => b.updatedAt.getTime() - a.updatedAt.getTime())[0];
                if (recent) setCurrentSession(recent.id);
            } catch (error: unknown) {
                if (error instanceof AxiosError && error.response?.status === 401) {
                    sessionLoggedOut(error, toast, router);
                } else {
                    toast({
                        title: 'Failed to fetch chat history',
                        description: error instanceof Error ? error.message : 'An unknown error occurred',
                        variant: 'destructive',
                    });
                }
            }
        };
        if (hasAccess === true) {
            loadHistory();
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [hasAccess]);

    const handleNewChat = () => {
        setIsChatStarted(true);
    };

    if (hasAccess === null) {
        return (
            <DashboardLayout title="AI CHAT" description="Chat with your models">
                <div className="flex items-center justify-center h-[84dvh]">
                    <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                </div>
            </DashboardLayout>
        );
    }

    if (hasAccess === false) {
        return (
            <DashboardLayout title="AI CHAT" description="Chat with your models">
                <div className="flex flex-col items-center justify-center h-[84dvh] text-center p-8">
                    <div className="bg-red-500/10 p-6 rounded-full mb-6 border border-red-500/20">
                        <ShieldAlert className="w-16 h-16 text-red-500" />
                    </div>
                    <h2 className="text-3xl font-bold text-foreground mb-4">Access Denied</h2>
                    <p className="text-muted-foreground text-lg max-w-md">
                        You do not have permission to access the Hospital Chat module. 
                        Please contact the Hospital Admin to request access.
                    </p>
                </div>
            </DashboardLayout>
        );
    }

    return (
        <DashboardLayout title="AI CHAT" description="Chat with your models">
            <div className="flex h-[84dvh] max-h-[84dvh] gap-3 overflow-hidden">
                <div className="flex min-w-0 flex-1 flex-col">
                    <HospitalChatInterface isChatStarted={isChatStarted} className="flex-1" />
                </div>
                <div className="h-full flex-shrink-0">
                    <HospitalChatSidebar setIsChatStarted={setIsChatStarted} />
                </div>
            </div>
        </DashboardLayout>
    );
};
export default ChatPage;
