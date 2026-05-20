'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { useEffect, useState, useCallback } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { motion } from 'framer-motion';
import {
    Bot, Upload, Trash2, Code, EyeOff, Loader2,
    FileText, Copy, Rocket
} from 'lucide-react';
import { Badge } from '@/Components/UI/Badge';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import {
    aiaasGetMyRequests,
    aiaasGetWidgetCode,
    aiaasPublishChatbot,
    addFileToMILBot,
    deleteMILBotFile,
    getMILBotDetails,
    publishMILBotStatus,
} from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter, useSearchParams } from 'next/navigation';
import { validateUploadLimit } from '@/lib/utilityHelpers';

interface AIaaSRequest {
    id: number;
    website_name: string;
    status: string;
    approved_features: string[] | null;
    milbot_domain_name: string | null;
    widget_token: string | null;
}

interface DomainFile {
    filename: string;
}

export default function AIaaSChatbot() {
    const MAX_FILE_BYTES = 25 * 1024 * 1024;
    const ALLOWED_FILE_EXTENSIONS = ['.pdf', '.txt', '.docx', '.doc', '.pptx', '.ppt'];
    const searchParams = useSearchParams();
    const requestId = searchParams.get('requestId');
    const router = useRouter();

    const [request, setRequest] = useState<AIaaSRequest | null>(null);
    const [files, setFiles] = useState<DomainFile[]>([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [publishing, setPublishing] = useState(false);
    const [showWidgetCode, setShowWidgetCode] = useState(false);
    const [widgetCode, setWidgetCode] = useState('');
    const [domainPublished, setDomainPublished] = useState(false);

    const fetchData = useCallback(async () => {
        if (!requestId) return;
        try {
            setLoading(true);
            const reqRes = await axios.get(aiaasGetMyRequests, { withCredentials: true });
            const found = reqRes.data.find((r: AIaaSRequest) => r.id === parseInt(requestId));
            if (!found) {
                toast({ title: 'Error', description: 'Request not found', variant: 'destructive' });
                router.push('/request-aiaas');
                return;
            }
            setRequest(found);

            // Fetch domain files
            if (found.milbot_domain_name) {
                try {
                    const detailRes = await axios.get(getMILBotDetails(found.milbot_domain_name), { withCredentials: true });
                    setFiles(detailRes.data.files || []);
                    setDomainPublished(detailRes.data.is_published || false);
                } catch {
                    // Domain might not have details yet
                }
            }
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setLoading(false);
        }
    }, [requestId, router]);

    useEffect(() => {
        fetchData();
    }, [fetchData]);

    const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
        if (!e.target.files || !request?.milbot_domain_name) return;
        const selectedFiles = Array.from(e.target.files);
        const validFiles: File[] = [];
        const errors: string[] = [];

        selectedFiles.forEach((file) => {
            const validation = validateUploadLimit(file, MAX_FILE_BYTES, ALLOWED_FILE_EXTENSIONS);
            if (!validation.valid) {
                errors.push(validation.error || 'File upload not allowed.');
                return;
            }
            validFiles.push(file);
        });

        if (errors.length > 0) {
            toast({
                title: 'File upload not allowed',
                description: errors[0],
                variant: 'destructive',
            });
            e.target.value = '';
        }

        if (validFiles.length === 0) return;

        const formData = new FormData();
        formData.append('domain', request.milbot_domain_name);
        validFiles.forEach((file) => formData.append('files', file));
        try {
            setUploading(true);
            await axios.post(addFileToMILBot, formData, {
                withCredentials: true,
                headers: { 'Content-Type': 'multipart/form-data' },
            });
            toast({ title: 'Success', description: 'Files uploaded successfully' });
            fetchData();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        } finally {
            setUploading(false);
            e.target.value = '';
        }
    };

    const handleDeleteFile = async (filename: string) => {
        if (!request?.milbot_domain_name) return;
        try {
            const formData = new FormData();
            formData.append('domain', request.milbot_domain_name);
            formData.append('filename', filename);
            await axios.post(deleteMILBotFile, formData, { withCredentials: true });
            toast({ title: 'Deleted', description: `${filename} removed` });
            fetchData();
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        }
    };

    const handlePublish = async () => {
        if (!request) return;
        try {
            setPublishing(true);
            const res = await axios.post(aiaasPublishChatbot(request.id), {}, { withCredentials: true });
            const jobId = res.data?.result?.job_id;

            if (jobId) {
                // Poll publish status
                const pollStatus = async () => {
                    try {
                        const statusRes = await axios.get(publishMILBotStatus(jobId), { withCredentials: true });
                        if (statusRes.data.status === 'completed') {
                            setPublishing(false);
                            setDomainPublished(true);
                            toast({ title: 'Published!', description: 'Chatbot is now live' });
                        } else if (statusRes.data.status === 'failed') {
                            setPublishing(false);
                            toast({ title: 'Publish failed', description: statusRes.data.error || 'Unknown error', variant: 'destructive' });
                        } else {
                            setTimeout(pollStatus, 3000);
                        }
                    } catch {
                        setPublishing(false);
                    }
                };
                setTimeout(pollStatus, 3000);
            } else {
                setPublishing(false);
                setDomainPublished(true);
                toast({ title: 'Published!', description: 'Chatbot is now live' });
            }
        } catch (error) {
            setPublishing(false);
            sessionLoggedOut(error, toast, router);
        }
    };

    const handleGetWidgetCode = async () => {
        if (!request) return;
        try {
            const res = await axios.get(aiaasGetWidgetCode(request.id), { withCredentials: true });
            setWidgetCode(res.data.widget_code);
            setShowWidgetCode(true);
        } catch (error) {
            sessionLoggedOut(error, toast, router);
        }
    };

    const handleCopyCode = () => {
        navigator.clipboard.writeText(widgetCode);
        toast({ title: 'Copied!', description: 'Widget code copied to clipboard' });
    };

    if (loading) {
        return (
            <DashboardLayout title="Chatbot Manager">
                <div className="flex justify-center py-20">
                    <Loader2 className="animate-spin text-army-olive" size={40} />
                </div>
            </DashboardLayout>
        );
    }

    if (!request) return null;

    return (
        <DashboardLayout title="Chatbot Manager">
            <div className="space-y-6">
                {/* Header */}
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                        <CardHeader>
                            <div className="flex items-center justify-between">
                                <div>
                                    <CardTitle className="text-xl text-army-forest font-serif flex items-center gap-2">
                                        <Bot size={20} /> {request.website_name}
                                    </CardTitle>
                                    <p className="text-sm text-gray-500 mt-1">
                                        Domain: <span className="font-mono text-xs">{request.milbot_domain_name}</span>
                                    </p>
                                </div>
                                <div className="flex gap-2">
                                    <Badge className={domainPublished ? 'bg-green-100 text-green-800' : 'bg-yellow-100 text-yellow-800'}>
                                        {domainPublished ? 'Published' : 'Unpublished'}
                                    </Badge>
                                </div>
                            </div>
                        </CardHeader>
                    </Card>
                </motion.div>

                {/* File Management */}
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                        <CardHeader>
                            <div className="flex items-center justify-between">
                                <CardTitle className="text-lg text-army-forest flex items-center gap-2">
                                    <FileText size={18} /> Files
                                </CardTitle>
                                <label className="cursor-pointer text-right">
                                    <input
                                        type="file"
                                        multiple
                                        accept=".pdf,.txt,.docx,.doc,.pptx,.ppt"
                                        className="hidden"
                                        onChange={handleFileUpload}
                                        disabled={uploading}
                                    />
                                    <Button asChild disabled={uploading} className="bg-army-olive text-white hover:bg-army-forest">
                                        <span>
                                            {uploading ? <Loader2 className="animate-spin mr-2" size={14} /> : <Upload size={14} className="mr-2" />}
                                            Upload Files
                                        </span>
                                    </Button>
                                    <p className="mt-1 text-xs text-gray-500">Max 25MB per file</p>
                                </label>
                            </div>
                        </CardHeader>
                        <CardContent>
                            {files.length === 0 ? (
                                <p className="text-gray-500 text-sm text-center py-4">
                                    No files uploaded yet. Upload documents to build the knowledge base.
                                </p>
                            ) : (
                                <div className="space-y-2">
                                    {files.map((file, idx) => (
                                        <motion.div
                                            key={file.filename}
                                            initial={{ opacity: 0, x: -10 }}
                                            animate={{ opacity: 1, x: 0 }}
                                            transition={{ delay: idx * 0.03 }}
                                            className="flex items-center justify-between border border-gray-100 rounded-lg px-3 py-2 hover:bg-gray-50"
                                        >
                                            <div className="flex items-center gap-2">
                                                <FileText size={16} className="text-army-olive" />
                                                <span className="text-sm">{file.filename}</span>
                                            </div>
                                            <Button
                                                variant="ghost"
                                                size="sm"
                                                onClick={() => handleDeleteFile(file.filename)}
                                                className="text-red-500 hover:text-red-700 hover:bg-red-50"
                                            >
                                                <Trash2 size={14} />
                                            </Button>
                                        </motion.div>
                                    ))}
                                </div>
                            )}
                        </CardContent>
                    </Card>
                </motion.div>

                {/* Actions */}
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
                    <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                        <CardHeader>
                            <CardTitle className="text-lg text-army-forest">Actions</CardTitle>
                        </CardHeader>
                        <CardContent>
                            <div className="flex flex-wrap gap-3">
                                <Button
                                    onClick={handlePublish}
                                    disabled={publishing || files.length === 0}
                                    className="bg-army-olive text-white hover:bg-army-forest"
                                >
                                    {publishing ? <Loader2 className="animate-spin mr-2" size={14} /> : <Rocket size={14} className="mr-2" />}
                                    {publishing ? 'Publishing...' : domainPublished ? 'Re-publish' : 'Publish'}
                                </Button>

                                <Button
                                    onClick={handleGetWidgetCode}
                                    variant="outline"
                                    className="border-army-olive text-army-olive hover:bg-army-olive/10"
                                >
                                    <Code size={14} className="mr-2" />
                                    {showWidgetCode ? 'Refresh' : 'Get'} Widget Code
                                </Button>
                            </div>
                        </CardContent>
                    </Card>
                </motion.div>

                {/* Widget Code */}
                {showWidgetCode && (
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
                        <Card className="bg-white/95 border border-army-olive/20 shadow-lg backdrop-blur-sm">
                            <CardHeader>
                                <div className="flex items-center justify-between">
                                    <CardTitle className="text-lg text-army-forest flex items-center gap-2">
                                        <Code size={18} /> Embeddable Widget Code
                                    </CardTitle>
                                    <div className="flex gap-2">
                                        <Button size="sm" onClick={handleCopyCode} className="bg-army-olive text-white text-xs">
                                            <Copy size={12} className="mr-1" /> Copy
                                        </Button>
                                        <Button size="sm" variant="ghost" onClick={() => setShowWidgetCode(false)}>
                                            <EyeOff size={14} />
                                        </Button>
                                    </div>
                                </div>
                            </CardHeader>
                            <CardContent>
                                <p className="text-sm text-gray-500 mb-3">
                                    Paste this code before <code className="bg-gray-100 px-1 rounded">&lt;/body&gt;</code> in your website&apos;s HTML:
                                </p>
                                <div className="relative">
                                    <pre className="bg-gray-900 text-green-400 p-4 rounded-lg text-xs overflow-x-auto max-h-[400px] overflow-y-auto font-mono">
                                        {widgetCode}
                                    </pre>
                                </div>
                            </CardContent>
                        </Card>
                    </motion.div>
                )}
            </div>
        </DashboardLayout>
    );
}
