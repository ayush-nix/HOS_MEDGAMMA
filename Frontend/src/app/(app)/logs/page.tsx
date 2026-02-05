'use client';

import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import axios from 'axios';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Button } from '@/Components/UI/Button';
import { Card, CardContent } from '@/Components/UI/Card';
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/Components/UI/Selects';
import { FileText, Users, ChevronLeft, ChevronRight } from 'lucide-react';
import { toast } from '@/Hooks/useToast';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import {
  getAllLogs,
  getLogs,
  getAllUsersLogger,
  getActiveUsers,
  getTotalActiveUsers
} from '@/lib/constants';
import { useUserStore } from '@/lib/stores/userStore';
import { useRouter } from 'next/navigation';
import { AnimatePresence } from 'framer-motion';
import { X } from 'lucide-react';

interface LogItem {
  id: number;
  user_id: string;
  service_name: string;
  request?: { prompt?: string } | string;
  response?: { answer?: string } | string;
  timestamp: string;
}

export default function LogsPage() {
  const router = useRouter();
  const { role } = useUserStore();

  const [logs, setLogs] = useState<LogItem[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [viewMode, setViewMode] = useState<'all' | 'filtered'>('all');

  const [days, setDays] = useState('5');
  const [service, setService] = useState<string | 'all'>('all');
  const [users, setUsers] = useState<string[]>([]);
  const [selectedUsers, setSelectedUsers] = useState<string[]>([]);
  const [userSearch, setUserSearch] = useState('');

  const [activeUsers, setActiveUsers] = useState<number | null>(null);
  const [totalActiveUsers, setTotalActiveUsers] = useState<number | null>(null);

  const [currentPage, setCurrentPage] = useState(1);
  const LIMIT = 20;

  const [detailModal, setDetailModal] = useState<{
    isOpen: boolean;
    title: string;
    content: string;
  }>({
    isOpen: false,
    title: '',
    content: '',
  });

  const serializeParams = (params: Record<string, unknown>) => {
    const searchParams = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (Array.isArray(value)) {
        value.forEach((v) => searchParams.append(key, String(v)));
      } else if (value !== undefined && value !== null) {
        searchParams.append(key, String(value));
      }
    });
    return searchParams.toString();
  };

  const formatTextPreview = (text: unknown, maxLines = 3) => {
    if (!text) return '-';
    const str = typeof text === 'string' ? text : JSON.stringify(text);
    const lines = str.split('\n');
    return lines.slice(0, maxLines).join('\n') + (lines.length > maxLines ? '...' : '');
  };

  const toDisplayString = (value: unknown) => {
    if (value === null || value === undefined) return '-';
    if (typeof value === 'string') return value;
    try {
      return JSON.stringify(value, null, 2);
    } catch {
      return String(value);
    }
  };

  const fetchData = useCallback(async (page: number, modeOverride?: 'all' | 'filtered') => {
    setIsProcessing(true);
    const activeMode = modeOverride || viewMode;
    const offset = (page - 1) * LIMIT;

    try {
      let response;
      if (activeMode === 'all') {
        response = await axios.get(getAllLogs, {
          params: { limit: LIMIT, offset: offset }
        });
      } else {
        const serviceArray = service === 'all' ? [] : [service];
        const userArray = selectedUsers.length ? selectedUsers : [];
        response = await axios.get(getLogs, {
          params: { days, service: serviceArray, users: userArray, limit: LIMIT, offset: offset },
          paramsSerializer: (params) => serializeParams(params),
        });
      }

      const fetchedLogs = response.data.logs || [];

      if (page > 1 && fetchedLogs.length === 0) {
        return;
      }

      setLogs(fetchedLogs);
      setCurrentPage(page);
      if (modeOverride) setViewMode(modeOverride);

    } catch (err: unknown) {
      const error = err as { message?: string };
      toast({
        title: 'Error fetching logs',
        description: error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  }, [viewMode, days, service, selectedUsers]);

  useEffect(() => {
    if (role === undefined) return;
    if (role !== 'admin') {
      router.push('/dashboard');
    }
  }, [role, router]);

  useEffect(() => {
    fetchData(1, 'all');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    fetchUsers();
    fetchActiveUsers();
    fetchTotalActiveUsers();
  }, []);


  const fetchUsers = async () => {
    try {
      const response = await axios.get(getAllUsersLogger);
      if (response.data.users) setUsers(response.data.users);
    } catch (err: any) { // eslint-disable-line @typescript-eslint/no-explicit-any
      console.error("User fetch error", err);
    }
  };

  const fetchActiveUsers = async () => {
    try {
      const response = await axios.get(getActiveUsers);
      setActiveUsers(response.data?.count ?? 0);
    } catch { setActiveUsers(null); }
  };

  const fetchTotalActiveUsers = async () => {
    try {
      const response = await axios.get(getTotalActiveUsers);
      setTotalActiveUsers(response.data?.count ?? 0);
    } catch { setTotalActiveUsers(null); }
  };

  const downloadFilteredCSV = async () => {
    setIsProcessing(true);
    try {
      const serviceArray = service === 'all' ? [] : [service];
      const userArray = selectedUsers.length ? selectedUsers : [];
      const response = await axios.get(getLogs, {
        params: { days, service: serviceArray, users: userArray, paginate: false},
        paramsSerializer: (params) => serializeParams(params),
      });

      if (!response.data.logs?.length) {
        toast({ title: 'No logs to download', variant: 'destructive' });
        return;
      }

      const csv = [
        Object.keys(response.data.logs[0]).join(','),
        ...response.data.logs.map((row: LogItem) =>
          Object.values(row).map((v) => {
            if (v === null || v === undefined) return '';
            const strVal = typeof v === 'object' ? JSON.stringify(v) : String(v);
            return `"${strVal.replace(/"/g, '""')}"`;
          }).join(',')
        ),
      ].join('\n');

      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'logs_export.csv';
      a.click();
      toast({ title: 'Download started' });
    } catch (err: any) {  // eslint-disable-line @typescript-eslint/no-explicit-any
      toast({ title: 'Download failed', variant: 'destructive' });
      console.log(err)
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <DashboardLayout title="LOGS" description="Monitor system logs across all services.">
      <ProcessingOverlay isVisible={isProcessing && logs.length === 0} title="Loading Logs" description="Fetching records..." />

      <div className="space-y-4">
        <AnimatePresence>
          {detailModal.isOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                onClick={() => setDetailModal((s) => ({ ...s, isOpen: false }))}
                className="absolute inset-0 bg-black/50 backdrop-blur-sm"
              />

              <motion.div
                initial={{ opacity: 0, scale: 0.98, y: 10 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.98, y: 10 }}
                transition={{ type: 'spring', duration: 0.25 }}
                className="relative z-10 w-full max-w-3xl"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="bg-white dark:bg-army-forest rounded-lg shadow-2xl border border-gray-200 dark:border-army-olive/30 overflow-hidden">
                  <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 dark:border-army-olive/20">
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white">
                      {detailModal.title}
                    </h3>
                    <button
                      onClick={() => setDetailModal((s) => ({ ...s, isOpen: false }))}
                      className="rounded-full p-1 hover:bg-gray-100 dark:hover:bg-army-olive/20 transition-colors"
                      aria-label="Close"
                    >
                      <X className="h-4 w-4 text-gray-500 dark:text-gray-300" />
                    </button>
                  </div>

                  <div className="px-5 py-4">
                    <div className="max-h-[70vh] overflow-auto rounded-md border border-gray-200 dark:border-army-olive/20 bg-gray-50 dark:bg-black/20 p-3">
                      <pre className="whitespace-pre-wrap break-words text-xs text-gray-800 dark:text-gray-100">
                        {detailModal.content}
                      </pre>
                    </div>
                  </div>
                </div>
              </motion.div>
            </div>
          )}
        </AnimatePresence>

        <motion.div
          className="bg-gradient-to-r from-army-olive/10 to-army-forest/10 dark:from-army-olive/30 dark:to-army-forest/30 backdrop-blur-sm rounded-lg px-6 py-3 border border-army-olive/20 dark:border-army-olive/40 shadow-md"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="bg-army-olive/20 dark:bg-army-olive/40 p-2 rounded-lg">
                <FileText className="w-5 h-5 text-army-olive" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-army-olive font-serif">System Logs</h1>
                <p className="text-xs text-army-steel">Track activity across all modules.</p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              {activeUsers !== null && (
                <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-army-olive/20 text-army-forest border border-army-olive/40 text-xs font-semibold">
                  <Users className="w-4 h-4" /> {activeUsers} Active Users (today)
                </div>
              )}
              {totalActiveUsers !== null && (
                <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-army-olive/20 text-army-forest border border-army-olive/40 text-xs font-semibold">
                  <Users className="w-4 h-4" /> {totalActiveUsers} Total Users
                </div>
              )}
            </div>
          </div>
        </motion.div>

        <Card className="p-4 bg-army-olive/10 dark:bg-army-olive/20 border-army-olive/30">
          <CardContent className="grid grid-cols-1 md:grid-cols-[repeat(3,_minmax(0,_1fr))_auto] gap-2 items-end">
            <div>
              <label className="text-sm font-semibold">Filter by Days</label>
              <Select value={days} onValueChange={setDays}>
                <SelectTrigger><SelectValue placeholder="Select days" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="5">Last 5 Days</SelectItem>
                  <SelectItem value="10">Last 10 Days</SelectItem>
                  <SelectItem value="30">Last 30 Days</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <label className="text-sm font-semibold">User</label>
              <Select
                value={selectedUsers[0] || 'all'}
                onValueChange={(val) => setSelectedUsers(val === 'all' ? [] : [val])}
              >
                <SelectTrigger><SelectValue placeholder="Select user" /></SelectTrigger>
                <SelectContent className="max-h-[300px]">
                  <div className="px-2 pb-1">
                    <input
                      value={userSearch}
                      onChange={(e) => setUserSearch(e.target.value)}
                      placeholder="Search users..."
                      className="w-full rounded-md border px-2 py-1 text-sm"
                    />
                  </div>
                  <SelectItem value="all">All Users</SelectItem>
                  {users
                    .filter((u) => u.toLowerCase().includes(userSearch.toLowerCase()))
                    .map((u) => <SelectItem key={u} value={u}>{u}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>

            <div>
              <label className="text-sm font-semibold">Service Name</label>
              <Select value={service} onValueChange={setService}>
                <SelectTrigger><SelectValue placeholder="Select service" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Services</SelectItem>
                  <SelectItem value="llm_chatbot">LLM Chatbot</SelectItem>
                  <SelectItem value="doc_query">Doc Query</SelectItem>
                  <SelectItem value="milbot">Milbot</SelectItem>
                  <SelectItem value="multi-language-translation">Multi-language-translation</SelectItem>
                  <SelectItem value="summariser">Summariser</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="flex gap-2 justify-end">
              <Button onClick={() => fetchData(1, 'filtered')} className="bg-army-olive text-white hover:bg-army-forest">
                Show Logs
              </Button>
              <Button onClick={downloadFilteredCSV} className="bg-army-olive text-white hover:bg-army-forest">
                Download CSV
              </Button>
            </div>
          </CardContent>
        </Card>

        <div className="border rounded-md border-army-olive/40 bg-card dark:bg-black/30 overflow-hidden relative">
          {isProcessing && logs.length > 0 && (
            <div className="absolute inset-0 bg-white/20 dark:bg-black/20 backdrop-blur-[1px] z-20 flex items-center justify-center">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-army-olive"></div>
            </div>
          )}

          {logs.length === 0 ? (
            <div className="p-4 text-center text-army-forest font-semibold">No logs found.</div>
          ) : (
            <>
              <div className="max-h-[500px] overflow-x-auto overflow-y-auto">
                <table className="w-full text-sm table-fixed">
                  <thead className="bg-army-olive/90 dark:bg-army-olive sticky top-0 z-10">
                    <tr>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[5%]">ID</th>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[10%]">User</th>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[10%]">Service</th>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[25%]">Prompt</th>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[30%]">Answer</th>
                      <th className="px-4 py-2 text-left font-semibold text-white w-[20%]">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {logs.map((log, i) => (
                      <tr key={i} className="border-b border-army-olive/30 hover:bg-army-olive/10">
                        <td className="px-4 py-2 truncate">{log.id}</td>
                        <td className="px-4 py-2 truncate">{log.user_id}</td>
                        <td className="px-4 py-2 truncate">{log.service_name}</td>
                        <td
                          className="px-4 py-2 break-words overflow-wrap-anywhere text-xs cursor-pointer align-top"
                          onClick={() => {
                            const prompt =
                              typeof log.request === 'object' && log.request !== null
                                ? (log.request as any).prompt ?? log.request // eslint-disable-line @typescript-eslint/no-explicit-any
                                : log.request;
                            setDetailModal({
                              isOpen: true,
                              title: `Prompt • Log #${log.id}`,
                              content: toDisplayString(prompt),
                            });
                          }}
                        >
                          <div className="max-h-[72px] overflow-hidden">
                            <span className="hover:underline underline-offset-2">
                              {formatTextPreview(
                                typeof log.request === 'object' && log.request !== null
                                  ? (log.request as any).prompt || log.request // eslint-disable-line @typescript-eslint/no-explicit-any
                                  : log.request
                              )}
                            </span>
                          </div>
                        </td>
                        <td
                          className="px-4 py-2 break-words overflow-wrap-anywhere text-xs cursor-pointer align-top"
                          onClick={() => {
                            const answer =
                              typeof log.response === 'object' && log.response !== null
                                ? (log.response as any).answer ?? log.response // eslint-disable-line @typescript-eslint/no-explicit-any
                                : log.response;
                            setDetailModal({
                              isOpen: true,
                              title: `Answer • Log #${log.id}`,
                              content: toDisplayString(answer),
                            });
                          }}
                        >
                          <div className="max-h-[72px] overflow-hidden">
                            <span className="hover:underline underline-offset-2">
                              {formatTextPreview(
                                typeof log.response === 'object' && log.response !== null
                                  ? (log.response as any).answer || log.response // eslint-disable-line @typescript-eslint/no-explicit-any
                                  : log.response
                              )}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-2 truncate text-[11px]">{log.timestamp}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="bg-army-olive/5 border-t border-army-olive/20 px-4 py-3 flex items-center justify-between">
                <div className="text-xs font-semibold text-army-steel">
                  Page <span className="text-army-olive">{currentPage}</span> —
                  <span className="ml-1 uppercase text-[10px]">{viewMode === 'all' ? 'All Logs' : 'Filtered'}</span>
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 border-army-olive/30 text-army-olive"
                    disabled={currentPage === 1 || isProcessing}
                    onClick={() => fetchData(currentPage - 1)}
                  >
                    <ChevronLeft className="w-4 h-4 mr-1" /> Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 border-army-olive/30 text-army-olive"
                    disabled={logs.length < LIMIT || isProcessing}
                    onClick={() => fetchData(currentPage + 1)}
                  >
                    Next <ChevronRight className="w-4 h-4 ml-1" />
                  </Button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}