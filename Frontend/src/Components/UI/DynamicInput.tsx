"use client";

import React, { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';


interface MultiValueInputProps {
  placeholder?: string;
  onValuesChange?: (values: string[]) => void;
  initialValues?: string[];
  className?: string;
}

export function MultiValueInput({
  placeholder = "Enter value",
  onValuesChange,
  initialValues = [""],
  className = ""
}: MultiValueInputProps) {
  const [values, setValues] = useState<string[]>(initialValues);

  const updateValues = (newValues: string[]) => {
    setValues(newValues);
    onValuesChange?.(newValues.filter(value => value.trim() !== ''));
  };

  const handleValueChange = (index: number, value: string) => {
    const newValues = [...values];
    newValues[index] = value;
    updateValues(newValues);
  };

  const addNewField = () => {
    updateValues([...values, ""]);
  };

  const removeField = (index: number) => {
    if (values.length > 1) {
      const newValues = values.filter((_, i) => i !== index);
      updateValues(newValues);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent, index: number) => {
    if (e.key === 'Enter' && values[index].trim() !== '') {
      e.preventDefault();
      addNewField();
    }
  };

  return (
    <div className={`space-y-4 ${className}`}>
      
      <div className="space-y-3">
        {values.map((value, index) => (
          <div
            key={index}
            className="flex items-center gap-2 animate-in slide-in-from-top-1 duration-200"
          >
            <div className="flex-1">
              <Input
              id={value}
                type="text"
                value={value}
                onChange={(e) => handleValueChange(index, e.target.value)}
                onKeyDown={(e) => handleKeyDown(e, index)}
                placeholder={`${placeholder} ${index + 1}`}
                className="w-[20vw] transition-colors focus:ring-2 focus:ring-primary/20"
              />
            </div>
            
            <div className="flex gap-1">
              {index === values.length - 1 ? (
                <Button
                  type="button"
                  onClick={addNewField}
                  size="icon"
                  variant="outline"
                  className="h-10 w-10 shrink-0 hover:bg-primary hover:text-primary-foreground transition-colors"
                  title="Add new field"
                >
                  <Plus className="h-4 w-4" />
                </Button>
              ) : null}
              
              {values.length > 1 && (
                <Button
                  type="button"
                  onClick={() => removeField(index)}
                  size="icon"
                  variant="outline"
                  className="h-10 w-10 shrink-0 hover:bg-destructive hover:text-destructive-foreground transition-colors"
                  title="Remove field"
                >
                  <X className="h-4 w-4" />
                </Button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}