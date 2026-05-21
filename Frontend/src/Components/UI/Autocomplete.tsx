import React, { useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Input } from './Input';
import { cn } from '@/lib/utils';
import { Check, ChevronDown } from 'lucide-react';

interface AutocompleteProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  /** When provided, the input shows query while open; value updates only on selection */
  query?: string;
  onQueryChange?: (query: string) => void;
  placeholder?: string;
  className?: string;
  inputClassName?: string;
  dropdownClassName?: string;
  disabled?: boolean;
  id?: string;
  emptyMessage?: string;
  /** Apply logs/filter for every option matching the current search substring */
  onApplyAllMatching?: (matchedOptions: string[]) => void;
  applyAllMatchingLabel?: (count: number) => string;
  hasActiveFilter?: boolean;
  /** Max height of the scrollable user list (CSS value, e.g. min(280px,50vh)) */
  dropdownMaxHeight?: string;
  /** Above this count, require typing before listing users (avoids rendering 1000+ rows) */
  largeListThreshold?: number;
  /** Cap how many options are rendered in the scrollable list */
  maxRenderedOptions?: number;
  /** Render dropdown in a portal with fixed positioning (avoids overflow clipping) */
  usePortal?: boolean;
}

export const filterBySubstring = (opts: string[], search: string) => {
  if (!search) return opts;
  const needle = search.toLowerCase();
  return opts.filter((option) => option.toLowerCase().includes(needle));
};

