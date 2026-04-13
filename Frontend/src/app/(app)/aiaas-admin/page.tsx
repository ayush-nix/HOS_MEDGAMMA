'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState, useRef, useMemo, useCallback } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { motion, AnimatePresence } from 'framer-motion';
import { Shield, CheckCircle2, XCircle, Clock, Loader2, ShieldOff, ChevronDown } from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import { aiaasGetAllRequests, aiaasApproveRequest, aiaasRejectRequest, aiaasRevokeAccess } from '@/lib/constants';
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

/* ── Column filter dropdown component ─────────────────────────── */
function ColumnFilterDropdown({
    label,
    options,
    value,
    onChange,
}: {
    label: string;
    options: string[];
    value: string;
    onChange: (v: string) => void;
}) {
    const [open, setOpen] = useState(false);
    const ref = useRef<HTMLDivElement>(null);
    const [search, setSearch] = useState('');

    // Close on outside click
    useEffect(() => {
        const handler = (e: MouseEvent) => {
            if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
        };
        document.addEventListener('mousedown', handler);
        return () => document.removeEventListener('mousedown', handler);
    }, []);

    const filtered = options.filter((o) =>
        o.toLowerCase().includes(search.toLowerCase())
    );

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

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        pending: { color: 'bg-yellow-100 text-yellow-800 border-yellow-200', icon: Clock },
        approved: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        rejected: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        revoked: { color: 'bg-gray-100 text-gray-800 border-gray-200', icon: ShieldOff },
    };

    /* ── Derived dropdown options from actual data ─────────────── */
    const userOptions = useMemo(() => [...new Set(requests.map(r => r.requester_user_id))].sort(), [requests]);
    const websiteOptions = useMemo(() => [...new Set(requests.map(r => r.website_name))].sort(), [requests]);
    const featureOptions = useMemo(() => {
        const all = new Set<string>();
        requests.forEach(r => (r.requested_features || []).forEach(f => all.add(f)));
        return [...all].sort();
    }, [requests]);
    const statusOptions = useMemo(() => [...new Set(requests.map(r => r.status))].sort(), [requests]);

    /* ── Filtered rows ────────────────────────────────────────── */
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
                                                    <ColumnFilterDropdown
                                                        label="User"
                                                        options={userOptions}
                                                        value={filterUser}
                                                        onChange={setFilterUser}
                                                    />
                                                </th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown
                                                        label="Website/App"
                                                        options={websiteOptions}
                                                        value={filterWebsite}
                                                        onChange={setFilterWebsite}
                                                    />
                                                </th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown
                                                        label="Feature"
                                                        options={featureOptions}
                                                        value={filterFeature}
                                                        onChange={setFilterFeature}
                                                    />
                                                </th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Purpose</th>
                                                <th className="py-3 px-2">
                                                    <ColumnFilterDropdown
                                                        label="Status"
                                                        options={statusOptions}
                                                        value={filterStatus}
                                                        onChange={setFilterStatus}
                                                    />
                                                </th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Action</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <AnimatePresence>
                                                {filteredRequests.map((req, idx) => {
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
                                                                {req.purpose ? (
                                                                    <span 
                                                                        className="text-xs text-gray-600 truncate block max-w-[200px] cursor-default" 
                                                                        title={req.purpose}
                                                                    >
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
                                                    <td colSpan={6} className="text-center py-8 text-gray-400 text-sm">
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
        </DashboardLayout >
    );
}
