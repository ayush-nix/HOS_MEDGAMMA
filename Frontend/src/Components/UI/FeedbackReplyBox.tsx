'use client';

import { useRef } from 'react';
import { Paperclip, X } from 'lucide-react';

interface FeedbackReplyBoxProps {
  feedbackId: number;
  value: string;
  files: File[];
  onReplyChange: (value: string) => void;
  onFileChange: (files: FileList | null) => void;
  onRemoveFile: (index: number) => void;
  onSend: () => void;
  placeholder?: string;
  textareaRef?: (el: HTMLTextAreaElement | null) => void;
}

export default function FeedbackReplyBox({
  feedbackId,
  value,
  files,
  onReplyChange,
  onFileChange,
  onRemoveFile,
  onSend,
  placeholder = 'Type a reply',
  textareaRef,
}: FeedbackReplyBoxProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  return (
    <div className="border-t border-army-olive/30 pt-4 space-y-3">
      <textarea
        ref={textareaRef}
        value={value}
        onChange={(e) => onReplyChange(e.target.value)}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          // Enter to send, Shift+Enter for newline
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            e.stopPropagation();
            onSend();
          }
        }}
        placeholder={placeholder}
        rows={2}
        className="w-full rounded-md bg-background p-2 text-sm border-0 outline-none focus:outline-none focus:ring-0"
      />

      {/* File Input */}
      <div className="flex items-center gap-2">
        <input
          ref={fileInputRef}
          type="file"
          multiple
          onChange={(e) => onFileChange(e.target.files)}
          onClick={(e) => e.stopPropagation()}
          className="hidden"
          id={`file-input-${feedbackId}`}
        />
        <label
          htmlFor={`file-input-${feedbackId}`}
          className="flex items-center gap-1 text-xs text-gray-600 dark:text-gray-400 cursor-pointer hover:text-army-olive"
          onClick={(e) => e.stopPropagation()}
        >
          <Paperclip className="w-4 h-4" />
          <span>Attach files</span>
        </label>

        {/* Selected Files */}
        {files.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {files.map((file, idx) => (
              <div
                key={idx}
                className="flex items-center gap-1 text-xs bg-army-olive/20 px-2 py-1 rounded"
              >
                <span className="max-w-[100px] truncate">{file.name}</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemoveFile(idx);
                  }}
                  className="hover:text-red-500"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
