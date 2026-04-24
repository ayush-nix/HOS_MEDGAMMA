'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Label } from '@/Components/UI/Label';
import { motion, AnimatePresence } from 'framer-motion';
import {
    Bot, Clock, CheckCircle2, XCircle, Send, Loader2, ShieldOff,
    ServerCog, MessageSquare, ChevronDown, ChevronUp,
    Divide,
} from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { aiaasSubmitRequest, aiaasGetMyRequests, aiaasAddComment } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter } from 'next/navigation';
import { Span } from 'next/dist/trace';

interface ConversationMessage {
    sender: 'user' | 'admin';
    message: string;
    timestamp: string;
}

interface AIaaSRequest {
    id: number;
    website_name: string;
    purpose: string;
    status: 'pending' | 'approved' | 'rejected' | 'revoked';
    approved_features: string[] | null;
    admin_notes: string | null;
    milbot_domain_name: string | null;
    widget_token: string | null;
    conversation: ConversationMessage[];
    created_at: string;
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

export default function RequestAIaaS() {
    const [requests, setRequests] = useState<AIaaSRequest[]>([]);
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [websiteName, setWebsiteName] = useState('');
    const [purpose, setPurpose] = useState('');
    const [selectedFeatures, setSelectedFeatures] = useState<string[]>([]);

    // Conversation expand/reply state
    const [expandedCards, setExpandedCards] = useState<Set<number>>(new Set());
    const [replyingTo, setReplyingTo] = useState<{ id: number; message: string } | null>(null);
    const [sendingComment, setSendingComment] = useState(false);
    const textareaRefs = useRef<Record<number, HTMLTextAreaElement | null>>({});
    const scrollRefs = useRef<Record<number, HTMLDivElement | null>>({});

    const router = useRouter();

    const fetchRequests = async () => {
        try {
            setLoading(true);
            const res = await axios.get(aiaasGetMyRequests, { withCredentials: true });
            setRequests(res.data);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchRequests();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!websiteName.trim()) {
            toast({ title: 'Error', description: 'Website name is required', variant: 'destructive' });
            return;
        }
        if (selectedFeatures.length === 0) {
            toast({ title: 'Required', description: 'Please select at least one feature.', variant: 'destructive' });
            return;
        }

        try {
            setSubmitting(true);
            await axios.post(
                aiaasSubmitRequest,
                { website_name: websiteName.trim(), purpose: purpose.trim(), requested_features: selectedFeatures },
                { withCredentials: true }
            );
            toast({ title: 'Success', description: 'AIaaS request submitted successfully' });
            setWebsiteName('');
            setPurpose('');
            setSelectedFeatures([]);
            fetchRequests();
        } catch (error) {
            if (axios.isAxiosError(error) && error.response?.status === 409) {
                toast({ title: 'Name Taken', description: error.response.data?.detail || 'This name is already in use. Please choose a different name.', variant: 'destructive' });
            } else {
                sessionLoggedOut(error, toast, router);
            }
        } finally {
            setSubmitting(false);
        }
    };

    const toggleCard = (id: number) => {
        const next = new Set(expandedCards);
        const wasExpanded = next.has(id);

        if (wasExpanded) {
            next.delete(id);
            if (replyingTo?.id === id) setReplyingTo(null);
        } else {
            next.clear();
            next.add(id);
        }
        setExpandedCards(next);

        if (!wasExpanded) {
            setTimeout(() => {
                textareaRefs.current[id]?.focus();
                const scroll = scrollRefs.current[id];
                if (scroll) scroll.scrollTop = scroll.scrollHeight;
            }, 120);
        }
    };

    const handleMessageChange = (id: number, message: string) => {
        setReplyingTo({ id, message });
    };

    const submitComment = async (id: number) => {
        const msg = replyingTo?.id === id ? replyingTo.message.trim() : '';
        if (!msg) {
            toast({ title: 'Required', description: 'Please type a message before sending.', variant: 'destructive' });
            return;
        }
        try {
            setSendingComment(true);
            await axios.post(aiaasAddComment(id), { message: msg }, { withCredentials: true });
            toast({ title: 'Sent', description: 'Your comment has been added.' });
            setReplyingTo(null);
            fetchRequests();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setSendingComment(false);
        }
    };

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        pending: { color: 'bg-yellow-100 text-yellow-800 border-yellow-200', icon: Clock },
        approved: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        rejected: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        revoked: { color: 'bg-gray-100 text-gray-800 border-gray-200', icon: ShieldOff },
    };

