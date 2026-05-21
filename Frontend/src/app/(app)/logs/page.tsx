'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { motion } from 'framer-motion';
import axios from 'axios';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Button } from '@/Components/UI/Button';
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/Components/UI/Selects';
import { FileText, Users, ChevronLeft, ChevronRight, Download } from 'lucide-react';
import { toast } from '@/Hooks/useToast';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import Autocomplete from '@/Components/UI/Autocomplete';
import {
  getLogs,
  getAllUsersLogger,
  getActiveUsers,
  getTotalActiveUsers
} from '@/lib/constants';
import { useUserStore } from '@/lib/stores/userStore';
import { useRouter } from 'next/navigation';
import { AnimatePresence } from 'framer-motion';
import { X } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';

interface LogRequest {
  prompt?: string;
  [key: string]: unknown;
}

interface LogResponse {
  answer?: string;
  [key: string]: unknown;
}

interface LogItem {
  id: number;
  user_id: string;
  service_name: string;
  request?: LogRequest | string;
  response?: LogResponse | string;
  timestamp: string;
}

const SERVICE_DISPLAY_NAMES: Record<string, string> = {
  soc_simple: 'SOC',
  doc_generator: 'SOC for Procurement',
};

export default function LogsPage() {
  const router = useRouter();
  const { role } = useUserStore();

  const [logs, setLogs] = useState<LogItem[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);

  const [days, setDays] = useState('5');
  const [service, setService] = useState<string | 'all'>('all');
  const [users, setUsers] = useState<string[]>([]);
  const [selectedUsers, setSelectedUsers] = useState<string[]>([]);
  const [userSearchQuery, setUserSearchQuery] = useState('');
  const [userFilterLabel, setUserFilterLabel] = useState('');

  const clearUserFilter = () => {
    setSelectedUsers([]);
    setUserFilterLabel('');
    setUserSearchQuery('');
  };

  const applyAllMatchingUsers = (matchedUsers: string[], query: string) => {
    if (matchedUsers.length === 0) {
      toast({
        title: 'No matching users',
        description: `No users contain "${query}"`,
        variant: 'destructive',
      });
      return;
    }
    setSelectedUsers(matchedUsers);
    setUserFilterLabel(
      matchedUsers.length === 1
        ? matchedUsers[0]
        : `${matchedUsers.length} users (${query})`
    );
    setUserSearchQuery('');
    toast({
      title: 'User filter applied',
      description: `Showing logs for ${matchedUsers.length} user${matchedUsers.length === 1 ? '' : 's'} matching "${query}"`,
    });
  };

  const selectSingleUser = (email: string) => {
    if (!email) {
      clearUserFilter();
      return;
    }
    setSelectedUsers([email]);
    setUserFilterLabel(email);
    setUserSearchQuery('');
  };

  const [activeUsers, setActiveUsers] = useState<number>(0);
  const [totalActiveUsers, setTotalActiveUsers] = useState<number>(0);

  const [currentPage, setCurrentPage] = useState(1);
  const [limit, setLimit] = useState(20);

  const [detailModal, setDetailModal] = useState<{
    isOpen: boolean;
    title: string;
    content: string;
    serviceName: string;
  }>({
    isOpen: false,
    title: '',
    content: '',
    serviceName: '',
  });

  const MARKDOWN_SERVICES = ['milbot', 'doc_query', 'llm_chatbot', 'ppt_generator', 'ocr', 'doc_generator', 'soc_simple', 'service_letter', 'reply_letter', 'ekam_analytics_upload', 'ekam_analytics_ask'];

  const initialLoadDone = useRef(false);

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

  const getServiceDisplayName = (serviceName: string) => {
    return SERVICE_DISPLAY_NAMES[serviceName] ?? serviceName;
  };

  const fetchData = useCallback(async (page: number, limitOverride?: number) => {
    setIsProcessing(true);
    const activeLimit = limitOverride || limit;
    const offset = (page - 1) * activeLimit;

    try {
      const serviceArray = service === 'all' ? [] : [service];
      const userArray = selectedUsers.length ? selectedUsers : [];
      const response = await axios.get(getLogs, {
        params: { days, service: serviceArray, users: userArray, limit: activeLimit, offset: offset },
        paramsSerializer: (params) => serializeParams(params),
      });

      const fetchedLogs = response.data.logs || [];

      if (page > 1 && fetchedLogs.length === 0) {
        return;
      }

      setLogs(fetchedLogs);
      setCurrentPage(page);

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
  }, [days, service, selectedUsers, limit]);

  useEffect(() => {
    if (role === undefined) return;
    if (role !== 'admin') {
      router.push('/dashboard');
    }
  }, [role, router]);

  useEffect(() => {
    fetchData(1);
    initialLoadDone.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!initialLoadDone.current) return;
    const timer = setTimeout(() => {
      fetchData(1);
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days, service, selectedUsers]);

  useEffect(() => {
    fetchUsers();
    fetchActiveUsers();
    fetchTotalActiveUsers();
  }, []);

  const fetchUsers = async () => {
    try {
      const response = await axios.get(getAllUsersLogger);
      if (response.data.users) setUsers(response.data.users);
    } catch (err: unknown) {
      console.error("User fetch error", err);
    }
  };

  const fetchActiveUsers = async () => {
    try {
      const response = await axios.get(getActiveUsers);
      setActiveUsers(response.data?.count ?? 0);
    } catch { setActiveUsers(0); }
  };

  const fetchTotalActiveUsers = async () => {
    try {
      const response = await axios.get(getTotalActiveUsers);
      setTotalActiveUsers(response.data?.count ?? 0);
    } catch { setTotalActiveUsers(0); }
  };

  const downloadFilteredCSV = async () => {
    setIsProcessing(true);
    try {
      const serviceArray = service === 'all' ? [] : [service];
      const userArray = selectedUsers.length ? selectedUsers : [];
      const response = await axios.get(getLogs, {
        params: { days, service: serviceArray, users: userArray, paginate: false },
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
    } catch (err: unknown) {
      console.error('CSV download error', err);
      toast({ title: 'Download failed', variant: 'destructive' });
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <DashboardLayout title="LOGS" description="Monitor system logs across all services.">
      <ProcessingOverlay isVisible={isProcessing && logs.length === 0} title="Loading Logs" description="Fetching records..." />

      <div className="flex flex-col gap-2 max-h-[calc(100vh-7rem)] min-h-0 overflow-hidden">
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
                      {MARKDOWN_SERVICES.includes(detailModal.serviceName) ? (
                        <div className="markdown-content prose prose-sm max-w-none dark:prose-invert text-gray-800 dark:text-gray-100">
                          <ReactMarkdown
                            remarkPlugins={[remarkGfm]}
                            rehypePlugins={[rehypeRaw]}
                            components={{
                              table: ({ children }) => (
                                <table className="w-full border-collapse border border-gray-300 dark:border-army-olive/40 my-3 text-xs">
                                  {children}
                                </table>
                              ),
                              thead: ({ children }) => (
                                <thead className="bg-gray-100 dark:bg-army-olive/20">
                                  {children}
                                </thead>
                              ),
                              th: ({ children }) => (
                                <th className="border border-gray-300 dark:border-army-olive/40 px-3 py-2 text-left font-semibold text-gray-900 dark:text-gray-100">
                                  {children}
                                </th>
                              ),
                              td: ({ children }) => (
                                <td className="border border-gray-300 dark:border-army-olive/40 px-3 py-2 text-gray-700 dark:text-gray-200">
                                  {children}
                                </td>
                              ),
                              tr: ({ children }) => (
                                <tr className="even:bg-gray-50 dark:even:bg-army-olive/10">
                                  {children}
                                </tr>
                              ),
                            }}
                          >
                            {detailModal.content}
                          </ReactMarkdown>
                        </div>
                      ) : (
                        <pre className="whitespace-pre-wrap break-words text-xs text-gray-800 dark:text-gray-100">
                          {detailModal.content}
                        </pre>
                      )}
                    </div>
                  </div>
                </div>
              </motion.div>
            </div>
          )}
        </AnimatePresence>

        {/* Header bar with title, stats, and utility controls */}
        <motion.div
          className="shrink-0 bg-gradient-to-r from-army-olive/10 to-army-forest/10 dark:from-army-olive/30 dark:to-army-forest/30 backdrop-blur-sm rounded-lg px-6 py-3 border border-army-olive/20 dark:border-army-olive/40 shadow-md"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div className="flex items-center gap-3">
              <div className="bg-army-olive/20 dark:bg-army-olive/40 p-2 rounded-lg">
                <FileText className="w-5 h-5 text-army-olive" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-army-olive font-serif">System Logs</h1>
                <p className="text-xs text-army-steel">Track activity across all modules.</p>
              </div>
            </div>

            <div className="flex items-center gap-4 flex-wrap justify-end">
              <div className="flex items-center gap-2">
                <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-army-olive/20 text-army-forest border border-army-olive/40 text-xs font-semibold">
                  <Users className="w-4 h-4" /> {activeUsers} Active Users (today)
                </div>
                <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-army-olive/20 text-army-forest border border-army-olive/40 text-xs font-semibold">
                  <Users className="w-4 h-4" /> {totalActiveUsers} Total Users
                </div>
              </div>
            </div>
          </div>
        </motion.div>

        {/* Table with inline header filters */}
        <div className="flex flex-col flex-1 min-h-0 border rounded-md border-army-olive/40 bg-card dark:bg-black/30 relative">
          {isProcessing && logs.length > 0 && (
            <div className="absolute inset-0 bg-white/20 dark:bg-black/20 backdrop-blur-[1px] z-20 flex items-center justify-center">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-army-olive"></div>
            </div>
          )}

          <div className="flex-1 min-h-0 overflow-x-auto overflow-y-auto">
            <table className="w-full text-sm table-fixed">
              <thead className="bg-army-olive/90 dark:bg-army-olive sticky top-0 z-10">
                <tr>
                  <th className="px-4 py-2 text-left font-semibold text-white w-[5%]">ID</th>
                  <th className="px-2 py-2 text-left font-semibold text-white w-[12%]">
                    <Autocomplete
                      options={users}
                      value={userFilterLabel}
                      query={userSearchQuery}
                      onQueryChange={setUserSearchQuery}
                      onChange={selectSingleUser}
                      onApplyAllMatching={(matched) =>
                        applyAllMatchingUsers(matched, userSearchQuery.trim())
                      }
                      hasActiveFilter={selectedUsers.length > 0}
                      applyAllMatchingLabel={(count) =>
                        `View logs for all ${count} matching user${count === 1 ? '' : 's'}`
                      }
                      placeholder="All Users"
                      emptyMessage="No users match your search"
                      className="!w-full [&_svg]:text-white/80 [&_.absolute]:text-popover-foreground"
                      inputClassName="!h-7 !py-0 !text-xs !bg-transparent !border-white/40 !text-white placeholder:text-white !placeholder:opacity-100 !shadow-xs"
                      dropdownMaxHeight="min(240px, 45vh)"
                      largeListThreshold={50}
                      maxRenderedOptions={150}
                    />
                  </th>
                  <th className="px-2 py-2 text-left font-semibold text-white w-[12%]">
                    <Select value={service} onValueChange={setService}>
                      <SelectTrigger className="!h-7 text-xs !w-full bg-transparent border-white/40 text-white shadow-xs [&_svg]:text-white/80">
                        <SelectValue placeholder="All Services" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="all">All Services</SelectItem>
                        <SelectItem value="llm_chatbot">LLM Chatbot</SelectItem>
                        <SelectItem value="doc_query">Doc Query</SelectItem>
                        <SelectItem value="milbot">Milbot</SelectItem>
                        <SelectItem value="multi-language-translation">Translation</SelectItem>
                        <SelectItem value="summariser">Summariser</SelectItem>
                        <SelectItem value="ppt_generator">PPT Generator</SelectItem>
                        <SelectItem value="ocr">OCR</SelectItem>
                        <SelectItem value="doc_generator">SOC for Procurement</SelectItem>
                        <SelectItem value="soc_simple">SOC</SelectItem>
                        <SelectItem value="service_letter">Service Letter</SelectItem>
                        <SelectItem value="reply_letter">Reply Letter</SelectItem>
                        <SelectItem value="ekam_analytics_upload">Analytics Upload</SelectItem>
                        <SelectItem value="ekam_analytics_ask">Analytics Ask</SelectItem>
                      </SelectContent>
                    </Select>
                  </th>
                  <th className="px-4 py-2 text-left font-semibold text-white w-[27%]">Prompt</th>
                  <th className="px-4 py-2 text-left font-semibold text-white w-[32%]">Answer</th>
                  <th className="px-2 py-2 text-left font-semibold text-white w-[12%]">
                    <Select value={days} onValueChange={setDays}>
                      <SelectTrigger className="!h-7 text-xs !w-full bg-transparent border-white/40 text-white shadow-xs [&_svg]:text-white/80">
                        <SelectValue placeholder="Last 5 Days" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="5">Last 5 Days</SelectItem>
                        <SelectItem value="10">Last 10 Days</SelectItem>
                        <SelectItem value="30">Last 30 Days</SelectItem>
                      </SelectContent>
                    </Select>
                  </th>
                </tr>
              </thead>
              <tbody>
                {logs.length === 0 && !isProcessing ? (
                  <tr>
                    <td colSpan={6} className="p-8 text-center text-army-forest font-semibold">
                      No logs found.
                    </td>
                  </tr>
                ) : (
                  logs.map((log, i) => (
                    <tr key={i} className="border-b border-army-olive/30 hover:bg-army-olive/10">
                      <td className="px-4 py-2 truncate">{log.id}</td>
                      <td className="px-4 py-2 truncate">{log.user_id}</td>
                      <td className="px-4 py-2 truncate">{getServiceDisplayName(log.service_name)}</td>
                      <td
                        className="px-4 py-2 break-words overflow-wrap-anywhere text-xs cursor-pointer align-top"
                        onClick={() => {
                          const prompt =
                            typeof log.request === 'object' && log.request !== null
                              ? (log.request as LogRequest).prompt ?? log.request
                              : log.request;
                          setDetailModal({
                            isOpen: true,
                            title: `Prompt • Log #${log.id}`,
                            content: toDisplayString(prompt),
                            serviceName: log.service_name,
                          });
                        }}
                      >
                        <div className="max-h-[72px] overflow-hidden">
                          <span className="hover:underline underline-offset-2">
                            {formatTextPreview(
                              typeof log.request === 'object' && log.request !== null
                                ? (log.request as LogRequest).prompt || log.request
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
                              ? (log.response as LogResponse).answer ?? log.response
                              : log.response;
                          setDetailModal({
                            isOpen: true,
                            title: `Answer • Log #${log.id}`,
                            content: toDisplayString(answer),
                            serviceName: log.service_name,
                          });
                        }}
                      >
                        <div className="max-h-[72px] overflow-hidden">
                          <span className="hover:underline underline-offset-2">
                            {formatTextPreview(
                              typeof log.response === 'object' && log.response !== null
                                ? (log.response as LogResponse).answer || log.response
                                : log.response
                            )}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-2 truncate text-[11px]">{log.timestamp}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="shrink-0 bg-army-olive/5 border-t border-army-olive/20 px-4 py-3 grid grid-cols-3 items-center">
            {/* Left: Page info */}
            <div className="text-xs font-semibold text-army-steel">
              Page <span className="text-army-olive">{currentPage}</span> —
              <span className="ml-1 uppercase text-[10px]">
                {service !== 'all' || selectedUsers.length > 0
                  ? selectedUsers.length > 1
                    ? `Filtered · ${selectedUsers.length} users · ${days}d`
                    : `Filtered · ${days}d`
                  : `Last ${days} days`}
              </span>
            </div>

            <div className="flex items-center justify-center gap-6">
              <div className="flex items-center gap-1.5 whitespace-nowrap">
                <span className="text-[10px] font-bold text-army-steel uppercase">Logs Per Page:</span>
                <Select
                  value={limit.toString()}
                  onValueChange={(val) => {
                    const newLimit = parseInt(val);
                    setLimit(newLimit);
                    fetchData(1, newLimit);
                  }}
                >
                  <SelectTrigger className="h-8 text-xs min-w-[70px] border-army-olive/30 shadow-sm bg-white/50 dark:bg-black/20">
                    <SelectValue placeholder="20" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="10">10</SelectItem>
                    <SelectItem value="20">20</SelectItem>
                    <SelectItem value="50">50</SelectItem>
                    <SelectItem value="100">100</SelectItem>
                    <SelectItem value="200">200</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <Button
                onClick={downloadFilteredCSV}
                variant="outline"
                size="sm"
                className="h-8 border-army-olive/40 text-army-olive hover:bg-army-olive hover:text-white transition-all gap-1.5 px-4 font-semibold text-xs"
              >
                <Download className="w-3.5 h-3.5" />
                Download CSV
              </Button>
            </div>

            {/* Right: Navigation */}
            <div className="flex gap-2 justify-end">
              <Button
                variant="outline"
                size="sm"
                className="h-8 border-army-olive/30 text-army-olive font-semibold"
                disabled={currentPage === 1 || isProcessing}
                onClick={() => fetchData(currentPage - 1)}
              >
                <ChevronLeft className="w-4 h-4 mr-1" /> Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-8 border-army-olive/30 text-army-olive font-semibold"
                disabled={logs.length < limit || isProcessing}
                onClick={() => fetchData(currentPage + 1)}
              >
                Next <ChevronRight className="w-4 h-4 ml-1" />
              </Button>
            </div>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}