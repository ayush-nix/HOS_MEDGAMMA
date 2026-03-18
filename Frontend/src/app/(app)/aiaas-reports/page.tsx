'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState, useRef, useCallback } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { motion, AnimatePresence } from 'framer-motion';
import {
    BarChart3, Upload, Download, FileText, Loader2, CheckCircle2,
    XCircle, Clock, FileSpreadsheet, AlertCircle, AlertTriangle
} from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import {
    aiaasUploadReport,
    aiaasGetReports,
    aiaasGetReportStatus,
    aiaasDownloadReport,
} from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter, useSearchParams } from 'next/navigation';

interface Report {
    id: number;
    request_id: number;
    original_filename: string;
    file_type: string;
    status: 'processing' | 'completed' | 'failed' | 'expired';
    error_message: string | null;
    dataset_id: string | null;
    created_at: string;
    completed_at: string | null;
}

export default function AIaaSReports() {
    const searchParams = useSearchParams();
    const requestId = searchParams.get('requestId');
    const router = useRouter();
    const fileInputRef = useRef<HTMLInputElement>(null);

    const [reports, setReports] = useState<Report[]>([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [isDragOver, setIsDragOver] = useState(false);
    const pollingRef = useRef<Set<number>>(new Set());

    const fetchReports = useCallback(async () => {
        try {
            setLoading(true);
            const params = requestId ? `?request_id=${requestId}` : '';
            const res = await axios.get(`${aiaasGetReports}${params}`, { withCredentials: true });
            setReports(res.data);

            // Start polling for processing reports
            res.data.forEach((r: Report) => {
                if (r.status === 'processing' && !pollingRef.current.has(r.id)) {
                    pollReportStatus(r.id);
                }
            });
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoading(false);
        }
    }, [requestId, router]);

    useEffect(() => {
        fetchReports();
        return () => {
            pollingRef.current.clear();
        };
    }, [fetchReports]);

    const pollReportStatus = async (reportId: number) => {
        pollingRef.current.add(reportId);
        const poll = async () => {
            if (!pollingRef.current.has(reportId)) return;
            try {
                const res = await axios.get(aiaasGetReportStatus(reportId), { withCredentials: true });
                if (res.data.status === 'completed' || res.data.status === 'failed') {
                    pollingRef.current.delete(reportId);
                    setReports((prev) =>
                        prev.map((r) => (r.id === reportId ? { ...r, ...res.data } : r))
                    );
                    if (res.data.status === 'completed') {
                        toast({ title: 'Report ready!', description: 'You may now download it.' });
                    } else {
                        toast({ title: 'Report failed', description: res.data.error_message || 'Generation failed', variant: 'destructive' });
                    }
                } else {
                    setTimeout(poll, 5000);
                }
            } catch {
                pollingRef.current.delete(reportId);
            }
        };
        setTimeout(poll, 5000);
    };

    const handleUpload = async (file: File) => {
        if (!requestId) {
            toast({ title: 'Error', description: 'No request ID specified', variant: 'destructive' });
            return;
        }

        const allowedExtensions = ['csv', 'json', 'parquet', 'xlsx', 'xls'];
        const ext = file.name.split('.').pop()?.toLowerCase() || '';
        if (!allowedExtensions.includes(ext)) {
            toast({
                title: 'Invalid file type',
                description: `Allowed: ${allowedExtensions.join(', ')}`,
                variant: 'destructive',
            });
            return;
        }

        if (file.size > 100 * 1024 * 1024) {
            toast({ title: 'File too large', description: 'Maximum file size is 100MB', variant: 'destructive' });
            return;
        }

        const formData = new FormData();
        formData.append('request_id', requestId);
        formData.append('file', file);

        try {
            setUploading(true);
            const res = await axios.post(aiaasUploadReport, formData, {
                withCredentials: true,
                headers: { 'Content-Type': 'multipart/form-data' },
            });
            toast({ title: 'Uploaded', description: 'Report generation started. This may take a moment.' });
            const newReport: Report = {
                id: res.data.report_id,
                request_id: parseInt(requestId),
                original_filename: file.name,
                file_type: ext === 'xlsx' || ext === 'xls' ? 'excel' : ext,
                status: 'processing',
                error_message: null,
                dataset_id: null,
                created_at: new Date().toISOString(),
                completed_at: null,
            };
            setReports((prev) => [newReport, ...prev]);
            pollReportStatus(res.data.report_id);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setUploading(false);
        }
    };

    const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files[0]) {
            handleUpload(e.target.files[0]);
            e.target.value = '';
        }
    };

    const handleDrop = (e: React.DragEvent) => {
        e.preventDefault();
        setIsDragOver(false);
        if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            handleUpload(e.dataTransfer.files[0]);
        }
    };

    const handleDownload = async (reportId: number, filename: string) => {
        try {
            const res = await axios.get(aiaasDownloadReport(reportId), {
                withCredentials: true,
                responseType: 'blob',
            });
            const url = window.URL.createObjectURL(new Blob([res.data]));
            const link = document.createElement('a');
            link.href = url;
            const baseName = filename.replace(/\.[^/.]+$/, '');
            link.download = `report_${baseName}.pdf`;
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        }
    };

    const statusConfig: Record<string, { color: string; icon: typeof Clock }> = {
        processing: { color: 'bg-blue-100 text-blue-800 border-blue-200', icon: Clock },
        completed: { color: 'bg-green-100 text-green-800 border-green-200', icon: CheckCircle2 },
        failed: { color: 'bg-red-100 text-red-800 border-red-200', icon: XCircle },
        expired: { color: 'bg-gray-100 text-gray-500 border-gray-200', icon: AlertTriangle },
    };

    const getDaysRemaining = (createdAt: string) => {
        const created = new Date(createdAt);
        const expiry = new Date(created.getTime() + 10 * 24 * 60 * 60 * 1000);
        const now = new Date();
        const diff = Math.ceil((expiry.getTime() - now.getTime()) / (1000 * 60 * 60 * 24));
        return Math.max(0, diff);
    };

    const fileTypeIcons: Record<string, string> = {
        csv: '📊',
        json: '{}',
        parquet: '🗂️',
        excel: '📗',
    };

    return (
        <DashboardLayout title="Analysis Reports">
            <div className="flex flex-col h-[calc(100vh-7rem)] overflow-hidden space-y-3">
                {/* Upload Section - compact */}
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="flex-shrink-0">
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                        <CardContent className="py-3 px-4">
                            <div
                                onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
                                onDragLeave={() => setIsDragOver(false)}
                                onDrop={handleDrop}
                                onClick={() => fileInputRef.current?.click()}
                                className={`border-2 border-dashed rounded-lg py-3 px-4 cursor-pointer transition-all flex items-center justify-center gap-3 ${isDragOver
                                    ? 'border-army-olive bg-army-olive/10'
                                    : 'border-gray-300 hover:border-army-olive/50 hover:bg-gray-50'
                                    }`}
                            >
                                <input
                                    ref={fileInputRef}
                                    type="file"
                                    className="hidden"
                                    accept=".csv,.json,.parquet,.xlsx,.xls"
                                    onChange={handleFileChange}
                                />
                                {uploading ? (
                                    <div className="flex items-center gap-2">
                                        <Loader2 className="animate-spin text-army-olive" size={20} />
                                        <p className="text-sm text-gray-600">Uploading...</p>
                                    </div>
                                ) : (
                                    <div className="flex items-center gap-3">
                                        <Upload size={20} className={isDragOver ? 'text-army-olive' : 'text-gray-400'} />
                                        <div className="flex items-center gap-2">
                                            <p className="text-sm font-semibold text-gray-700">
                                                Drag & drop a file here, or click to browse
                                            </p>
                                            <span className="text-xs text-gray-400">
                                                — CSV, JSON, Parquet, Excel (max 100MB)
                                            </span>
                                        </div>
                                    </div>
                                )}
                            </div>
                        </CardContent>
                    </Card>
                </motion.div>

                {/* 10-day warning banner */}
                <div className="flex items-center gap-2 px-3 py-2 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 flex-shrink-0">
                    <AlertTriangle size={14} className="flex-shrink-0" />
                    <p className="text-xs">Uploaded files and generated reports are automatically deleted after <strong>10 days</strong>. Please download your reports before they expire.</p>
                </div>

                {/* Reports History - fills remaining space */}
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }} className="flex-1 min-h-0 flex flex-col">
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm flex flex-col flex-1 min-h-0">
                        <CardHeader className="flex-shrink-0 pb-2">
                            <CardTitle className="text-xl text-army-forest font-serif flex items-center gap-2">
                                <FileText size={20} /> Report History
                            </CardTitle>
                        </CardHeader>
                        <CardContent className="flex-1 min-h-0 flex flex-col">
                            {loading ? (
                                <div className="flex justify-center py-8">
                                    <Loader2 className="animate-spin text-army-olive" size={32} />
                                </div>
                            ) : reports.length === 0 ? (
                                <p className="text-gray-500 text-center py-8">
                                    No reports yet. Upload a data file above to generate your first report.
                                </p>
                            ) : (
                                <div className="flex-1 min-h-0 overflow-y-auto">
                                    <table className="w-full text-sm">
                                        <thead className="sticky top-0 bg-white z-10">
                                            <tr className="border-b border-gray-200 text-left">
                                                <th className="py-3 px-2 font-semibold text-gray-600">File</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Type</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Status</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Uploaded</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Days Left</th>
                                                <th className="py-3 px-2 font-semibold text-gray-600">Action</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <AnimatePresence>
                                                {reports.map((report, idx) => {
                                                    const config = statusConfig[report.status] || statusConfig.processing;
                                                    const StatusIcon = config.icon;
                                                    const daysLeft = getDaysRemaining(report.created_at);
                                                    return (
                                                        <motion.tr
                                                            key={report.id}
                                                            initial={{ opacity: 0, y: 5 }}
                                                            animate={{ opacity: 1, y: 0 }}
                                                            transition={{ delay: idx * 0.03 }}
                                                            className="border-b border-gray-100 hover:bg-gray-50 transition-colors"
                                                        >
                                                            <td className="py-3 px-2">
                                                                <div className="flex items-center gap-2">
                                                                    <span>{fileTypeIcons[report.file_type] || '📄'}</span>
                                                                    <span className="font-medium truncate max-w-96">{report.original_filename}</span>
                                                                </div>
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                <Badge className="bg-gray-100 text-gray-700 border-gray-200 text-xs uppercase">
                                                                    {report.file_type}
                                                                </Badge>
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                <Badge className={`${config.color} border text-xs`}>
                                                                    <StatusIcon size={12} className="mr-1" />
                                                                    {report.status}
                                                                    {report.status === 'processing' && (
                                                                        <Loader2 className="animate-spin ml-1" size={10} />
                                                                    )}
                                                                </Badge>
                                                            </td>
                                                            <td className="py-3 px-2 text-gray-500 text-xs">
                                                                {new Date(report.created_at).toLocaleString()}
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                {report.status === 'expired' ? (
                                                                    <span className="text-xs text-gray-400">Expired</span>
                                                                ) : (
                                                                    <Badge className={`text-xs border ${daysLeft <= 2 ? 'bg-red-50 text-red-700 border-red-200' :
                                                                        daysLeft <= 5 ? 'bg-amber-50 text-amber-700 border-amber-200' :
                                                                            'bg-green-50 text-green-700 border-green-200'
                                                                        }`}>
                                                                        {daysLeft}d
                                                                    </Badge>
                                                                )}
                                                            </td>
                                                            <td className="py-3 px-2">
                                                                {report.status === 'completed' ? (
                                                                    <div className="flex items-center gap-2">
                                                                        <Button
                                                                            size="sm"
                                                                            onClick={() => handleDownload(report.id, report.original_filename)}
                                                                            className="bg-army-olive text-white hover:bg-army-forest text-xs"
                                                                        >
                                                                            <Download size={12} className="mr-1" /> Download
                                                                        </Button>
                                                                        {report.dataset_id && (
                                                                            <Button
                                                                                size="sm"
                                                                                variant="outline"
                                                                                onClick={() => window.open(`/analytics/dashboard/${report.dataset_id}`, '_blank')}
                                                                                className="border-army-olive text-army-olive hover:bg-army-olive/10 text-xs"
                                                                            >
                                                                                <BarChart3 size={12} className="mr-1" /> Dashboard
                                                                            </Button>
                                                                        )}
                                                                    </div>
                                                                ) : report.status === 'expired' ? (
                                                                    <span className="text-xs text-gray-400 flex items-center gap-1">
                                                                        <AlertTriangle size={12} /> Deleted
                                                                    </span>
                                                                ) : report.status === 'failed' ? (
                                                                    <span className="text-xs text-red-500 flex items-center gap-1">
                                                                        <AlertCircle size={12} /> {report.error_message?.slice(0, 50) || 'Failed'}
                                                                    </span>
                                                                ) : (
                                                                    <span className="text-xs text-blue-500">Generating...</span>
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
            </div>
        </DashboardLayout>
    );
}
