'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState, useRef, useMemo, useCallback } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { motion, AnimatePresence } from 'framer-motion';
import {
    Shield, CheckCircle2, XCircle, Clock, Loader2, ShieldOff,
    ChevronDown, MessageSquare, Send, X, Code, Copy,
} from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import {
    aiaasGetAllRequests, aiaasApproveRequest, aiaasRejectRequest,
    aiaasRevokeAccess, aiaasAdminReply, aiaasAdminGetWidgetCode,
} from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter } from 'next/navigation';

interface ConversationMessage {
    sender: 'user' | 'admin';
    message: string;
    timestamp: string;
}

interface AIaaSRequest {
    id: number;
    requester_user_id: string;
    website_name: string;
    purpose: string;
    status: 'pending' | 'approved' | 'rejected' | 'revoked';
    requested_features: string[] | null;
    approved_features: string[] | null;
    admin_notes: string | null;
    milbot_domain_name: string | null;
    conversation: ConversationMessage[];
    created_at: string;
    updated_at: string;
}

function formatTimestamp(timestamp: string): string {
    try {
        const date = new Date(timestamp.replace(' ', 'T'));
        const now = new Date();
        const diffMs = now.getTime() - date.getTime();
        const diffMins = Math.floor(diffMs / 60000);
        const diffHours = Math.floor(diffMs / 3600000);
        const diffDays = Math.floor(diffMs / 86400000);

        let relativeTime = '';
        if (diffMins < 1) relativeTime = 'Just now';
        else if (diffMins < 60) relativeTime = `${diffMins} ${diffMins === 1 ? 'minute' : 'minutes'} ago`;
        else if (diffHours < 24) relativeTime = `${diffHours} ${diffHours === 1 ? 'hour' : 'hours'} ago`;
        else if (diffDays < 7) relativeTime = `${diffDays} ${diffDays === 1 ? 'day' : 'days'} ago`;

        const day = String(date.getDate()).padStart(2, '0');
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const year = String(date.getFullYear()).slice(-2);
        const formattedDate = `${day}-${month}-${year}`;

        return relativeTime ? `${relativeTime} • ${formattedDate}` : formattedDate;
    } catch {
        return timestamp;
    }
}

