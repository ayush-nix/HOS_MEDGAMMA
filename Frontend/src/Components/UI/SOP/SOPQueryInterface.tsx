import type { Category as StoreCategory } from '@/lib/stores/sopStore';
import React, { useEffect, useRef } from 'react';
import { Button } from '../Button';
import { Send } from 'lucide-react';
import { Textarea } from '../TextArea';
import { clampTextInput } from '@/lib/utilityHelpers';

interface SOPQueryInterfaceProps {
  onsubmit: (question: string) => void;
  disabled: boolean;
  currentQuestion: string;
  setCurrentQuestion: (question: string) => void;
  selectedCategory: StoreCategory | null;
}

const SOPQueryInterface: React.FC<SOPQueryInterfaceProps> = ({
  onsubmit,
  disabled,
  currentQuestion,
  setCurrentQuestion,
}) => {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const MAX_QUERY_CHARS = 2000;
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (currentQuestion.trim()) {
      onsubmit(currentQuestion.trim());
    }
    setCurrentQuestion('');
  };

  useEffect(() => {
    if (!textareaRef.current) return;
    const el = textareaRef.current;
    el.style.height = 'auto';
    const maxHeight = 160;
    const newHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${newHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
  }, [currentQuestion]);

  return (
    <div className="space-y-3">
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="flex gap-2 items-end">
          <Textarea
            ref={textareaRef}
            value={currentQuestion}
            onChange={(e) => setCurrentQuestion(clampTextInput(e.target.value, MAX_QUERY_CHARS))}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e as unknown as React.FormEvent);
              }
            }}
            placeholder={
              disabled
                ? 'Start a new chat and select a category first...'
                : 'Ask a question about the selected category...'
            }
            disabled={disabled}
            maxLength={MAX_QUERY_CHARS}
            rows={1}
            className="flex-1 border-army-olive/30 focus:border-army-olive focus:ring-army-olive/20 resize-none overflow-y-auto min-h-12 max-h-40"
          />
          <Button
            type="submit"
            disabled={disabled || !currentQuestion.trim()}
            className="group bg-gradient-to-r from-army-olive to-army-forest hover:from-army-forest hover:to-army-olive text-white shadow-lg hover:shadow-xl transition-all duration-300 hover:scale-105 disabled:hover:scale-100"
          >
            <Send size={16} className="transition-transform group-hover:translate-x-0.5" />
          </Button>
        </div>
        <p className="text-right text-xs text-muted-foreground">
          {currentQuestion.length}/{MAX_QUERY_CHARS}
        </p>
      </form>
    </div>
  );
};

export default SOPQueryInterface;
