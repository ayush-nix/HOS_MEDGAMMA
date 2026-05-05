import { useRef, useEffect, useCallback } from 'react';

export interface DragState {
  active: boolean;
  startX: number;
  startY: number;
  scrollLeft: number;
  scrollTop: number;
}

interface UsePdfPreviewOptions {
  numPages: number;
  onPageChange: (updater: (p: number) => number) => void;
  onZoomChange: (updater: (z: number) => number) => void;
}

export const usePdfPreview = (options: UsePdfPreviewOptions) => {
  const { numPages, onPageChange, onZoomChange } = options;
  const viewerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<DragState>({
    active: false,
    startX: 0,
    startY: 0,
    scrollLeft: 0,
    scrollTop: 0,
  });

  // Zoom via Ctrl+scroll
  useEffect(() => {
    const container = viewerRef.current;
    if (!container) return;

    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      onZoomChange((z: number) => Math.min(Math.max(z - e.deltaY * 0.001, 0.5), 3));
    };

    container.addEventListener('wheel', onWheel, { passive: false });
    return () => container.removeEventListener('wheel', onWheel);
  }, [onZoomChange]);

  // Keyboard page navigation
  useEffect(() => {
    if (!numPages) return;

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') onPageChange((p: number) => Math.min(numPages, p + 1));
      if (e.key === 'ArrowLeft') onPageChange((p: number) => Math.max(1, p - 1));
    };

    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [numPages, onPageChange]);

  // Drag-to-pan handlers
  const handleMouseDown = useCallback((e: React.MouseEvent) => {
    const container = viewerRef.current;
    if (!container) return;
    dragRef.current = {
      active: true,
      startX: e.pageX - container.offsetLeft,
      startY: e.pageY - container.offsetTop,
      scrollLeft: container.scrollLeft,
      scrollTop: container.scrollTop,
    };
  }, []);

  const handleMouseUp = useCallback(() => {
    dragRef.current.active = false;
  }, []);

  const handleMouseLeave = useCallback(() => {
    dragRef.current.active = false;
  }, []);

  const handleMouseMove = useCallback((e: React.MouseEvent) => {
    const drag = dragRef.current;
    if (!drag.active || !viewerRef.current) return;
    e.preventDefault();
    const x = e.pageX - viewerRef.current.offsetLeft;
    const y = e.pageY - viewerRef.current.offsetTop;
    viewerRef.current.scrollLeft = drag.scrollLeft - (x - drag.startX);
    viewerRef.current.scrollTop = drag.scrollTop - (y - drag.startY);
  }, []);

  return {
    viewerRef,
    dragRef,
    handleMouseDown,
    handleMouseUp,
    handleMouseLeave,
    handleMouseMove,
  };
};