/* ── Column filter dropdown ─────────────────────────────────────────────── */
function ColumnFilterDropdown({
    label, options, value, onChange,
}: {
    label: string;
    options: string[];
    value: string;
    onChange: (v: string) => void;
}) {
    const [open, setOpen] = useState(false);
    const ref = useRef<HTMLDivElement>(null);
    const [search, setSearch] = useState('');

    useEffect(() => {
        const handler = (e: MouseEvent) => {
            if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
        };
        document.addEventListener('mousedown', handler);
        return () => document.removeEventListener('mousedown', handler);
    }, []);

    const filtered = options.filter((o) => o.toLowerCase().includes(search.toLowerCase()));

    return (
        <div ref={ref} className="relative inline-flex items-center gap-1">
            <button
                onClick={() => { setOpen(!open); setSearch(''); }}
                className={`flex items-center gap-1 text-left font-semibold text-gray-600 hover:text-army-olive transition-colors ${value ? 'text-army-olive' : ''}`}
            >
                {label}
                {value && (
                    <span className="ml-1 text-[10px] font-normal bg-army-olive/10 text-army-olive px-1.5 py-0.5 rounded-full max-w-[100px] truncate">
                        {value}
                    </span>
                )}
                <ChevronDown size={14} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
            </button>

            {open && (
                <div className="absolute top-full left-0 mt-1 w-56 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden">
                    <div className="p-2 border-b border-gray-100">
                        <input
                            type="text"
                            placeholder="Search..."
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            className="w-full text-xs border border-gray-200 rounded px-2 py-1.5 focus:outline-none focus:border-army-olive"
                            autoFocus
                        />
                    </div>
                    <div className="max-h-48 overflow-y-auto">
                        <button
                            onClick={() => { onChange(''); setOpen(false); }}
                            className={`w-full text-left px-3 py-2 text-xs hover:bg-gray-50 transition-colors ${!value ? 'bg-army-olive/5 text-army-olive font-medium' : 'text-gray-600'}`}
                        >
                            All
                        </button>
                        {filtered.map((opt) => (
                            <button
                                key={opt}
                                onClick={() => { onChange(opt); setOpen(false); }}
                                className={`w-full text-left px-3 py-2 text-xs hover:bg-gray-50 transition-colors truncate ${value === opt ? 'bg-army-olive/5 text-army-olive font-medium' : 'text-gray-700'}`}
                            >
                                {opt}
                            </button>
                        ))}
                        {filtered.length === 0 && (
                            <p className="px-3 py-2 text-xs text-gray-400 italic">No matches</p>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}

/* ── Conversation Thread Modal ──────────────────────────────────────────── */
function ThreadModal({
    request,
    onClose,
    onReplySent,
}: {
    request: AIaaSRequest;
    onClose: () => void;
    onReplySent: () => void;
}) {
    const [replyText, setReplyText] = useState('');
    const [sending, setSending] = useState(false);
    const scrollRef = useRef<HTMLDivElement>(null);
    const router = useRouter();

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, []);

    const sendReply = async () => {
        if (!replyText.trim()) {
            toast({ title: 'Required', description: 'Please type a reply before sending.', variant: 'destructive' });
            return;
        }
        try {
            setSending(true);
            await axios.post(
                aiaasAdminReply(request.id),
                { message: replyText.trim() },
                { withCredentials: true }
            );
            toast({ title: 'Sent', description: 'Reply sent to user.' });
            setReplyText('');
            onReplySent();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setSending(false);
        }
    };

    const conversation = request.conversation || [];

    return (
        /* Backdrop */
        <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
            onClick={onClose}
        >
            {/* Modal panel */}
            <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.95 }}
                transition={{ duration: 0.15 }}
                className="relative bg-white rounded-xl shadow-2xl w-full max-w-lg mx-4 flex flex-col max-h-[80vh]"
                onClick={(e) => e.stopPropagation()}
            >
                {/* Header */}
                <div className="flex items-start justify-between px-5 py-4 border-b border-gray-100">
                    <div>
                        <h2 className="font-bold text-army-forest font-serif text-base">{request.website_name}</h2>
                        <p className="text-xs text-gray-400 mt-0.5">
                            User: <span className="font-mono">{request.requester_user_id}</span>
                            {' · '}
                            <span className={`font-semibold ${request.status === 'approved' ? 'text-green-600' : request.status === 'rejected' ? 'text-red-500' : request.status === 'revoked' ? 'text-gray-500' : 'text-yellow-600'}`}>
                                {request.status}
                            </span>
                        </p>
                    </div>
                    <button
                        onClick={onClose}
                        className="p-1 rounded hover:bg-gray-100 transition-colors text-gray-400 hover:text-gray-700"
                    >
                        <X size={18} />
                    </button>
                </div>

                {/* Thread */}
                <div
                    ref={scrollRef}
                    className="flex-1 overflow-y-auto px-5 py-4 space-y-3 scrollbar-thin scrollbar-thumb-army-olive/30 scrollbar-track-transparent"
                >
                    {/* Original purpose */}
                    <div className="border-l-4 border-blue-400 pl-3">
                        <div className="flex items-center gap-2 mb-0.5">
                            <span className="text-xs font-semibold text-blue-600">User</span>
                            <span className="text-xs text-gray-400">{formatTimestamp(request.created_at)}</span>
                        </div>
                        <p className="text-sm text-gray-700 whitespace-pre-wrap">{request.purpose || '(no purpose specified)'}</p>
                        {request.admin_notes && (
                            <p className="text-xs text-gray-400 mt-1 italic">Note: {request.admin_notes}</p>
                        )}
                    </div>

                    {conversation.length === 0 && (
                        <p className="text-xs text-gray-400 text-center py-2">No comments yet. Be the first to reply.</p>
                    )}

                    {conversation.map((msg, idx) => (
                        <div
                            key={`${idx}-${msg.timestamp}`}
                            className={`border-l-4 pl-3 ${msg.sender === 'admin' ? 'border-green-400' : 'border-blue-400'}`}
                        >
                            <div className="flex items-center gap-2 mb-0.5">
                                <span className={`text-xs font-semibold ${msg.sender === 'admin' ? 'text-green-600' : 'text-blue-600'}`}>
                                    {msg.sender === 'admin' ? 'Admin' : 'User'}
                                </span>
                                <span className="text-xs text-gray-400">{formatTimestamp(msg.timestamp)}</span>
                            </div>
                            <p className="text-sm text-gray-700 whitespace-pre-wrap">{msg.message}</p>
                        </div>
                    ))}
                </div>

                {/* Reply box */}
                <div className="border-t border-gray-100 px-5 py-4 space-y-2">
                    <textarea
                        value={replyText}
                        onChange={(e) => setReplyText(e.target.value)}
                        onKeyDown={(e) => {
                            if (e.key === 'Enter' && !e.shiftKey) {
                                e.preventDefault();
                                sendReply();
                            }
                        }}
                        placeholder="Type a reply… (Enter to send, Shift+Enter for new line)"
                        rows={3}
                        className="w-full rounded-md bg-gray-50 border border-gray-200 px-3 py-2 text-sm focus:border-army-olive focus:outline-none resize-none"
                        autoFocus
                    />
                    <div className="flex justify-end">
                        <Button
                            size="sm"
                            disabled={sending}
                            onClick={sendReply}
                            className="bg-army-olive text-white hover:bg-army-forest"
                        >
                            {sending ? <Loader2 className="animate-spin mr-1.5" size={14} /> : <Send size={14} className="mr-1.5" />}
                            Send Reply
                        </Button>
                    </div>
                </div>
            </motion.div>
        </div>
    );
}


/* ── Widget Code Modal ──────────────────────────────────────────────────── */
function WidgetCodeModal({
    request,
    onClose,
}: {
    request: AIaaSRequest;
    onClose: () => void;
}) {
    const [widgetCode, setWidgetCode] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);
    const router = useRouter();

    useEffect(() => {
        let cancelled = false;
        (async () => {
            try {
                setLoading(true);
                const res = await axios.get(aiaasAdminGetWidgetCode(request.id), { withCredentials: true });
                if (!cancelled) setWidgetCode(res.data.widget_code);
            } catch (error) {
                if (!cancelled) sessionLoggedOut(error, toast, router);
            } finally {
                if (!cancelled) setLoading(false);
            }
        })();
        return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [request.id]);

    const handleCopy = () => {
        if (widgetCode) {
            navigator.clipboard.writeText(widgetCode);
            toast({ title: 'Copied!', description: 'Widget code copied to clipboard.' });
        }
    };

    return (
        <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
            onClick={onClose}
        >
            <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.95 }}
                transition={{ duration: 0.15 }}
                className="relative bg-white rounded-xl shadow-2xl w-full max-w-2xl mx-4 flex flex-col max-h-[80vh]"
                onClick={(e) => e.stopPropagation()}
            >
                {/* Header */}
                <div className="flex items-start justify-between px-5 py-4 border-b border-gray-100">
                    <div>
                        <h2 className="font-bold text-army-forest font-serif text-base flex items-center gap-2">
                            <Code size={16} /> Widget Code
                        </h2>
                        <p className="text-xs text-gray-400 mt-0.5">
                            {request.website_name} · <span className="font-mono">{request.requester_user_id}</span>
                        </p>
                    </div>
                    <button
                        onClick={onClose}
                        className="p-1 rounded hover:bg-gray-100 transition-colors text-gray-400 hover:text-gray-700"
                    >
                        <X size={18} />
                    </button>
                </div>

                {/* Body */}
                <div className="flex-1 min-h-0 overflow-y-auto px-5 py-4">
                    {loading ? (
                        <div className="flex justify-center py-10">
                            <Loader2 className="animate-spin text-army-olive" size={28} />
                        </div>
                    ) : widgetCode ? (
                        <>
                            <p className="text-xs text-gray-500 mb-3">
                                Paste this snippet before <code className="bg-gray-100 px-1 rounded">&lt;/body&gt;</code> in the requester&apos;s website HTML.
                            </p>
                            <pre className="bg-gray-900 text-green-400 p-4 rounded-lg text-xs overflow-y-auto max-h-[340px] font-mono whitespace-pre-wrap break-all">
                                {widgetCode}
                            </pre>
                        </>
                    ) : (
                        <p className="text-sm text-gray-500 text-center py-8">Widget code unavailable.</p>
                    )}
                </div>

                {/* Footer */}
                <div className="flex justify-end gap-2 px-5 py-3 border-t border-gray-100">
                    <Button
                        size="sm"
                        variant="outline"
                        onClick={onClose}
                        className="text-xs"
                    >
                        Hide
                    </Button>
                    <Button
                        size="sm"
                        disabled={!widgetCode || loading}
                        onClick={handleCopy}
                        className="bg-army-olive text-white hover:bg-army-forest text-xs"
                    >
                        <Copy size={13} className="mr-1.5" /> Copy Code
                    </Button>
                </div>
            </motion.div>
        </div>
    );
}


