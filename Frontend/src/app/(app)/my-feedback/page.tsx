'use client';

import React, { useEffect, useState, useRef } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { MessageSquare, ChevronDown, ChevronUp, Download } from 'lucide-react';
import FeedbackReplyBox from '@/Components/UI/FeedbackReplyBox';
import { toast } from '@/Hooks/useToast';
import { getMyFeedback, replyToFeedback, downloadAttachment } from '@/lib/constants';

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
  service_name: string;
  message: string;
  status: string;
  conversation: ConversationMessage[];
  created_at: string;
}

export default function MyFeedbackPage() {
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [expandedRows, setExpandedRows] = useState<Set<number>>(new Set());
  const [replyingTo, setReplyingTo] = useState<{
    id: number;
    reply: string;
    files: File[];
  } | null>(null);
  const textareaRefs = useRef<Record<number, HTMLTextAreaElement | null>>({});
  const scrollContainerRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    fetchFeedback();
  }, []);

  const fetchFeedback = async () => {
    setIsProcessing(true);
    try {
      const response = await axios.get(getMyFeedback);
      setFeedback(response.data.feedback || []);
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
      setReplyingTo(null);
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

  const handleReplyChange = (id: number, reply: string) => {
    setReplyingTo({ 
      id, 
      reply,
      files: replyingTo?.id === id ? replyingTo.files : []
    });
  };

  const handleFileChange = (id: number, files: FileList | null) => {
    if (!files) return;
    const fileArray = Array.from(files);
    setReplyingTo({ 
      id, 
      reply: replyingTo?.id === id ? replyingTo.reply : '',
      files: fileArray
    });
  };

  const removeFile = (id: number, index: number) => {
    if (!replyingTo || replyingTo.id !== id) return;
    const newFiles = [...replyingTo.files];
    newFiles.splice(index, 1);
    setReplyingTo({
      ...replyingTo,
      files: newFiles,
    });
  };

  const submitReply = async (id: number) => {
    if (!replyingTo || replyingTo.id !== id) return;
    if (!replyingTo.reply.trim() && replyingTo.files.length === 0) {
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
      formData.append('message', replyingTo.reply || '');
      
      // Add files if any
      if (replyingTo.files.length > 0) {
        replyingTo.files.forEach((file) => {
          formData.append('files', file);
        });
      }

      await axios.post(replyToFeedback(id), formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      toast({
        title: 'Reply sent',
        description: 'Your reply has been sent successfully.',
      });

      setReplyingTo(null);
      fetchFeedback();
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } }; message?: string };
      toast({
        title: 'Error sending reply',
        description: error?.response?.data?.detail || error?.message || 'Unknown error',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Received':
        return 'bg-blue-500/20 text-blue-700 dark:text-blue-300 border-blue-500/30';
      case 'In Progress':
        return 'bg-yellow-500/20 text-yellow-700 dark:text-yellow-300 border-yellow-500/30';
      case 'Resolved':
        return 'bg-green-500/20 text-green-700 dark:text-green-300 border-green-500/30';
      default:
        return 'bg-gray-500/20 text-gray-700 dark:text-gray-300 border-gray-500/30';
    }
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

  return (
    <DashboardLayout
      title="MY FEEDBACK"
      description="View your feedback and conversation with admins."
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Loading Feedback"
        description="Fetching your feedback..."
      />

      <div className="space-y-4">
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
                My Feedback
              </h1>
              <p className="text-xs text-army-steel">
                View your submitted feedback and continue the conversation with admins.
                Click on a row to see the full conversation thread.
              </p>
            </div>
          </div>
        </motion.div>

        <div className="border rounded-md border-army-olive/40 bg-card dark:bg-black/30">
          {feedback.length === 0 ? (
            <div className="p-4 text-center text-army-forest font-semibold">
              You haven&apos;t submitted any feedback yet.
            </div>
          ) : (
            <div className="overflow-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-army-olive/90 dark:bg-army-olive sticky top-0 z-10">
                  <tr>
                    <th className="px-4 py-2 text-left font-semibold text-white w-12"></th>
                    <th className="px-4 py-2 text-left font-semibold text-white">
                      ID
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
                    const isReplying = replyingTo?.id === fb.id;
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
                          <td className="px-4 py-2">{fb.service_name}</td>
                          <td className="px-4 py-2 max-w-xs truncate" title={fb.message}>
                            {fb.message}
                          </td>
                          <td className="px-4 py-2">
                            <span
                              className={`px-2 py-1 rounded text-xs font-semibold border ${getStatusColor(
                                fb.status
                              )}`}
                            >
                              {fb.status}
                            </span>
                          </td>
                          <td className="px-4 py-2">{formatTimestamp(getDisplayTimestamp(fb))}</td>
                        </tr>
                        {isExpanded && (
                          <tr key={`${fb.id}-expanded`}>
                            <td colSpan={6} className="px-4 py-4 bg-army-olive/5">
                              <div 
                                ref={(el) => { scrollContainerRefs.current[fb.id] = el; }}
                                className="space-y-4 max-h-[420px] overflow-y-auto pr-2 scrollbar-thin scrollbar-thumb-army-olive/40 scrollbar-track-transparent"
                              >
                                {/* Original Message */}
                                <div className="border-l-4 border-blue-500 pl-4">
                                  <div className="flex items-center gap-2 mb-1">
                                    <span className="font-semibold text-blue-700 dark:text-blue-300">
                                      You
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
                                    className={`border-l-4 pl-4 ${
                                      msg.sender === 'admin'
                                        ? 'border-green-500'
                                        : 'border-blue-500'
                                    }`}
                                  >
                                    <div className="flex items-center gap-2 mb-1">
                                      <span
                                        className={`font-semibold ${
                                          msg.sender === 'admin'
                                            ? 'text-green-700 dark:text-green-300'
                                            : 'text-blue-700 dark:text-blue-300'
                                        }`}
                                      >
                                        {msg.sender === 'admin' ? 'Admin' : 'You'}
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

                                {/* User Reply Form */}
                                <FeedbackReplyBox
                                  feedbackId={fb.id}
                                  value={isReplying ? replyingTo?.reply || '' : ''}
                                  files={isReplying ? replyingTo?.files || [] : []}
                                  onReplyChange={(value) => handleReplyChange(fb.id, value)}
                                  onFileChange={(files) => handleFileChange(fb.id, files)}
                                  onRemoveFile={(idx) => removeFile(fb.id, idx)}
                                  onSend={() => submitReply(fb.id)}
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
        </div>
      </div>
    </DashboardLayout>
  );
}
