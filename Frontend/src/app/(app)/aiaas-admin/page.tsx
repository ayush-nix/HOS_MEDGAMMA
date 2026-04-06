'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { motion, AnimatePresence } from 'framer-motion';
import { Shield, CheckCircle2, XCircle, Clock, Loader2, Filter, Search, Users, ShieldOff } from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { aiaasGetAllRequests, aiaasApproveRequest, aiaasRejectRequest, aiaasGetUsersAccess, aiaasRevokeAccess } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter } from 'next/navigation';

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
    created_at: string;
    updated_at: string;
}

interface UserAccess {
    id: number;
    requester_user_id: string;
    website_name: string;
    approved_features: string[] | null;
    milbot_domain_name: string | null;
    created_at: string;
    updated_at: string;
}

export default function AIaaSAdmin() {
    const [requests, setRequests] = useState<AIaaSRequest[]>([]);
    const [loading, setLoading] = useState(true);
    const [filter, setFilter] = useState<string>('');
    const [approving, setApproving] = useState<number | null>(null);
    const [rejecting, setRejecting] = useState<number | null>(null);
    const [reqSearchBy, setReqSearchBy] = useState<'user' | 'website'>('user');
    const [reqSearchQuery, setReqSearchQuery] = useState('');
    const [accessSearchBy, setAccessSearchBy] = useState<'user' | 'website'>('user');
    const [accessSearchQuery, setAccessSearchQuery] = useState('');
    const [activeTab, setActiveTab] = useState<'requests' | 'access'>('requests');
    const [usersAccess, setUsersAccess] = useState<UserAccess[]>([]);
    const [loadingAccess, setLoadingAccess] = useState(false);
    const [revokingId, setRevokingId] = useState<number | null>(null);
    const router = useRouter();

    const fetchRequests = async () => {
        try {
            setLoading(true);
            const params = filter ? `?status=${filter}` : '';
            const res = await axios.get(`${aiaasGetAllRequests}${params}`, { withCredentials: true });
            setRequests(res.data);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoading(false);
        }
    };

    const fetchUsersAccess = async () => {
        try {
            setLoadingAccess(true);
            const res = await axios.get(aiaasGetUsersAccess, { withCredentials: true });
            setUsersAccess(res.data);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoadingAccess(false);
        }
    };

    useEffect(() => {
        fetchRequests();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [filter]);

    useEffect(() => {
        if (activeTab === 'access') {
            fetchUsersAccess();
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [activeTab]);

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

            fetchUsersAccess();
            fetchRequests();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setRevokingId(null);
        }
    };

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        pending: { color: 'bg-yellow-100 text-yellow-800 border-yellow-200', icon: Clock },
        approved: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        rejected: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        revoked: { color: 'bg-gray-100 text-gray-800 border-gray-200', icon: ShieldOff },
    };

    return (
        <DashboardLayout title="AIaaS Admin">
            <div className="flex flex-col h-[calc(100vh-7rem)] overflow-hidden space-y-3">
                {/* Tab Switcher */}
                <div className="flex gap-2 flex-shrink-0">
                    <Button
                        variant={activeTab === 'requests' ? 'default' : 'outline'}
                        onClick={() => setActiveTab('requests')}
                        className={activeTab === 'requests' ? 'bg-army-olive text-white' : ''}
                    >
                        <Shield size={16} className="mr-2" /> Requests
                    </Button>
                    <Button
                        variant={activeTab === 'access' ? 'default' : 'outline'}
                        onClick={() => setActiveTab('access')}
                        className={activeTab === 'access' ? 'bg-army-olive text-white' : ''}
                    >
                        <Users size={16} className="mr-2" /> User Access
                    </Button>
                </div>

                {/* REQUESTS TAB */}
                {activeTab === 'requests' && (
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="flex-1 min-h-0 flex flex-col">
                        <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm flex flex-col flex-1 min-h-0">
                            <CardHeader className="flex-shrink-0">
                                <div className="flex items-center justify-between">
                                    <CardTitle className="text-xl text-army-forest font-serif flex items-center gap-2">
                                        <Shield size={20} /> AIaaS Requests
                                    </CardTitle>
                                    <div className="flex gap-2">
                                        <Filter size={16} className="text-gray-400 mt-1" />
                                        {['', 'pending', 'approved', 'rejected', 'revoked'].map((f) => (
                                            <Button
                                                key={f || 'all'}
                                                size="sm"
                                                variant={filter === f ? 'default' : 'outline'}
                                                onClick={() => setFilter(f)}
                                                className={filter === f ? 'bg-army-olive text-white' : 'text-xs'}
                                            >
                                                {f || 'All'}
                                            </Button>
                                        ))}
                                    </div>
                                </div>
                            </CardHeader>
                            <CardContent className="flex-1 min-h-0 flex flex-col">
                                {/* Search */}
                                <div className="flex items-center gap-2 mb-4 flex-shrink-0">
                                    <Search size={16} className="text-gray-400" />
                                    <div className="flex rounded-lg border border-gray-200 overflow-hidden">
                                        <button
                                            onClick={() => { setReqSearchBy('user'); setReqSearchQuery(''); }}
                                            className={`px-3 py-2 text-xs font-medium transition-colors ${
                                                reqSearchBy === 'user'
                                                    ? 'bg-army-olive text-white'
                                                    : 'bg-white text-gray-600 hover:bg-gray-50'
                                            }`}
                                        >
                                            User ID
                                        </button>
                                        <button
                                            onClick={() => { setReqSearchBy('website'); setReqSearchQuery(''); }}
                                            className={`px-3 py-2 text-xs font-medium transition-colors border-l border-gray-200 ${
                                                reqSearchBy === 'website'
                                                    ? 'bg-army-olive text-white'
                                                    : 'bg-white text-gray-600 hover:bg-gray-50'
                                            }`}
                                        >
                                            Website/App
                                        </button>
                                    </div>
                                    <input
                                        type="text"
                                        placeholder={reqSearchBy === 'user' ? 'Search by User ID...' : 'Search by Website/Application...'}
                                        value={reqSearchQuery}
                                        onChange={(e) => setReqSearchQuery(e.target.value)}
                                        className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-army-olive"
                                    />
                                </div>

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
                                                    <th className="py-3 px-2 font-semibold text-gray-600">User</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Website/Application</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Feature</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Status</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Action</th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                <AnimatePresence>
                                                    {requests
                                                        .filter((r) => {
                                                            if (!reqSearchQuery) return true;
                                                            const q = reqSearchQuery.toLowerCase();
                                                            if (reqSearchBy === 'user') return r.requester_user_id.toLowerCase().includes(q);
                                                            return r.website_name.toLowerCase().includes(q);
                                                        })
                                                        .map((req, idx) => {
                                                            const config = statusConfig[req.status] || statusConfig.pending;
                                                            const StatusIcon = config.icon;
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
                                                                        <Badge className={`${config.color} border text-xs`}>
                                                                            <StatusIcon size={12} className="mr-1" />
                                                                            {req.status}
                                                                        </Badge>
                                                                    </td>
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
                                            </tbody>
                                        </table>
                                    </div>
                                )}
                            </CardContent>
                        </Card>
                    </motion.div>
                )}

                {/* USER ACCESS TAB */}
                {activeTab === 'access' && (
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="flex-1 min-h-0 flex flex-col">
                        <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm flex flex-col flex-1 min-h-0">
                            <CardHeader className="flex-shrink-0">
                                <CardTitle className="text-xl text-army-forest font-serif flex items-center gap-2">
                                    <Users size={20} /> User Access Management
                                </CardTitle>
                                <div className="flex items-center gap-2 mt-3">
                                    <Search size={16} className="text-gray-400" />
                                    <div className="flex rounded-lg border border-gray-200 overflow-hidden">
                                        <button
                                            onClick={() => { setAccessSearchBy('user'); setAccessSearchQuery(''); }}
                                            className={`px-3 py-2 text-xs font-medium transition-colors ${
                                                accessSearchBy === 'user'
                                                    ? 'bg-army-olive text-white'
                                                    : 'bg-white text-gray-600 hover:bg-gray-50'
                                            }`}
                                        >
                                            User ID
                                        </button>
                                        <button
                                            onClick={() => { setAccessSearchBy('website'); setAccessSearchQuery(''); }}
                                            className={`px-3 py-2 text-xs font-medium transition-colors border-l border-gray-200 ${
                                                accessSearchBy === 'website'
                                                    ? 'bg-army-olive text-white'
                                                    : 'bg-white text-gray-600 hover:bg-gray-50'
                                            }`}
                                        >
                                            Website/App
                                        </button>
                                    </div>
                                    <input
                                        type="text"
                                        placeholder={accessSearchBy === 'user' ? 'Search by User ID...' : 'Search by Website/Application...'}
                                        value={accessSearchQuery}
                                        onChange={(e) => setAccessSearchQuery(e.target.value)}
                                        className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-army-olive"
                                    />
                                </div>
                            </CardHeader>
                            <CardContent className="flex-1 min-h-0 flex flex-col">
                                {loadingAccess ? (
                                    <div className="flex justify-center py-8">
                                        <Loader2 className="animate-spin text-army-olive" size={32} />
                                    </div>
                                ) : usersAccess.length === 0 ? (
                                    <p className="text-gray-500 text-center py-8">No users currently have approved access.</p>
                                ) : (
                                    <div className="flex-1 min-h-0 overflow-y-auto">
                                        <table className="w-full text-sm">
                                            <thead className="sticky top-0 bg-white z-10">
                                                <tr className="border-b border-gray-200 text-left">
                                                    <th className="py-3 px-2 font-semibold text-gray-600">User ID</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Website/Application</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Features</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Approved On</th>
                                                    <th className="py-3 px-2 font-semibold text-gray-600">Action</th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                <AnimatePresence>
                                                    {usersAccess
                                                        .filter((access) => {
                                                            if (!accessSearchQuery) return true;
                                                            const q = accessSearchQuery.toLowerCase();
                                                            if (accessSearchBy === 'user') return access.requester_user_id.toLowerCase().includes(q);
                                                            return access.website_name.toLowerCase().includes(q);
                                                        })
                                                        .map((access, idx) => (
                                                        <motion.tr
                                                            key={access.id}
                                                            initial={{ opacity: 0, y: 5 }}
                                                            animate={{ opacity: 1, y: 0 }}
                                                            transition={{ delay: idx * 0.03 }}
                                                            className="border-b border-gray-100 hover:bg-gray-50 transition-colors"
                                                        >
                                                            <td className="py-3 px-2">
                                                                <span className="font-mono text-xs">{access.requester_user_id}</span>
                                                            </td>
                                                            <td className="py-3 px-2 font-medium">{access.website_name}</td>
                                                            <td className="py-3 px-2">
                                                                <div className="flex gap-1">
                                                                    {access.approved_features?.map((f) => (
                                                                        <Badge key={f} className="bg-green-50 text-green-700 border-green-200 text-xs border">
                                                                            {f === 'chatbot' ? 'Chatbot' : 'Analysis'}
                                                                        </Badge>
                                                                    ))}
                                                                </div>
                                                            </td>
                                                            <td className="py-3 px-2 text-gray-500 text-xs">
                                                                {access.updated_at ? new Date(access.updated_at).toLocaleDateString() : '-'}
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                <Button
                                                                    size="sm"
                                                                    onClick={() => handleRevoke(access.id)}
                                                                    disabled={revokingId === access.id}
                                                                    className="bg-red-600 text-white hover:bg-red-700 text-xs"
                                                                >
                                                                    {revokingId === access.id ? (
                                                                        <Loader2 className="animate-spin" size={12} />
                                                                    ) : (
                                                                        <><ShieldOff size={12} className="mr-1" /> Revoke</>
                                                                    )}
                                                                </Button>
                                                            </td>
                                                        </motion.tr>
                                                    ))}
                                                </AnimatePresence>
                                            </tbody>
                                        </table>
                                    </div>
                                )}
                            </CardContent>
                        </Card>
                    </motion.div>
                )}
            </div>
        </DashboardLayout >
    );
}