/* ── Main page ──────────────────────────────────────────────────────────── */
export default function AIaaSAdmin() {
    const [requests, setRequests] = useState<AIaaSRequest[]>([]);
    const [loading, setLoading] = useState(true);
    const [approving, setApproving] = useState<number | null>(null);
    const [rejecting, setRejecting] = useState<number | null>(null);
    const [revokingId, setRevokingId] = useState<number | null>(null);
    const router = useRouter();

    // Column filters
    const [filterUser, setFilterUser] = useState('');
    const [filterWebsite, setFilterWebsite] = useState('');
    const [filterFeature, setFilterFeature] = useState('');
    const [filterStatus, setFilterStatus] = useState('');

    // Thread modal
    const [threadModal, setThreadModal] = useState<AIaaSRequest | null>(null);

    // Widget code modal
    const [widgetCodeModal, setWidgetCodeModal] = useState<AIaaSRequest | null>(null);

    const fetchRequests = useCallback(async () => {
        try {
            setLoading(true);
            const res = await axios.get(aiaasGetAllRequests, { withCredentials: true });
            setRequests(res.data);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoading(false);
        }
    }, [router]);

    useEffect(() => {
        fetchRequests();
    }, [fetchRequests]);

    const handleApprove = async (requestId: number) => {
        const req = requests.find(r => r.id === requestId);
        const features = req?.requested_features || ['chatbot', 'analysis'];
        try {
            setApproving(requestId);
            await axios.patch(
                aiaasApproveRequest(requestId),
                { approved_features: features, admin_notes: null },
                { withCredentials: true }
            );
            fetchRequests();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setApproving(null);
        }
    };

    const handleReject = async (requestId: number) => {
        try {
            setRejecting(requestId);
            await axios.patch(
                aiaasRejectRequest(requestId),
                { admin_notes: null },
                { withCredentials: true }
            );
            fetchRequests();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setRejecting(null);
        }
    };

    const handleRevoke = async (requestId: number) => {
        try {
            setRevokingId(requestId);
            await axios.patch(aiaasRevokeAccess(requestId), {}, { withCredentials: true });
            fetchRequests();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setRevokingId(null);
        }
    };

    const handleReplySent = useCallback(async () => {
        try {
            const res = await axios.get(aiaasGetAllRequests, { withCredentials: true });
            const refreshed: AIaaSRequest[] = res.data;
            setRequests(refreshed);
            // Sync modal with fresh data
            setThreadModal(prev => {
                if (!prev) return null;
                return refreshed.find(r => r.id === prev.id) ?? prev;
            });
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        }
    }, [router]);

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        pending: { color: 'bg-yellow-100 text-yellow-800 border-yellow-200', icon: Clock },
        approved: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        rejected: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        revoked: { color: 'bg-gray-100 text-gray-800 border-gray-200', icon: ShieldOff },
    };

    const userOptions = useMemo(() => [...new Set(requests.map(r => r.requester_user_id))].sort(), [requests]);
    const websiteOptions = useMemo(() => [...new Set(requests.map(r => r.website_name))].sort(), [requests]);
    const featureOptions = useMemo(() => {
        const all = new Set<string>();
        requests.forEach(r => (r.requested_features || []).forEach(f => all.add(f)));
        return [...all].sort();
    }, [requests]);
    const statusOptions = useMemo(() => [...new Set(requests.map(r => r.status))].sort(), [requests]);

    const filteredRequests = useMemo(() => {
        return requests.filter((r) => {
            if (filterUser && r.requester_user_id !== filterUser) return false;
            if (filterWebsite && r.website_name !== filterWebsite) return false;
            if (filterFeature && !(r.requested_features || []).includes(filterFeature)) return false;
            if (filterStatus && r.status !== filterStatus) return false;
            return true;
        });
    }, [requests, filterUser, filterWebsite, filterFeature, filterStatus]);

    const hasActiveFilters = filterUser || filterWebsite || filterFeature || filterStatus;

    return (
        <DashboardLayout title="AIaaS Admin">
            <div className="flex flex-col h-[calc(100vh-7rem)] overflow-hidden space-y-3">
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="flex-1 min-h-0 flex flex-col">
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm flex flex-col flex-1 min-h-0">
                        <CardHeader className="flex-shrink-0">
                            <div className="flex items-center justify-between">
                                <CardTitle className="text-xl text-army-forest font-serif flex items-center gap-2">
                                    <Shield size={20} /> AIaaS Requests
                                </CardTitle>
                                {hasActiveFilters && (
                                    <button
                                        onClick={() => { setFilterUser(''); setFilterWebsite(''); setFilterFeature(''); setFilterStatus(''); }}
                                        className="text-xs text-red-500 hover:text-red-700 transition-colors font-medium"
                                    >
                                        Clear all filters
                                    </button>
                                )}
                            </div>
                        </CardHeader>
                        <CardContent className="flex-1 min-h-0 flex flex-col">
                            {loading ? (
                                <div className="flex justify-center py-8">
                                    <Loader2 className="animate-spin text-army-olive" size={32} />
                                </div>
                            ) : requests.length === 0 ? (
                                <p className="text-gray-500 text-center py-8">No requests found.</p>
                            ) : (
                                <div className="flex-1 min-h-0 overflow-y-auto">
                                    <table className="w-full text-sm">
                                        <thead className="sticky top-0 bg-white z-10">
                                            <tr className="border-b border-gray-200 text-left">
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown label="User" options={userOptions} value={filterUser} onChange={setFilterUser} />
                                                </th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown label="Website/App" options={websiteOptions} value={filterWebsite} onChange={setFilterWebsite} />
                                                </th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown label="Feature" options={featureOptions} value={filterFeature} onChange={setFilterFeature} />
                                                </th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Purpose</th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown label="Status" options={statusOptions} value={filterStatus} onChange={setFilterStatus} />
                                                </th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Thread</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Widget</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Action</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <AnimatePresence>
                                                {filteredRequests.map((req, idx) => {
                                                    const config = statusConfig[req.status] || statusConfig.pending;
                                                    const StatusIcon = config.icon;
                                                    const convCount = (req.conversation || []).length;
                                                    return (
                                                        <motion.tr
                                                            key={req.id}
                                                            initial={{ opacity: 0, y: 5 }}
                                                            animate={{ opacity: 1, y: 0 }}
                                                            transition={{ delay: idx * 0.03 }}
                                                            className="border-b border-gray-100 hover:bg-gray-50 transition-colors"
                                                        >
                                                            <td className="py-3 px-2">
                                                                <span className="font-mono text-xs">{req.requester_user_id}</span>
                                                            </td>
                                                            <td className="py-3 px-2 font-medium">{req.website_name}</td>
                                                            <td className="py-3 px-2">
                                                                <div className="flex gap-1 flex-wrap">
                                                                    {(req.requested_features || []).map((f) => (
                                                                        <Badge key={f} className="bg-blue-50 text-blue-700 border-blue-200 text-xs border">
                                                                            {f === 'chatbot' ? 'Chatbot' : 'Analysis'}
                                                                        </Badge>
                                                                    ))}
                                                                </div>
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                {req.purpose ? (
                                                                    <span className="text-xs text-gray-600 truncate block max-w-[200px] cursor-default" title={req.purpose}>
                                                                        {req.purpose}
                                                                    </span>
                                                                ) : (
                                                                    <span className="text-gray-400 italic">—</span>
                                                                )}
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                <Badge className={`${config.color} border text-xs`}>
                                                                    <StatusIcon size={12} className="mr-1" />
                                                                    {req.status}
                                                                </Badge>
                                                            </td>
                                                            {/* Thread button */}
                                                            <td className="py-3 px-2">
                                                                <button
                                                                    onClick={() => setThreadModal(req)}
                                                                    className="flex items-center gap-1 text-xs text-army-olive hover:text-army-forest font-medium transition-colors"
                                                                >
                                                                    <MessageSquare size={14} />
                                                                    {convCount > 0 ? (
                                                                        <span className="bg-army-olive/10 text-army-olive px-1.5 py-0.5 rounded-full text-[10px] font-semibold">
                                                                            {convCount}
                                                                        </span>
                                                                    ) : (
                                                                        <span className="text-gray-400">Reply</span>
                                                                    )}
                                                                </button>
                                                            </td>
                                                            {/* Widget code button — only for approved chatbot requests */}
                                                            <td className="py-3 px-2">
                                                                {req.status === 'approved' && req.approved_features?.includes('chatbot') ? (
                                                                    <button
                                                                        onClick={() => setWidgetCodeModal(req)}
                                                                        className="flex items-center gap-1 text-xs text-army-olive hover:text-army-forest font-medium transition-colors"
                                                                    >
                                                                        <Code size={14} />
                                                                        <span>View</span>
                                                                    </button>
                                                                ) : (
                                                                    <span className="text-gray-300 text-xs">—</span>
                                                                )}
                                                            </td>
                                                            {/* Action buttons */}
                                                            <td className="py-3 px-2">
                                                                {req.status === 'pending' && (
                                                                    <div className="flex gap-2">
                                                                        <Button
                                                                            size="sm"
                                                                            onClick={() => handleApprove(req.id)}
                                                                            disabled={approving === req.id}
                                                                            className="bg-green-600 text-white hover:bg-green-700 text-xs"
                                                                        >
                                                                            {approving === req.id ? <Loader2 className="animate-spin" size={12} /> : <CheckCircle2 size={12} className="mr-1" />}
                                                                            Approve
                                                                        </Button>
                                                                        <Button
                                                                            size="sm"
                                                                            onClick={() => handleReject(req.id)}
                                                                            disabled={rejecting === req.id}
                                                                            className="bg-red-600 text-white hover:bg-red-700 text-xs"
                                                                        >
                                                                            {rejecting === req.id ? <Loader2 className="animate-spin" size={12} /> : <XCircle size={12} className="mr-1" />}
                                                                            Reject
                                                                        </Button>
                                                                    </div>
                                                                )}
                                                                {req.status === 'approved' && (
                                                                    <Button
                                                                        size="sm"
                                                                        onClick={() => handleRevoke(req.id)}
                                                                        disabled={revokingId === req.id}
                                                                        className="bg-red-600 text-white hover:bg-red-700 text-xs"
                                                                    >
                                                                        {revokingId === req.id ? (
                                                                            <Loader2 className="animate-spin" size={12} />
                                                                        ) : (
                                                                            <><ShieldOff size={12} className="mr-1" /> Revoke</>
                                                                        )}
                                                                    </Button>
                                                                )}
                                                            </td>
                                                        </motion.tr>
                                                    );
                                                })}
                                            </AnimatePresence>
                                            {filteredRequests.length === 0 && !loading && (
                                                <tr>
                                                    <td colSpan={8} className="text-center py-8 text-gray-400 text-sm">
                                                        No requests match the current filters.
                                                    </td>
                                                </tr>
                                            )}
                                        </tbody>
                                    </table>
                                </div>
                            )}
                        </CardContent>
                    </Card>
                </motion.div>
            </div>

            {/* Thread modal */}
            <AnimatePresence>
                {threadModal && (
                    <ThreadModal
                        request={threadModal}
                        onClose={() => setThreadModal(null)}
                        onReplySent={handleReplySent}
                    />
                )}
            </AnimatePresence>

            {/* Widget code modal */}
            <AnimatePresence>
                {widgetCodeModal && (
                    <WidgetCodeModal
                        request={widgetCodeModal}
                        onClose={() => setWidgetCodeModal(null)}
                    />
                )}
            </AnimatePresence>
        </DashboardLayout>
    );
}
