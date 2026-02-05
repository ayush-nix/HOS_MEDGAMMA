'use client';

import axios from 'axios';
import { toast } from '@/Hooks/useToast';
import { submitFeedback } from '@/lib/constants';
import { Button } from '@/Components/UI/Button';
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/Components/UI/Selects';
import { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, MessageSquare, Paperclip } from 'lucide-react';

interface FeedbackModalProps {
  isOpen: boolean;
  onClose: (submitted: boolean) => void;
  trigger?: 'disclaimer' | 'logout';
}

export default function FeedbackModal({ 
  isOpen, 
  onClose, 
  trigger = 'disclaimer' 
}: FeedbackModalProps) {
  const [feedback, setFeedback] = useState('');
  const [service, setService] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Reset form when modal opens
  useEffect(() => {
    if (isOpen) {
      setFeedback('');
      setService('');
      setFiles([]);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  }, [isOpen]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setFiles(Array.from(e.target.files));
    }
  };

  const removeFile = (index: number) => {
    setFiles(files.filter((_, i) => i !== index));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!feedback.trim() || !service.trim()) {
      toast({
        title: 'Missing information',
        description: 'Please select a service and enter feedback.',
        variant: 'destructive',
      });
      return;
    }

    try {
      setLoading(true);

      const formData = new FormData();
      formData.append('service_name', service);
      formData.append('message', feedback);
      
      // Add files if any
      if (files.length > 0) {
        files.forEach((file) => {
          formData.append('files', file);
        });
      }

      await axios.post(submitFeedback, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      toast({
        title: 'Feedback submitted',
        description: 'Thank you for helping us improve!',
        duration: 3000,
      });

      // Mark feedback as submitted in this session
      if (trigger === 'disclaimer') {
        localStorage.setItem('feedbackSubmitted', 'true');
      }

      onClose(true);
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } }; message?: string };
      toast({
        title: 'Submission failed',
        description:
          error?.response?.data?.detail ||
          error?.message ||
          'Please try again later.',
        variant: 'destructive',
      });
    } finally {
      setLoading(false);
    }
  };

  const handleSkip = () => {
    if (trigger === 'disclaimer') {
      // Mark as skipped but not submitted
      localStorage.setItem('feedbackSkipped', 'true');
    }
    onClose(false);
  };

  const getTitle = () => {
    if (trigger === 'logout') {
      return 'Before you go...';
    }
    return 'Welcome! Share Your Feedback';
  };

  const getDescription = () => {
    if (trigger === 'logout') {
      return 'We\'d appreciate your feedback before you log out. It helps us improve EKAM AI.';
    }
    return 'Help us improve EKAM AI by sharing your thoughts and suggestions.';
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={handleSkip}
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            transition={{ duration: 0.3, ease: 'easeOut' }}
            className="relative w-full max-w-md"
          >
            <div className="bg-white dark:bg-army-forest/95 rounded-lg shadow-2xl border-2 border-army-olive dark:border-army-arcade-yellow/50 overflow-hidden">
              {/* Header */}
              <div className="relative bg-gradient-to-r from-army-olive to-army-forest p-6">
                <button
                  onClick={handleSkip}
                  className="absolute right-4 top-4 rounded-full p-1.5 hover:bg-white/20 transition-colors"
                  aria-label="Close"
                >
                  <X className="h-5 w-5 text-white" />
                </button>

                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0 w-12 h-12 rounded-full bg-white/20 flex items-center justify-center">
                    <MessageSquare className="h-6 w-6 text-white" />
                  </div>
                  <div className="flex-1 pt-1">
                    <h2 className="text-xl font-bold text-white mb-1">
                      {getTitle()}
                    </h2>
                    <p className="text-sm text-white/90">
                      {getDescription()}
                    </p>
                  </div>
                </div>
              </div>

              {/* Form */}
              <form onSubmit={handleSubmit} className="p-6 space-y-4">
                <div>
                  <label className="block text-sm font-semibold text-gray-700 dark:text-gray-200 mb-2">
                    Service <span className="text-red-500">*</span>
                  </label>
                  <Select value={service} onValueChange={setService}>
                    <SelectTrigger className="w-full">
                      <SelectValue placeholder="Select a service" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="general">General</SelectItem>
                      <SelectItem value="llm_chatbot">LLM Chatbot</SelectItem>
                      <SelectItem value="doc_query">Document Query</SelectItem>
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

                <div>
                  <label className="block text-sm font-semibold text-gray-700 dark:text-gray-200 mb-2">
                    Your Feedback <span className="text-red-500">*</span>
                  </label>
                  <textarea
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    placeholder="Tell us what's working well or what can be improved..."
                    rows={4}
                    className="w-full rounded-md border border-gray-300 dark:border-army-olive/30
                               bg-white dark:bg-army-forest/50 p-3 text-sm
                               text-gray-900 dark:text-gray-100
                               placeholder:text-gray-400 dark:placeholder:text-gray-500
                               focus:outline-none focus:ring-2 focus:ring-army-olive dark:focus:ring-army-arcade-yellow
                               focus:border-transparent"
                  />
                </div>

                {/* File Input */}
                <div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    onChange={handleFileChange}
                    className="hidden"
                    id="feedback-file-input"
                  />
                  <label
                    htmlFor="feedback-file-input"
                    className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400 cursor-pointer hover:text-army-olive"
                  >
                    <Paperclip className="w-4 h-4" />
                    <span>Attach files (optional)</span>
                  </label>
                  
                  {/* Selected Files */}
                  {files.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {files.map((file, idx) => (
                        <div
                          key={idx}
                          className="flex items-center gap-1 text-xs bg-army-olive/20 px-2 py-1 rounded"
                        >
                          <span className="max-w-[150px] truncate">{file.name}</span>
                          <button
                            type="button"
                            onClick={() => removeFile(idx)}
                            className="hover:text-red-500 ml-1"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-end gap-3 pt-2">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={handleSkip}
                    className="text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-army-olive/20"
                  >
                    {trigger === 'logout' ? 'Skip & Logout' : 'Skip for Now'}
                  </Button>

                  <Button
                    type="submit"
                    disabled={loading || !feedback.trim() || !service.trim()}
                    className="bg-army-olive hover:bg-army-forest text-white font-semibold px-6"
                  >
                    {loading ? (
                      <span className="flex items-center gap-2">
                        <span className="animate-spin">⏳</span>
                        Submitting...
                      </span>
                    ) : (
                      'Submit Feedback'
                    )}
                  </Button>
                </div>
              </form>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}


