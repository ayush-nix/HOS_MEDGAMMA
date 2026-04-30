'use client';

import React, { useEffect, useState, useRef } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { MessageSquare, ChevronDown, ChevronUp, Download, ChevronLeft, ChevronRight } from 'lucide-react';
import FeedbackReplyBox from '@/Components/UI/FeedbackReplyBox';
import { toast } from '@/Hooks/useToast';
import { getFeedback, updateFeedback, updateFeedbackStatus, downloadAttachment } from '@/lib/constants';
import { Button } from '@/Components/UI/Button';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import { useUserStore } from '@/lib/stores/userStore';
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/Components/UI/Selects';
import { useRouter } from 'next/navigation';

interface Attachment {
  filename: string;
  stored_filename: string;
  content_type: string;
}

interface ConversationMessage {
  sender: 'user' | 'admin';
  message: string;
  timestamp: string;
  attachments?: Attachment[];
}

interface FeedbackItem {
  id: number;
  user_id: string;
  service_name: string;
  message: string;
  status: string;
  conversation: ConversationMessage[];
  created_at: string;
}

export default function FeedbackPage() {
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [service, setService] = useState<'all' | string>('all');
  const [status, setStatus] = useState<'all' | string>('all');
  const [currentPage, setCurrentPage] = useState(1);
  const [limit, setLimit] = useState(20);
  const [expandedRows, setExpandedRows] = useState<Set<number>>(new Set());
  const [editingFeedback, setEditingFeedback] = useState<{
    id: number;
    status: string;
    reply: string;
    files: File[];
  } | null>(null);
  const [statusChangeDialog, setStatusChangeDialog] = useState<{
    isOpen: boolean;
    feedbackId: number;
    currentStatus: string;
    newStatus: string;
  }>({
    isOpen: false,
    feedbackId: 0,
    currentStatus: '',
    newStatus: '',
  });
  const { role } = useUserStore();
  const textareaRefs = useRef<Record<number, HTMLTextAreaElement | null>>({});
  const scrollContainerRefs = useRef<Record<number, HTMLDivElement | null>>({});

  const router = useRouter();

  useEffect(() => {
    if (role === undefined) return;

    if (role !== 'admin') {
      router.push('/dashboard');
    }
  }, [role, router]);

  useEffect(() => {
    fetchFeedback(1, 'all', 'all');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchFeedback = async (
    page: number = 1,
    selectedService: string = service,
    selectedStatus: string = status,
    limitOverride?: number
  ) => {
    setIsProcessing(true);
    const activeLimit = limitOverride || limit;
    const offset = (page - 1) * activeLimit;
    try {
      const params: Record<string, string | number> = {
        limit: activeLimit,
        offset: offset
      };
      if (selectedService !== 'all') {
        params.service = selectedService;
      }
      if (selectedStatus !== 'all') {
        params.status = selectedStatus;
      }

      const response = await axios.get(getFeedback, { params });

      const fetchedFeedback = response.data.feedback || [];
      if (page > 1 && fetchedFeedback.length === 0) {
        setIsProcessing(false);
        return;
      }

      setFeedback(fetchedFeedback);
      setCurrentPage(page);
    } catch (err: unknown) {
      const error = err as { message?: string };
      toast({
        title: 'Error fetching feedback',
        description: error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const toggleRow = (id: number) => {
    const newExpanded = new Set(expandedRows);
    const wasExpanded = newExpanded.has(id);

    if (wasExpanded) {
      // Collapse if already expanded
      newExpanded.delete(id);
    } else {
      // Collapse all others and expand only this one
      newExpanded.clear();
      newExpanded.add(id);
    }
    setExpandedRows(newExpanded);

    // Focus textarea and scroll to bottom when expanding
    if (!wasExpanded) {
      setTimeout(() => {
        const textarea = textareaRefs.current[id];
        const scrollContainer = scrollContainerRefs.current[id];
        if (textarea) {
          textarea.focus();
        }
        if (scrollContainer) {
          scrollContainer.scrollTop = scrollContainer.scrollHeight;
        }
      }, 100);
    }
  };

  const handleStatusChange = (id: number, newStatus: string) => {
    const currentFeedback = feedback.find((f) => f.id === id);
    if (!currentFeedback) return;

    // Validate status transition
    const currentStatus = currentFeedback.status || 'Received';
    const allowedOptions = getAllowedStatusOptions(currentStatus);
    if (!allowedOptions.includes(newStatus)) {
      toast({
        title: 'Invalid status transition',
        description: `Cannot change status from "${currentStatus}" to "${newStatus}".`,
        variant: 'destructive',
      });
      return;
    }

    // If status is the same, don't show dialog
    if (currentStatus === newStatus) {
      return;
    }

    // Show confirmation dialog
    setStatusChangeDialog({
      isOpen: true,
      feedbackId: id,
      currentStatus,
      newStatus,
    });
  };

  const confirmStatusChange = async () => {
    setIsProcessing(true);
    try {
      const formData = new FormData();
      formData.append('status', statusChangeDialog.newStatus);

      await axios.put(updateFeedbackStatus(statusChangeDialog.feedbackId), formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      toast({
        title: 'Status updated',
        description: `Feedback status changed to "${statusChangeDialog.newStatus}".`,
      });

      setStatusChangeDialog({ isOpen: false, feedbackId: 0, currentStatus: '', newStatus: '' });
      fetchFeedback(currentPage, service, status);
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } }; message?: string };
      toast({
        title: 'Error updating status',
        description: error?.response?.data?.detail || error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleReplyChange = (id: number, reply: string) => {
    setEditingFeedback({
      id,
      // Keep current status unless user explicitly changes it
      status: editingFeedback?.id === id ? editingFeedback.status : (feedback.find((f) => f.id === id)?.status || 'Received'),
      reply,
      files: editingFeedback?.id === id ? editingFeedback.files : [],
    });
  };

  const handleFileChange = (id: number, files: FileList | null) => {
    if (!files) return;
    const fileArray = Array.from(files);
    setEditingFeedback({
      id,
      status: editingFeedback?.id === id ? editingFeedback.status : (feedback.find((f) => f.id === id)?.status || 'Received'),
      reply: editingFeedback?.id === id ? editingFeedback.reply : '',
      files: fileArray,
    });
  };

  const removeFile = (id: number, index: number) => {
    if (!editingFeedback || editingFeedback.id !== id) return;
    const newFiles = [...editingFeedback.files];
    newFiles.splice(index, 1);
    setEditingFeedback({
      ...editingFeedback,
      files: newFiles,
    });
  };

  const getAllowedStatusOptions = (currentStatus: string) => {
    const s = (currentStatus || 'Received').trim();
    if (s === 'In Progress') return ['In Progress', 'Resolved'];
    if (s === 'Received') return ['Received', 'In Progress', 'Resolved'];
    if (s === 'Resolved') return ['Resolved'];
    return ['Received', 'In Progress', 'Resolved'];
  };

  const getDisplayTimestamp = (fb: FeedbackItem) => {
    // If there are conversation messages, use the last message timestamp
    if (fb.conversation && fb.conversation.length > 0) {
      const lastMessage = fb.conversation[fb.conversation.length - 1];
      return lastMessage.timestamp;
    }
    // Otherwise, use the created_at timestamp
    return fb.created_at;
  };

  const formatTimestamp = (timestamp: string) => {
    try {
      const date = new Date(timestamp.replace(' ', 'T'));
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      const diffHours = Math.floor(diffMs / 3600000);
      const diffDays = Math.floor(diffMs / 86400000);

      let relativeTime = '';
      if (diffMins < 1) {
        relativeTime = 'Just now';
      } else if (diffMins < 60) {
        relativeTime = `${diffMins} ${diffMins === 1 ? 'minute' : 'minutes'} ago`;
      } else if (diffHours < 24) {
        relativeTime = `${diffHours} ${diffHours === 1 ? 'hour' : 'hours'} ago`;
      } else if (diffDays < 7) {
        relativeTime = `${diffDays} ${diffDays === 1 ? 'day' : 'days'} ago`;
      } else {
        relativeTime = '';
      }

      // Format date as dd-mm-yy
      const day = String(date.getDate()).padStart(2, '0');
      const month = String(date.getMonth() + 1).padStart(2, '0');
      const year = String(date.getFullYear()).slice(-2);
      const formattedDate = `${day}-${month}-${year}`;

      return relativeTime ? `${relativeTime} • ${formattedDate}` : formattedDate;
    } catch {
      return timestamp;
    }
  };

  const saveFeedback = async (id: number) => {
    if (!editingFeedback || editingFeedback.id !== id) return;
    if (!editingFeedback.reply.trim() && editingFeedback.files.length === 0) {
      toast({
        title: 'Reply or file required',
        description: 'Please enter a reply message or attach a file.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    try {
      const formData = new FormData();
      formData.append('status', editingFeedback.status);
      formData.append('message', editingFeedback.reply || '');

      // Add files if any
      if (editingFeedback.files.length > 0) {
        editingFeedback.files.forEach((file) => {
          formData.append('files', file);
        });
      }

      await axios.put(updateFeedback(id), formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      toast({
        title: 'Feedback updated',
        description: 'Status and reply saved successfully.',
      });

      setEditingFeedback(null);
      fetchFeedback(currentPage, service, status);
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } }; message?: string };
      toast({
        title: 'Error updating feedback',
        description: error?.response?.data?.detail || error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const sendReply = async (id: number) => {
    // Convenience wrapper for Enter-to-send
    await saveFeedback(id);
  };

  const downloadFeedbackCSV = async () => {
    setIsProcessing(true);
    try {
      const params: Record<string, string> = {};
      if (service !== 'all') {
        params.service = service;
      }
      if (status !== 'all') {
        params.status = status;
      }

      const response = await axios.get(getFeedback, { params });

      const rows = response.data.feedback || [];

      if (!rows.length) {
        toast({
          title: 'No feedback to download',
          variant: 'destructive',
        });
        return;
      }

      const csv = [
        // Header row
        ['ID', 'User ID', 'Service', 'Message', 'Status', 'Created At'].join(','),
        // Data rows
        ...rows.map((row: FeedbackItem) =>
          [
            row.id,
            row.user_id,
            row.service_name,
            `"${(row.message || '').replace(/"/g, '""')}"`,
            row.status,
            row.created_at,
          ].join(',')
        ),
      ].join('\n');

      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);

      const a = document.createElement('a');
      a.href = url;
      const filenameParts = ['feedback'];
      if (service !== 'all') filenameParts.push(service);
      if (status !== 'all') filenameParts.push(status.toLowerCase().replace(' ', '_'));
      a.download = `${filenameParts.join('_')}.csv`;
      a.click();

      toast({
        title: 'Download started',
        description: 'Feedback CSV is being downloaded.',
      });
    } catch (err: unknown) {
      const error = err as { message?: string };
      toast({
        title: 'Error downloading CSV',
        description: error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <DashboardLayout
      title="FEEDBACK"
      description="View and respond to user feedback across services."
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Loading Feedback"
        description="Fetching feedback from the server..."
      />

      <div className="space-y-4 h-[calc(100vh-110px)] flex flex-col overflow-hidden">
        <motion.div
          className="bg-gradient-to-r from-army-olive/10 to-army-forest/10
                     dark:from-army-olive/30 dark:to-army-forest/30
                     backdrop-blur-sm rounded-lg px-6 py-3
                     border border-army-olive/20 dark:border-army-olive/40
                     shadow-md"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center gap-3">
            <div className="bg-army-olive/20 dark:bg-army-olive/40 p-2 rounded-lg">
              <MessageSquare className="w-5 h-5 text-army-olive" />
            </div>

            <div>
              <h1 className="text-xl font-bold text-army-olive font-serif">
                User Feedback
              </h1>
              <p className="text-xs text-army-steel">
                View and respond to user feedback. Click on a row to see conversation thread.
              </p>
            </div>
          </div>
        </motion.div>

        <div className="flex items-end gap-2">
          <div className="w-64">
            <label className="text-sm font-semibold">Service Name</label>
            <Select value={service} onValueChange={setService}>
              <SelectTrigger>
                <SelectValue placeholder="Select service" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Services</SelectItem>
                <SelectItem value="general">General</SelectItem>
                <SelectItem value="llm_chatbot">LLM Chatbot</SelectItem>
                <SelectItem value="doc_query">Doc Query</SelectItem>
                <SelectItem value="sop_compendium">SOP Compendium</SelectItem>
                <SelectItem value="milbot">Milbot</SelectItem>
                <SelectItem value="ppt_generator">PPT Generator</SelectItem>
                <SelectItem value="doc_generator">Document Generator</SelectItem>
                <SelectItem value="summariser">Summariser</SelectItem>
                <SelectItem value="ocr">OCR</SelectItem>
                <SelectItem value="stt">Speech to Text</SelectItem>
                <SelectItem value="tts">Text to Speech</SelectItem>
                <SelectItem value="mlt">Multi Language Translation</SelectItem>
                <SelectItem value="utilities">Utilities</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="w-48">
            <label className="text-sm font-semibold">Status</label>
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger>
                <SelectValue placeholder="Select status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="Received">Received</SelectItem>
                <SelectItem value="In Progress">In Progress</SelectItem>
                <SelectItem value="Resolved">Resolved</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <Button
            onClick={() => { setCurrentPage(1); fetchFeedback(1, service, status); }}
            className="bg-army-olive text-white hover:bg-army-forest"
          >
            Show Feedback
          </Button>

          <Button
            onClick={downloadFeedbackCSV}
            className="bg-army-olive text-white hover:bg-army-forest"
          >
            Export CSV
          </Button>
        </div>

        <div className="border rounded-md border-army-olive/40 bg-card dark:bg-black/30 flex-1 min-h-0 flex flex-col">
          {feedback.length === 0 ? (
            <div className="p-4 text-center text-army-forest font-semibold">
              No feedback available.
            </div>
          ) : (
            <div className="flex-1 min-h-0 overflow-x-auto overflow-y-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-army-olive/90 dark:bg-army-olive sticky top-0 z-10">
                  <tr>
                    <th className="px-4 py-2 text-left font-semibold text-white w-12"></th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      ID
                    </th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      User
                    </th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      Service
                    </th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      Message
                    </th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      Status
                    </th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      Timestamp
                    </th>
                  </tr>
                </thead>

                <tbody>
                  {feedback.map((fb) => {
                    const isExpanded = expandedRows.has(fb.id);
                    const isEditing = editingFeedback?.id === fb.id;
                    const conversation = fb.conversation || [];

                    return (
                      <React.Fragment key={fb.id}>
                        <tr
                          className="border-b border-army-olive/30 hover:bg-army-olive/10 cursor-pointer"
                          onClick={() => toggleRow(fb.id)}
                        >
                          <td className="px-4 py-2">
                            {isExpanded ? (
                              <ChevronUp className="w-4 h-4" />
                            ) : (
                              <ChevronDown className="w-4 h-4" />
                            )}
                          </td>
                          <td className="px-4 py-2">{fb.id}</td>
                          <td className="px-4 py-2">{fb.user_id}</td>
                          <td className="px-4 py-2">{fb.service_name}</td>
                          <td className="px-4 py-2 max-w-xs truncate" title={fb.message}>
                            {fb.message}
                          </td>
                          <td className="px-4 py-2" onClick={(e) => e.stopPropagation()}>
                            <Select
                              value={fb.status}
                              onValueChange={(value) => handleStatusChange(fb.id, value)}
                            >
                              <SelectTrigger className="h-7 text-xs w-32">
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                {getAllowedStatusOptions(fb.status).map((opt) => (
                                  <SelectItem key={opt} value={opt}>
                                    {opt}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </td>
                          <td className="px-4 py-2">{formatTimestamp(getDisplayTimestamp(fb))}</td>
                        </tr>
                        {isExpanded && (
                          <tr key={`${fb.id}-expanded`}>
                            <td colSpan={7} className="px-4 py-4 bg-army-olive/5">
                              <div
                                ref={(el) => { scrollContainerRefs.current[fb.id] = el; }}
                                className="space-y-4 max-h-[420px] overflow-y-auto pr-2 scrollbar-thin scrollbar-thumb-army-olive/40 scrollbar-track-transparent"
                              >
                                {/* Original Message */}
                                <div className="border-l-4 border-blue-500 pl-4">
                                  <div className="flex items-center gap-2 mb-1">
                                    <span className="font-semibold text-blue-700 dark:text-blue-300">
                                      User
                                    </span>
                                    <span className="text-xs text-gray-500">
                                      {formatTimestamp(fb.created_at)}
                                    </span>
                                  </div>
                                  <p className="text-sm whitespace-pre-wrap">{fb.message}</p>
                                  {/* Show attachments from first conversation message if it exists and has attachments */}
                                  {conversation.length > 0 && conversation[0].sender === 'user' && conversation[0].attachments && conversation[0].attachments.length > 0 && (
                                    <div className="mt-2 space-y-1">
                                      {conversation[0].attachments.map((att, attIdx) => (
                                        <a
                                          key={attIdx}
                                          href={downloadAttachment(fb.id, att.stored_filename)}
                                          download={att.filename}
                                          className="flex items-center gap-2 text-xs text-blue-600 dark:text-blue-400 hover:underline"
                                          onClick={(e) => e.stopPropagation()}
                                        >
                                          <Download className="w-3 h-3" />
                                          <span>{att.filename}</span>
                                        </a>
                                      ))}
                                    </div>
                                  )}
                                </div>

                                {/* Conversation Thread - Skip first message if it's the original with attachments */}
                                {conversation
                                  .map((msg, originalIdx) => ({ msg, originalIdx }))
                                  .filter(({ msg, originalIdx }) => !(originalIdx === 0 && msg.sender === 'user' && msg.attachments))
                                  .map(({ msg, originalIdx }) => (
                                    <div
                                      key={`${originalIdx}-${msg.timestamp}-${msg.sender}`}
                                      className={`border-l-4 pl-4 ${msg.sender === 'admin'
                                          ? 'border-green-500'
                                          : 'border-blue-500'
                                        }`}
                                    >
                                      <div className="flex items-center gap-2 mb-1">
                                        <span
                                          className={`font-semibold ${msg.sender === 'admin'
                                              ? 'text-green-700 dark:text-green-300'
                                              : 'text-blue-700 dark:text-blue-300'
                                            }`}
                                        >
                                          {msg.sender === 'admin' ? 'Admin' : 'User'}
                                        </span>
                                        <span className="text-xs text-gray-500">
                                          {formatTimestamp(msg.timestamp)}
                                        </span>
                                      </div>
                                      <p className="text-sm whitespace-pre-wrap">{msg.message}</p>
                                      {/* Attachments */}
                                      {msg.attachments && msg.attachments.length > 0 && (
                                        <div className="mt-2 space-y-1">
                                          {msg.attachments.map((att, attIdx) => (
                                            <a
                                              key={attIdx}
                                              href={downloadAttachment(fb.id, att.stored_filename)}
                                              download={att.filename}
                                              className="flex items-center gap-2 text-xs text-blue-600 dark:text-blue-400 hover:underline"
                                              onClick={(e) => e.stopPropagation()}
                                            >
                                              <Download className="w-3 h-3" />
                                              <span>{att.filename}</span>
                                            </a>
                                          ))}
                                        </div>
                                      )}
                                    </div>
                                  ))}

                                {/* Admin Reply Form */}
                                <FeedbackReplyBox
                                  feedbackId={fb.id}
                                  value={isEditing ? editingFeedback.reply : ''}
                                  files={isEditing ? editingFeedback.files : []}
                                  onReplyChange={(value) => handleReplyChange(fb.id, value)}
                                  onFileChange={(files) => handleFileChange(fb.id, files)}
                                  onRemoveFile={(idx) => removeFile(fb.id, idx)}
                                  onSend={() => sendReply(fb.id)}
                                  placeholder="Type a reply"
                                  textareaRef={(el) => { textareaRefs.current[fb.id] = el; }}
                                />
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {feedback.length > 0 && (
            <div className="bg-army-olive/5 border-t border-army-olive/20 px-4 py-3 grid grid-cols-3 items-center">
              <div className="text-xs font-semibold text-army-steel">
                Page <span className="text-army-olive">{currentPage}</span>
              </div>

              <div className="flex items-center justify-center gap-2 whitespace-nowrap">
                <span className="text-[10px] font-bold text-army-steel uppercase">Records Per Page:</span>
                <Select
                  value={limit.toString()}
                  onValueChange={(val) => {
                    const newLimit = parseInt(val, 10);
                    setLimit(newLimit);
                    setCurrentPage(1);
                    fetchFeedback(1, service, status, newLimit);
                  }}
                >
                  <SelectTrigger className="h-8 text-xs min-w-[72px] border-army-olive/30 shadow-sm bg-white/50 dark:bg-black/20">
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

              <div className="flex gap-2 justify-end">
                <Button
                  variant="outline"
                  size="sm"
                  className="h-8 border-army-olive/30 text-army-olive"
                  disabled={currentPage === 1 || isProcessing}
                  onClick={() => fetchFeedback(currentPage - 1, service, status)}
                >
                  <ChevronLeft className="w-4 h-4 mr-1" /> Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  className="h-8 border-army-olive/30 text-army-olive"
                  disabled={feedback.length < limit || isProcessing}
                  onClick={() => fetchFeedback(currentPage + 1, service, status)}
                >
                  Next <ChevronRight className="w-4 h-4 ml-1" />
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>

      <ConfirmDialog
        isOpen={statusChangeDialog.isOpen}
        onClose={() => setStatusChangeDialog({ isOpen: false, feedbackId: 0, currentStatus: '', newStatus: '' })}
        onConfirm={confirmStatusChange}
        title="Change Feedback Status"
        description={`Are you sure you want to change the status from "${statusChangeDialog.currentStatus}" to "${statusChangeDialog.newStatus}"?`}
        confirmText="Yes, Change Status"
        cancelText="Cancel"
        variant="info"
      />
    </DashboardLayout>
  );
}
