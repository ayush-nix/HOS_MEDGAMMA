import React, { useEffect, useRef } from 'react';
import { Button } from './Button';
import { Textarea } from './TextArea';
import { Send } from 'lucide-react';
import { clampTextInput } from '@/lib/utilityHelpers';

interface QuestionInterfaceProps {
  onSubmit: (question: string) => void;
  disabled: boolean;
  currentQuestion: string;
  setCurrentQuestion: (question: string) => void;
  maxChars?: number;
}

const QuestionInterface: React.FC<QuestionInterfaceProps> = ({
  onSubmit,
  disabled,
  currentQuestion,
  setCurrentQuestion,
  maxChars,
}) => {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (currentQuestion.trim()) {
      onSubmit(currentQuestion.trim());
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
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="flex gap-2 items-end">
        <Textarea
          ref={textareaRef}
          value={currentQuestion}
          onChange={(e) => {
            const nextValue = maxChars
              ? clampTextInput(e.target.value, maxChars)
              : e.target.value;
            setCurrentQuestion(nextValue);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              handleSubmit(e as unknown as React.FormEvent);
            }
          }}
          placeholder={
            disabled
              ? 'Click on new chat and upload a document first...'
              : 'Ask a question about your document...'
          }
          disabled={disabled}
          maxLength={maxChars}
          rows={1}
          className="flex-1 resize-none overflow-y-auto min-h-12 max-h-40"
        />
        <Button
          type="submit"
          disabled={disabled || !currentQuestion.trim()}
          className="group bg-gradient-to-r from-army-olive to-army-forest hover:from-army-forest hover:to-army-olive text-white shadow-lg hover:shadow-xl transition-all duration-300 hover:scale-105 disabled:hover:scale-100"
        >
          <Send size={16} className="transition-transform group-hover:translate-x-0.5" />
        </Button>
      </div>
      {maxChars && (
        <p className="text-right text-xs text-muted-foreground">
          {currentQuestion.length}/{maxChars}
        </p>
      )}
    </form>
  );
};

export default QuestionInterface;