    const approvedRequests = requests.filter((r) => r.status === 'approved');
    const hasChatbotApproved = approvedRequests.some((r) => r.approved_features?.includes('chatbot'));

    return (
        <DashboardLayout title="Request AIaaS">
            <div className="flex gap-6 h-[calc(100vh-7rem)] overflow-hidden">
                {/* Left Column */}
                <div className="w-[480px] min-w-[480px] flex-shrink-0 space-y-4">
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
                        <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                            <CardHeader className="pb-2">
                                <CardTitle className="text-lg text-army-forest font-serif flex items-center gap-2">
                                    <Send size={18} /> Request AI as a Service
                                </CardTitle>
                            </CardHeader>
                            <CardContent>
                                <form onSubmit={handleSubmit} className="space-y-3">
                                    <div className="space-y-1">
                                        <Label htmlFor="website" className="text-army-forest font-semibold text-sm">
                                            Website / Portal Name *
                                        </Label>
                                        <Input
                                            id="website"
                                            value={websiteName}
                                            onChange={(e) => setWebsiteName(e.target.value)}
                                            placeholder="e.g. Supply Chain Portal"
                                            className="border-gray-300 focus:border-army-olive h-9"
                                            required
                                        />
                                    </div>

                                    <div className="space-y-1">
                                        <Label htmlFor="purpose" className="text-army-forest font-semibold text-sm">
                                            Purpose
                                        </Label>
                                        <textarea
                                            id="purpose"
                                            value={purpose}
                                            onChange={(e) => setPurpose(e.target.value)}
                                            placeholder="Describe why you need AI services..."
                                            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm focus:border-army-olive focus:outline-none min-h-[60px] resize-none"
                                        />
                                    </div>

                                    <div className="space-y-1">
                                        <Label className="text-army-forest font-semibold text-sm">
                                            Requested Feature *
                                        </Label>
                                        <p className="text-xs text-gray-400">You can request only one service at a time.</p>
                                        <div className="flex gap-3">
                                            {[{ key: 'chatbot', label: 'Chatbot', icon: Bot, desc: 'AI chatbot widget', disabled: false },
                                            { key: 'request_service', label: 'Request Service', icon: ServerCog, desc: 'Coming Soon...', disabled: true }].map(feat => {
                                                const isSelected = selectedFeatures.includes(feat.key);
                                                const FeatureIcon = feat.icon;
                                                return (
                                                    <button
                                                        key={feat.key}
                                                        type="button"
                                                        disabled={feat.disabled}
                                                        onClick={() => !feat.disabled && setSelectedFeatures(
                                                            isSelected ? [] : [feat.key]
                                                        )}
                                                        className={`flex-1 flex items-center gap-2 p-3 rounded-lg border-2 transition-all text-left ${feat.disabled
                                                            ? 'border-gray-200 bg-gray-50 opacity-60 cursor-not-allowed'
                                                            : isSelected
                                                                ? 'border-army-olive bg-army-olive/10 shadow-sm'
                                                                : 'border-gray-200 hover:border-army-olive/40 hover:bg-gray-50'
                                                            }`}
                                                    >
                                                        <div className={`p-1.5 rounded-full ${feat.disabled ? 'bg-gray-200 text-gray-400' : isSelected ? 'bg-army-olive text-white' : 'bg-gray-100 text-gray-500'}`}>
                                                            <FeatureIcon size={16} />
                                                        </div>
                                                        <div className="min-w-0">
                                                            <p className={`font-semibold text-sm ${feat.disabled ? 'text-gray-400' : isSelected ? 'text-army-forest' : 'text-gray-700'}`}>{feat.label}</p>
                                                            <p className={`text-xs truncate ${feat.disabled ? 'text-gray-400 italic' : 'text-gray-400'}`}>{feat.desc}</p>
                                                        </div>
                                                        {isSelected && !feat.disabled && <CheckCircle2 size={14} className="ml-auto flex-shrink-0 text-army-olive" />}
                                                    </button>
                                                );
                                            })}
                                        </div>
                                    </div>

                                    <Button type="submit" disabled={submitting} className="army-gradient-primary text-white font-bold w-full">
                                        {submitting ? <Loader2 className="animate-spin mr-2" size={16} /> : <Send size={16} className="mr-2" />}
                                        Submit Request
                                    </Button>
                                </form>
                            </CardContent>
                        </Card>
                    </motion.div>

                    {hasChatbotApproved && (
                        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15, duration: 0.5 }}>
                            <Card className="bg-white/95 border border-green-200 shadow-lg backdrop-blur-sm">
                                <CardHeader className="pb-2">
                                    <CardTitle className="text-base text-army-forest font-serif flex items-center gap-2">
                                        <CheckCircle2 size={16} className="text-green-600" /> Approved Services
                                    </CardTitle>
                                </CardHeader>
                                <CardContent className="pt-0">
                                    <div className="flex flex-wrap gap-2">
                                        <Button
                                            size="sm"
                                            onClick={() => router.push('/subadmin-panel')}
                                            className="bg-army-olive text-white hover:bg-army-forest"
                                        >
                                            <Bot size={14} className="mr-1.5" /> Manage Chatbot
                                        </Button>
                                    </div>
                                </CardContent>
                            </Card>
                        </motion.div>
                    )}
                </div>

                {/* Right Column — My Requests */}
                <motion.div
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.3, duration: 0.5 }}
                    className="flex-1 min-w-0 flex flex-col"
                >
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm flex flex-col h-full">
                        <CardHeader className="flex-shrink-0 pb-2">
                            <CardTitle className="text-lg text-army-forest font-serif">My Requests</CardTitle>
                        </CardHeader>
                        <CardContent className="flex-1 overflow-y-auto">
                            {loading ? (
                                <div className="flex justify-center py-8">
                                    <Loader2 className="animate-spin text-army-olive" size={32} />
                                </div>
                            ) : requests.length === 0 ? (
                                <p className="text-gray-500 text-center py-8">No requests yet.</p>
                            ) : (
                                <div className="space-y-3">
                                    <AnimatePresence>
                                        {requests.map((req, idx) => {
                                            const config = statusConfig[req.status] || statusConfig.pending;
                                            const StatusIcon = config.icon;
                                            const isExpanded = expandedCards.has(req.id);
                                            const isReplying = replyingTo?.id === req.id;
                                            const conversation = req.conversation || [];

                                            return (
                                                <motion.div
                                                    key={req.id}
                                                    initial={{ opacity: 0, x: -20 }}
                                                    animate={{ opacity: 1, x: 0 }}
                                                    transition={{ delay: idx * 0.05 }}
                                                    className="border border-gray-200 rounded-lg hover:shadow-md transition-shadow"
                                                >
                                                    {/* Card header row — click to expand */}
                                                    <div
                                                        className="flex items-start justify-between p-4 cursor-pointer"
                                                        onClick={() => toggleCard(req.id)}
                                                    >
                                                        <div className="flex-1 min-w-0">
                                                            <div className="flex items-center gap-2 flex-wrap">
                                                                <h3 className="font-semibold text-army-forest">{req.website_name}</h3>
                                                                <Badge className={`${config.color} border text-xs`}>
                                                                    <StatusIcon size={12} className="mr-1" />
                                                                    {req.status}
                                                                </Badge>
                                                                {conversation.length > 0 && (
                                                                    <span className="flex items-center gap-1 text-xs text-gray-400">
                                                                        <MessageSquare size={12} />
                                                                        {conversation.length}
                                                                    </span>
                                                                )}
                                                            </div>
                                                            {req.purpose && <p className="text-sm text-gray-500 mt-1 whitespace-pre-wrap">{req.purpose}</p>}
                                                            {req.admin_notes && (
                                                                <p className="text-xs text-gray-400 mt-1 italic">Admin note: {req.admin_notes}</p>
                                                            )}
                                                            <p className="text-xs text-gray-400 mt-1">
                                                                Submitted: {new Date(req.created_at).toLocaleDateString()}
                                                            </p>
                                                            {req.status === 'approved' && req.approved_features && req.approved_features.length > 0 && (
                                                                <div className="flex gap-1.5 mt-2">
                                                                    <span className="text-xs text-gray-500">Approved:</span>
                                                                    {req.approved_features.map((f) => (
                                                                        <Badge key={f} className="bg-green-50 text-green-700 border-green-200 text-xs border">
                                                                            {f === 'chatbot' ? 'Chatbot' : 'Analysis Report'}
                                                                        </Badge>
                                                                    ))}
                                                                </div>
                                                            )}
                                                        </div>
                                                        <div className="ml-2flex-shrink-0 text-gray-400">
                                                            {isExpanded ? <ChevronUp size={16} /> : (<span className="text-xs text-gray-600 flex gap-2">Open Chat<ChevronDown size={16} /></span> )}
                                                        </div>
                                                    </div>

                                                    {/* Expanded conversation thread */}
                                                    {isExpanded && (
                                                        <div className="border-t border-gray-100 px-4 pb-4">
                                                            <div
                                                                ref={(el) => { scrollRefs.current[req.id] = el; }}
                                                                className="space-y-3 max-h-[320px] overflow-y-auto pr-1 scrollbar-thin scrollbar-thumb-army-olive/40 scrollbar-track-transparent pt-3"
                                                            >
                                                                {/* Original request message */}
                                                                <div className="border-l-4 border-blue-400 pl-3">
                                                                    <div className="flex items-center gap-2 mb-0.5">
                                                                        <span className="text-xs font-semibold text-blue-600">You</span>
                                                                        <span className="text-xs text-gray-400">{formatTimestamp(req.created_at)}</span>
                                                                    </div>
                                                                    <p className="text-sm text-gray-700 whitespace-pre-wrap">{req.purpose || '(no purpose specified)'}</p>
                                                                </div>

                                                                {/* Conversation messages */}
                                                                {conversation.map((msg, msgIdx) => (
                                                                    <div
                                                                        key={`${msgIdx}-${msg.timestamp}`}
                                                                        className={`border-l-4 pl-3 ${msg.sender === 'admin' ? 'border-green-400' : 'border-blue-400'}`}
                                                                    >
                                                                        <div className="flex items-center gap-2 mb-0.5">
                                                                            <span className={`text-xs font-semibold ${msg.sender === 'admin' ? 'text-green-600' : 'text-blue-600'}`}>
                                                                                {msg.sender === 'admin' ? 'Admin' : 'You'}
                                                                            </span>
                                                                            <span className="text-xs text-gray-400">{formatTimestamp(msg.timestamp)}</span>
                                                                        </div>
                                                                        <p className="text-sm text-gray-700 whitespace-pre-wrap">{msg.message}</p>
                                                                    </div>
                                                                ))}

                                                                {/* Reply box */}
                                                                <div className="border-t border-army-olive/20 pt-3 space-y-2">
                                                                    <textarea
                                                                        ref={(el) => { textareaRefs.current[req.id] = el; }}
                                                                        value={isReplying ? replyingTo.message : ''}
                                                                        onChange={(e) => handleMessageChange(req.id, e.target.value)}
                                                                        onClick={(e) => e.stopPropagation()}
                                                                        onKeyDown={(e) => {
                                                                            if (e.key === 'Enter' && !e.shiftKey) {
                                                                                e.preventDefault();
                                                                                e.stopPropagation();
                                                                                submitComment(req.id);
                                                                            }
                                                                        }}
                                                                        placeholder="Add a comment or follow-up… (Enter to send)"
                                                                        rows={2}
                                                                        className="w-full rounded-md bg-gray-50 border border-gray-200 px-3 py-2 text-sm focus:border-army-olive focus:outline-none resize-none"
                                                                    />
                                                                    <div className="flex justify-end">
                                                                        <Button
                                                                            size="sm"
                                                                            disabled={sendingComment}
                                                                            onClick={(e) => { e.stopPropagation(); submitComment(req.id); }}
                                                                            className="bg-army-olive text-white hover:bg-army-forest text-xs"
                                                                        >
                                                                            {sendingComment ? <Loader2 className="animate-spin mr-1" size={12} /> : <Send size={12} className="mr-1" />}
                                                                            Send
                                                                        </Button>
                                                                    </div>
                                                                </div>
                                                            </div>
                                                        </div>
                                                    )}
                                                </motion.div>
                                            );
                                        })}
                                    </AnimatePresence>
                                </div>
                            )}
                        </CardContent>
                    </Card>
                </motion.div>
            </div>
        </DashboardLayout>
    );
}
