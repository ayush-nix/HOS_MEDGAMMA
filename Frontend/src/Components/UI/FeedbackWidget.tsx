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
import { useState, useRef } from 'react';
import { Paperclip, X } from 'lucide-react';
import { clampTextInput, validateUploadLimit } from '@/lib/utilityHelpers';

interface FeedbackWidgetProps {
  variant?: 'default' | 'compact';
  className?: string;
}

export default function FeedbackWidget({
  variant = 'default',
  className = ''
}: FeedbackWidgetProps) {
  const MAX_FEEDBACK_CHARS = 1000;
  const MAX_FILE_BYTES = 25 * 1024 * 1024;
  const [isOpen, setIsOpen] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [service, setService] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const selectedFiles = Array.from(e.target.files);
      const validFiles: File[] = [];
      const rejectedFiles: string[] = [];

      selectedFiles.forEach((file) => {
        const validation = validateUploadLimit(file, MAX_FILE_BYTES);
        if (!validation.valid) {
          rejectedFiles.push(file.name);
          return;
        }
        validFiles.push(file);
      });

      if (rejectedFiles.length > 0) {
        toast({
          title: 'Invalid files skipped',
          description: `${rejectedFiles.join(', ')} exceed the 25MB upload limit.`,
          variant: 'destructive',
        });
      }

      setFiles(validFiles);
      e.target.value = '';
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

      setFeedback('');
      setService('');
      setFiles([]);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      setIsOpen(false);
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



  const buttonClass = variant === 'compact' 
    ? `text-white hover:bg-white/20 dark:hover:bg-army-olive/30 border border-white/30 dark:border-army-arcade-yellow/30 bg-army-olive/20 dark:bg-army-forest/30 ${className}`
    : `fixed bottom-6 right-6 z-50 rounded-full px-5 py-3 bg-army-olive text-white hover:bg-army-forest shadow-lg ${className}`;

  return (
    <>
      <Button
        onClick={() => setIsOpen(true)}
        variant={variant === 'compact' ? 'ghost' : 'default'}
        size={variant === 'compact' ? 'default' : 'default'}
        className={buttonClass}
        title="Share your feedback"
      >
        {variant === 'compact' ? 'Feedback' : 'Share your feedback here'}
      </Button>

      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div
            className="absolute inset-0 bg-black/40"
            onClick={() => setIsOpen(false)}
          />

          <div className="relative w-full max-w-md rounded-lg
                          bg-card dark:bg-black/80
                          p-6 shadow-xl border border-army-olive/30">
            <h2 className="text-lg font-semibold text-army-olive mb-1">
              Share your feedback
            </h2>

            <p className="text-sm text-army-steel mb-4">
              Tell us what’s working well or what can be improved.
            </p>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="text-sm font-semibold">Service</label>
                <Select value={service} onValueChange={setService}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select service" />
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
                <label className="text-sm font-semibold">Feedback</label>
                <textarea
                  value={feedback}
                  onChange={(e) => setFeedback(clampTextInput(e.target.value, MAX_FEEDBACK_CHARS))}
                  maxLength={MAX_FEEDBACK_CHARS}
                  placeholder="Type your feedback here..."
                  rows={4}
                  className="w-full rounded-md border border-input
                             bg-background p-3 text-sm
                             focus:outline-none focus:ring-2 focus:ring-ring"
                />
                <p className="mt-1 text-right text-xs text-muted-foreground">
                  {feedback.length}/{MAX_FEEDBACK_CHARS}
                </p>
              </div>

              {/* File Input */}
              <div>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  onChange={handleFileChange}
                  className="hidden"
                  id="feedback-widget-file-input"
                />
                <label
                  htmlFor="feedback-widget-file-input"
                  className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400 cursor-pointer hover:text-army-olive"
                >
                  <Paperclip className="w-4 h-4" />
                  <span>Attach files (optional)</span>
                </label>
                <p className="mt-1 text-xs text-muted-foreground">Max file size: 25MB per file</p>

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

              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setIsOpen(false)}
                >
                  Cancel
                </Button>

                <Button
                  type="submit"
                  disabled={loading}
                  className="bg-army-olive text-white hover:bg-army-forest"
                >
                  {loading ? 'Submitting…' : 'Submit'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