const Autocomplete: React.FC<AutocompleteProps> = ({
  options,
  value,
  onChange,
  query,
  onQueryChange,
  placeholder = 'Type to search...',
  className,
  inputClassName,
  dropdownClassName,
  disabled = false,
  id,
  emptyMessage = 'No matches found',
  onApplyAllMatching,
  applyAllMatchingLabel = (count) => `View logs for all ${count} matching users`,
  hasActiveFilter = false,
  dropdownMaxHeight = 'min(280px, 50vh)',
  largeListThreshold = 100,
  maxRenderedOptions = 200,
  usePortal = true,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [filteredOptions, setFilteredOptions] = useState<string[]>(options);
  const [internalQuery, setInternalQuery] = useState('');
  const [dropdownPosition, setDropdownPosition] = useState<{
    top?: number;
    bottom?: number;
    left: number;
    width: number;
    maxHeight: number;
  } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const isControlledQuery = onQueryChange !== undefined;
  const activeQuery = isControlledQuery ? (query ?? '') : internalQuery;
  const displayValue = isOpen && isControlledQuery ? activeQuery : (value || activeQuery);

  useEffect(() => {
    setFilteredOptions(filterBySubstring(options, activeQuery));
  }, [options, activeQuery]);

  const closeDropdown = () => {
    setIsOpen(false);
    if (isControlledQuery) {
      onQueryChange('');
    }
  };

  const updateDropdownPosition = useCallback(() => {
    const el = inputRef.current;
    if (!el) return;

    const rect = el.getBoundingClientRect();
    const gap = 4;
    const viewportPadding = 8;
    const preferredMax = 280;
    const spaceBelow = window.innerHeight - rect.bottom - viewportPadding;
    const spaceAbove = rect.top - viewportPadding;
    const openUpward = spaceBelow < 160 && spaceAbove > spaceBelow;
    const maxHeight = Math.min(
      preferredMax,
      openUpward ? spaceAbove - gap : spaceBelow - gap
    );
    const resolvedMaxHeight = Math.max(120, maxHeight);

    setDropdownPosition(
      openUpward
        ? {
            left: rect.left,
            width: rect.width,
            bottom: window.innerHeight - rect.top + gap,
            maxHeight: resolvedMaxHeight,
          }
        : {
            left: rect.left,
            width: rect.width,
            top: rect.bottom + gap,
            maxHeight: resolvedMaxHeight,
          }
    );
  }, []);

  useEffect(() => {
    if (!isOpen || !usePortal) return;
    updateDropdownPosition();
    window.addEventListener('resize', updateDropdownPosition);
    window.addEventListener('scroll', updateDropdownPosition, true);
    return () => {
      window.removeEventListener('resize', updateDropdownPosition);
      window.removeEventListener('scroll', updateDropdownPosition, true);
    };
  }, [isOpen, usePortal, updateDropdownPosition, activeQuery, filteredOptions.length]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      if (
        dropdownRef.current?.contains(target) ||
        containerRef.current?.contains(target)
      ) {
        return;
      }
      closeDropdown();
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isControlledQuery, onQueryChange]);

  const applyQuery = (inputValue: string) => {
    if (isControlledQuery) {
      onQueryChange(inputValue);
    } else {
      setInternalQuery(inputValue);
      onChange(inputValue);
    }
    setFilteredOptions(filterBySubstring(options, inputValue));
    setIsOpen(true);
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    applyQuery(e.target.value);
  };

  const handleOptionSelect = (option: string) => {
    onChange(option);
    if (isControlledQuery) {
      onQueryChange('');
    } else {
      setInternalQuery('');
    }
    setIsOpen(false);
    inputRef.current?.blur();
  };

  const handleInputFocus = () => {
    setIsOpen(true);
    if (usePortal) {
      requestAnimationFrame(updateDropdownPosition);
    }
    if (isControlledQuery) {
      onQueryChange(value || activeQuery);
      setFilteredOptions(filterBySubstring(options, value || activeQuery));
    } else {
      setFilteredOptions(filterBySubstring(options, value || internalQuery));
    }
  };

  const handleClearSelection = () => {
    onChange('');
    if (isControlledQuery) {
      onQueryChange('');
    } else {
      setInternalQuery('');
    }
    setFilteredOptions(options);
    setIsOpen(true);
    inputRef.current?.focus();
  };

  const handleApplyAllMatching = () => {
    if (!onApplyAllMatching || filteredOptions.length === 0) return;
    onApplyAllMatching(filteredOptions);
    setIsOpen(false);
    inputRef.current?.blur();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && onApplyAllMatching && activeQuery.trim() && filteredOptions.length > 0) {
      e.preventDefault();
      handleApplyAllMatching();
      return;
    }
    if (e.key === 'Escape') {
      closeDropdown();
      inputRef.current?.blur();
    }
  };

  const showApplyAll =
    onApplyAllMatching && activeQuery.trim().length > 0 && filteredOptions.length > 0;
  const showClear = isControlledQuery && (hasActiveFilter || !!value);

  const isLargeUnfilteredList =
    options.length > largeListThreshold && !activeQuery.trim();
  const visibleOptions = isLargeUnfilteredList
    ? []
    : filteredOptions.slice(0, maxRenderedOptions);
  const hiddenOptionsCount = isLargeUnfilteredList
    ? 0
    : Math.max(0, filteredOptions.length - visibleOptions.length);

  const handleInputBlur = () => {
    // Defer so option click can register before we clear the query
    setTimeout(() => {
      if (!dropdownRef.current?.contains(document.activeElement)) {
        closeDropdown();
      }
    }, 150);
  };

  const dropdownPanel = (
    <div
      ref={dropdownRef}
      className={cn(
        'flex flex-col overflow-hidden bg-popover border border-border rounded-md shadow-lg',
        usePortal ? 'fixed z-[9999]' : 'absolute z-[100] w-full mt-1',
        dropdownClassName
      )}
      style={
        usePortal && dropdownPosition
          ? {
              top: dropdownPosition.top,
              bottom: dropdownPosition.bottom,
              left: dropdownPosition.left,
              width: dropdownPosition.width,
              maxHeight: dropdownPosition.maxHeight,
            }
          : usePortal
            ? { visibility: 'hidden' as const }
            : { maxHeight: dropdownMaxHeight }
      }
    >
      {(showClear || showApplyAll) && (
        <div className="shrink-0 border-b border-border">
          {showClear && (
            <div
              className="px-3 py-2 text-sm cursor-pointer hover:bg-accent hover:text-accent-foreground text-muted-foreground"
              onMouseDown={(e) => e.preventDefault()}
              onClick={handleClearSelection}
            >
              All Users
            </div>
          )}
          {showApplyAll && (
            <div
              className="px-3 py-2 text-sm cursor-pointer font-medium hover:bg-accent hover:text-accent-foreground text-army-olive dark:text-army-olive"
              onMouseDown={(e) => e.preventDefault()}
              onClick={handleApplyAllMatching}
            >
              {applyAllMatchingLabel(filteredOptions.length)}
            </div>
          )}
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        {isLargeUnfilteredList ? (
          <div className="px-3 py-3 text-sm text-muted-foreground">
            {options.length.toLocaleString()} users — type to search and narrow the list
          </div>
        ) : visibleOptions.length > 0 ? (
          <>
            {visibleOptions.map((option) => (
              <div
                key={option}
                className={cn(
                  'px-3 py-2 text-sm cursor-pointer hover:bg-accent hover:text-accent-foreground transition-colors',
                  value === option && 'bg-accent text-accent-foreground'
                )}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => handleOptionSelect(option)}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate">{option}</span>
                  {value === option && <Check className="h-4 w-4 shrink-0" />}
                </div>
              </div>
            ))}
            {hiddenOptionsCount > 0 && (
              <div className="px-3 py-2 text-xs text-muted-foreground border-t border-border bg-muted/30">
                Showing {visibleOptions.length} of {filteredOptions.length} — refine your search
              </div>
            )}
          </>
        ) : (
          <div className="px-3 py-2 text-sm text-muted-foreground">
            {activeQuery.trim() ? emptyMessage : 'Type to search users'}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div ref={containerRef} className={cn('relative', className)}>
      <div className="relative">
        <Input
          ref={inputRef}
          id={id}
          value={displayValue}
          onChange={handleInputChange}
          onFocus={handleInputFocus}
          onBlur={handleInputBlur}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          disabled={disabled}
          className={cn('h-9 text-sm pr-8', inputClassName)}
        />
        <div className="absolute inset-y-0 right-0 flex items-center pr-2 pointer-events-none">
          <ChevronDown
            className={cn(
              'h-4 w-4 text-muted-foreground transition-transform',
              isOpen && 'rotate-180'
            )}
          />
        </div>
      </div>

      {isOpen &&
        (usePortal && typeof document !== 'undefined'
          ? createPortal(dropdownPanel, document.body)
          : dropdownPanel)}
    </div>
  );
};

export default Autocomplete;
