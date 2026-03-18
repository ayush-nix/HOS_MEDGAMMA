'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Label } from '@/Components/UI/Label';
import { motion, AnimatePresence } from 'framer-motion';
import { Bot, BarChart3, Clock, CheckCircle2, XCircle, Send, Loader2, ChevronDown, ShieldOff } from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { aiaasSubmitRequest, aiaasGetMyRequests } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter } from 'next/navigation';

interface AIaaSRequest {
    id: number;
    website_name: string;
    purpose: string;
    status: 'pending' | 'approved' | 'rejected' | 'revoked';
    approved_features: string[] | null;
    admin_notes: string | null;
    milbot_domain_name: string | null;
    widget_token: string | null;
    created_at: string;
}

export default function RequestAIaaS() {
    const [requests, setRequests] = useState<AIaaSRequest[]>([]);
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [websiteName, setWebsiteName] = useState('');
    const [purpose, setPurpose] = useState('');
    const [selectedFeatures, setSelectedFeatures] = useState<string[]>([]);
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
            sessionLoggedOut(error, toast, router);
        } finally {
            setSubmitting(false);
        }
    };

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        pending: { color: 'bg-yellow-100 text-yellow-800 border-yellow-200', icon: Clock },
        approved: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        rejected: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        revoked: { color: 'bg-gray-100 text-gray-800 border-gray-200', icon: ShieldOff },
    };

    // Derive approved features across all approved requests
    const approvedRequests = requests.filter((r) => r.status === 'approved');
    const hasChatbotApproved = approvedRequests.some((r) => r.approved_features?.includes('chatbot'));
    const hasAnalysisApproved = approvedRequests.some((r) => r.approved_features?.includes('analysis'));
    const firstAnalysisRequest = approvedRequests.find((r) => r.approved_features?.includes('analysis'));

    return (
        <DashboardLayout title="Request AIaaS">
            <div className="flex gap-6 h-[calc(100vh-7rem)] overflow-hidden">
                {/* Left Column — Form + Approved Services (fixed, no scroll) */}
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
                                            {[{ key: 'chatbot', label: 'Chatbot', icon: Bot, desc: 'AI chatbot widget' },
                                              { key: 'analysis', label: 'Analysis Report', icon: BarChart3, desc: 'Upload data for AI analysis' }].map(feat => {
                                                const isSelected = selectedFeatures.includes(feat.key);
                                                const FeatureIcon = feat.icon;
                                                return (
                                                    <button
                                                        key={feat.key}
                                                        type="button"
                                                        onClick={() => setSelectedFeatures(
                                                            isSelected ? [] : [feat.key]
                                                        )}
                                                        className={`flex-1 flex items-center gap-2 p-3 rounded-lg border-2 transition-all text-left ${
                                                            isSelected
                                                                ? 'border-army-olive bg-army-olive/10 shadow-sm'
                                                                : 'border-gray-200 hover:border-army-olive/40 hover:bg-gray-50'
                                                        }`}
                                                    >
                                                        <div className={`p-1.5 rounded-full ${isSelected ? 'bg-army-olive text-white' : 'bg-gray-100 text-gray-500'}`}>
                                                            <FeatureIcon size={16} />
                                                        </div>
                                                        <div className="min-w-0">
                                                            <p className={`font-semibold text-sm ${isSelected ? 'text-army-forest' : 'text-gray-700'}`}>{feat.label}</p>
                                                            <p className="text-xs text-gray-400 truncate">{feat.desc}</p>
                                                        </div>
                                                        {isSelected && <CheckCircle2 size={14} className="ml-auto flex-shrink-0 text-army-olive" />}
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

                    {(hasChatbotApproved || hasAnalysisApproved) && (
                        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15, duration: 0.5 }}>
                            <Card className="bg-white/95 border border-green-200 shadow-lg backdrop-blur-sm">
                                <CardHeader className="pb-2">
                                    <CardTitle className="text-base text-army-forest font-serif flex items-center gap-2">
                                        <CheckCircle2 size={16} className="text-green-600" /> Approved Services
                                    </CardTitle>
                                </CardHeader>
                                <CardContent className="pt-0">
                                    <div className="flex flex-wrap gap-2">
                                        {hasChatbotApproved && (
                                            <Button
                                                size="sm"
                                                onClick={() => router.push('/subadmin-panel')}
                                                className="bg-army-olive text-white hover:bg-army-forest"
                                            >
                                                <Bot size={14} className="mr-1.5" /> Manage Chatbot
                                            </Button>
                                        )}
                                        {hasAnalysisApproved && firstAnalysisRequest && (
                                            <Button
                                                size="sm"
                                                onClick={() => router.push(`/aiaas-reports?requestId=${firstAnalysisRequest.id}`)}
                                                className="bg-army-copper text-white hover:bg-army-copper/80"
                                            >
                                                <BarChart3 size={14} className="mr-1.5" /> Analysis Reports
                                            </Button>
                                        )}
                                    </div>
                                </CardContent>
                            </Card>
                        </motion.div>
                    )}
                </div>

                {/* Right Column — My Requests (scrollable) */}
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
                                <p className="text-gray-500 text-center py-8">No requests yet. Submit your first request above.</p>
                            ) : (
                                <div className="space-y-3">
                                    <AnimatePresence>
                                        {requests.map((req, idx) => {
                                            const config = statusConfig[req.status] || statusConfig.pending;
                                            const StatusIcon = config.icon;
                                            return (
                                                <motion.div
                                                    key={req.id}
                                                    initial={{ opacity: 0, x: -20 }}
                                                    animate={{ opacity: 1, x: 0 }}
                                                    transition={{ delay: idx * 0.05 }}
                                                    className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow"
                                                >
                                                    <div className="flex items-center justify-between">
                                                        <div className="flex-1">
                                                            <div className="flex items-center gap-2">
                                                                <h3 className="font-semibold text-army-forest">{req.website_name}</h3>
                                                                <Badge className={`${config.color} border text-xs`}>
                                                                    <StatusIcon size={12} className="mr-1" />
                                                                    {req.status}
                                                                </Badge>
                                                            </div>
                                                            {req.purpose && <p className="text-sm text-gray-500 mt-1">{req.purpose}</p>}
                                                            {req.admin_notes && (
                                                                <p className="text-xs text-gray-400 mt-1 italic">Admin: {req.admin_notes}</p>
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
                                                    </div>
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
