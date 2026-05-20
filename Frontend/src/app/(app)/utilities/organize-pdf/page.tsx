'use client';

import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import {
  FileUp,
  Trash2,
  Download,
  Plus,
  Undo2,
  Redo2,
  LayoutGrid,
  Loader2,
  Eye,
  ZoomIn,
  ZoomOut,
  Maximize,
  ChevronLeft,
  ChevronRight
} from 'lucide-react';
import { useOrganizeStore } from '@/Hooks/useOrganizeStore';
import PageGrid from '@/Components/Organize/PageGrid';
import { Button } from '@/Components/UI/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { useToast } from '@/Hooks/useToast';
import * as pdfjsLib from 'pdfjs-dist';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { validateFile } from '@/lib/utilityHelpers';

// Configure pdfjs worker for air-gapped systems
pdfjsLib.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';
pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

interface DragState {
  active: boolean;
  startX: number;
  startY: number;
  scrollLeft: number;
  scrollTop: number;
}

const DEFAULT_PREVIEW_FIT_MULTIPLIER = 0.95;

const OrganizePdfPage = () => {
  const {
    pages,
    sourceFiles,
    selectedIds,
    setInitialPdf,
    addPdf,
    deletePages,
    undo,
    redo,
    historyIndex,
    history,
    exportPdf,
    reset,
    arrangementVersion,
    toggleSelection,
  } = useOrganizeStore();

  const [isProcessing, setIsProcessing] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [previewZoomMultiplier, setPreviewZoomMultiplier] = useState(DEFAULT_PREVIEW_FIT_MULTIPLIER);
  const [activePreviewIndex, setActivePreviewIndex] = useState(0);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewPageSize, setPreviewPageSize] = useState<{ width: number; height: number } | null>(null);
  const [viewerSize, setViewerSize] = useState<{ width: number; height: number }>({ width: 0, height: 0 });
  const fileInputRef = useRef<HTMLInputElement>(null);
  const viewerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<DragState>({
    active: false,
    startX: 0,
    startY: 0,
    scrollLeft: 0,
    scrollTop: 0,
  });
  const { toast } = useToast();

  useEffect(() => {
    return () => reset();
  }, [reset]);

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setIsUploading(true);
    try {
      let isFirst = pages.length === 0;
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        
        // Validate file extension and size
        const validation = validateFile(file, ['.pdf']);
        if (!validation.valid) {
          toast({
            title: "Invalid file",
            description: validation.error,
            variant: "destructive"
          });
          continue;
        }

        const arrayBuffer = await file.arrayBuffer();
        const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;

        if (isFirst) {
          setInitialPdf(file, pdf.numPages);
          isFirst = false;
        } else {
          addPdf(file, pdf.numPages);
        }
      }
    } catch {
      toast({
        title: "Upload failed",
        description: "Failed to read PDF file.",
        variant: "destructive"
      });
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const activeSourceFiles = useMemo(() => {
    const pageCounts = new Map<string, number>();

    pages.forEach((page) => {
      pageCounts.set(page.sourceFileId, (pageCounts.get(page.sourceFileId) ?? 0) + 1);
    });

    return Array.from(pageCounts.entries())
      .map(([id, activePageCount]) => {
        const file = sourceFiles[id];
        if (!file) return null;
        return { ...file, activePageCount };
      })
      .filter((file): file is NonNullable<typeof file> => Boolean(file));
  }, [pages, sourceFiles]);

  const handleExport = async () => {
    if (pages.length === 0) return;
    setIsProcessing(true);
    try {
      const file = await exportPdf();
      const baseName = activeSourceFiles[0]?.name.replace(/\.[^/.]+$/, "") || "Handled";
      const finalFileName = `${baseName}_organized.pdf`;

      const url = window.URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = finalFileName;
      document.body.appendChild(link);
      link.click();

      setTimeout(() => {
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      }, 150);

      toast({ title: "Success", description: "Your PDF has been organized and downloaded." });
    } catch {
      toast({ title: "Export failed", description: "Failed to process PDF on the server.", variant: "destructive" });
    } finally {
      setIsProcessing(false);
    }
  };

  const selectedPageId = selectedIds[selectedIds.length - 1];
  const selectedPageIndex = useMemo(
    () => (selectedPageId ? pages.findIndex((page) => page.id === selectedPageId) : -1),
    [pages, selectedPageId]
  );

  const activePreviewPage = pages[activePreviewIndex];
  const activePreviewSourceFile = activePreviewPage ? sourceFiles[activePreviewPage.sourceFileId] : undefined;

  const handleDeleteSourceFile = useCallback((sourceFileId: string) => {
    const pageIds = pages
      .filter((page) => page.sourceFileId === sourceFileId)
      .map((page) => page.id);

    if (pageIds.length === 0) return;
    deletePages(pageIds);
  }, [deletePages, pages]);

  // Sync preview to selected page whenever selection changes
  useEffect(() => {
    if (selectedPageIndex >= 0) {
      setActivePreviewIndex(selectedPageIndex);
    }
  }, [selectedPageIndex]);

  // Clamp preview index when pages count shrinks
  useEffect(() => {
    setActivePreviewIndex((idx) => {
      if (pages.length === 0) return 0;
      return Math.min(Math.max(idx, 0), pages.length - 1);
    });
  }, [pages.length]);

  // Reset measured page size when the active page identity or rotation changes
  useEffect(() => {
    setPreviewPageSize(null);
    setPreviewError(null);
  }, [activePreviewPage?.id, activePreviewPage?.rotation]);

  // Reset zoom on a new selection or arrangement change
  useEffect(() => {
    setPreviewZoomMultiplier(DEFAULT_PREVIEW_FIT_MULTIPLIER);
  }, [selectedPageId, arrangementVersion]);

  useEffect(() => {
    const container = viewerRef.current;
    if (!container) return;

    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      setPreviewZoomMultiplier((zoom) => Math.min(Math.max(zoom - event.deltaY * 0.001, 0.5), 3));
    };

    container.addEventListener('wheel', onWheel, { passive: false });
    return () => container.removeEventListener('wheel', onWheel);
  }, []);

  useEffect(() => {
    const container = viewerRef.current;
    if (!container) return;

    const updateSize = () => {
      setViewerSize({
        width: container.clientWidth,
        height: container.clientHeight,
      });
    };

    updateSize();

    const observer = new ResizeObserver(updateSize);
    observer.observe(container);

    return () => observer.disconnect();
  }, []);

  const fitScale = useMemo(() => {
    if (!previewPageSize || !viewerSize.width || !viewerSize.height) return 1;

    const horizontalPadding = 56;
    const verticalPadding = 56;
    const widthScale = Math.max((viewerSize.width - horizontalPadding) / previewPageSize.width, 0.1);
    const heightScale = Math.max((viewerSize.height - verticalPadding) / previewPageSize.height, 0.1);

    return Math.min(widthScale, heightScale);
  }, [previewPageSize, viewerSize.height, viewerSize.width]);

  const previewScale = useMemo(
    () => Math.max(fitScale * previewZoomMultiplier, 0.1),
    [fitScale, previewZoomMultiplier]
  );

  const goToPreviewPage = useCallback((nextIndex: number) => {
    if (pages.length === 0) return;
    const clamped = Math.min(Math.max(nextIndex, 0), pages.length - 1);
    setActivePreviewIndex(clamped);
    const targetPage = pages[clamped];
    if (targetPage) {
      toggleSelection(targetPage.id, false, false);
    }
  }, [pages, toggleSelection]);

  const handleMouseDown = (event: React.MouseEvent) => {
    const container = viewerRef.current;
    if (!container) return;

    dragRef.current = {
      active: true,
      startX: event.pageX - container.offsetLeft,
      startY: event.pageY - container.offsetTop,
      scrollLeft: container.scrollLeft,
      scrollTop: container.scrollTop,
    };
  };

  const handleMouseMove = (event: React.MouseEvent) => {
    const drag = dragRef.current;
    if (!drag.active || !viewerRef.current) return;

    event.preventDefault();
    const x = event.pageX - viewerRef.current.offsetLeft;
    const y = event.pageY - viewerRef.current.offsetTop;
    viewerRef.current.scrollLeft = drag.scrollLeft - (x - drag.startX);
    viewerRef.current.scrollTop = drag.scrollTop - (y - drag.startY);
  };

  const stopDragging = () => {
    dragRef.current.active = false;
  };

  const totalPreviewPages = pages.length;
  const currentPreviewPageNumber = totalPreviewPages > 0 ? activePreviewIndex + 1 : 0;

  return (
    <DashboardLayout
      title="ORGANIZE PDF"
      description="Rearrange, rotate, delete, and review PDF pages before export."
    >
      <div className="flex h-[calc(100vh-6rem)] max-h-[calc(100vh-6rem)] w-full flex-col overflow-hidden p-1 md:p-2">
        <input
          type="file"
          multiple
          accept=".pdf"
          className="hidden"
          onChange={handleFileSelect}
          ref={fileInputRef}
          disabled={isUploading}
        />
        {pages.length === 0 ? (
          <div className="flex h-full flex-1 flex-col items-center justify-center gap-4 rounded-[2rem] border border-border/60 bg-[radial-gradient(circle_at_top,rgba(120,145,72,0.10),transparent_35%),linear-gradient(145deg,rgba(255,255,255,0.98),rgba(244,244,245,0.94))] px-6 py-16 text-center shadow-sm">
            <div className="flex h-24 w-24 items-center justify-center rounded-[1.75rem] border border-border/50 bg-card shadow-xl">
              <FileUp className="h-10 w-10 text-army-olive" />
            </div>
            <div className="space-y-3">
              <h2 className="text-4xl font-semibold tracking-tight text-foreground">Organize your PDF</h2>
              <p className="max-w-xl text-sm leading-6 text-muted-foreground">
                Upload one or more PDFs to reorder, remove, and review pages before exporting.
              </p>
              <p className="text-xs text-muted-foreground">Max file size: 50MB per file</p>
            </div>
            <Button
              size="lg"
              className="h-12 rounded-2xl bg-army-olive px-8 text-white shadow-lg shadow-army-olive/20 hover:bg-army-olive/90"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploading}
            >
              {isUploading ? <Loader2 className="mr-2 h-5 w-5 animate-spin" /> : <FileUp className="mr-2 h-5 w-5" />}
              Choose Files
            </Button>
          </div>
        ) : (
          <div className="grid flex-1 min-h-0 w-full items-stretch gap-4 lg:grid-cols-[minmax(0,60%)_minmax(0,40%)]">
            {/* Left: Pages Grid with controls */}
            <div className="flex min-h-0 flex-col gap-5 overflow-hidden">
              <div className="flex h-full min-h-0 flex-1 flex-col overflow-hidden rounded-[1.75rem] border border-border/60 bg-[linear-gradient(145deg,rgba(255,255,255,0.99),rgba(248,248,247,0.97),rgba(244,244,245,0.96))] p-4 shadow-[0_20px_60px_-38px_rgba(0,0,0,0.4)] dark:bg-[linear-gradient(145deg,rgba(24,24,27,0.99),rgba(39,39,42,0.95),rgba(24,24,27,0.99))]">
                <div className="mb-5 flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
                  <div className="flex items-center gap-3">
                    <div className="flex h-12 w-12 items-center justify-center rounded-[1.2rem] border border-army-olive/20 bg-army-olive/10">
                      <LayoutGrid className="h-5 w-5 text-army-olive" />
                    </div>
                    <div>
                    <h3 className="text-[1.85rem] font-semibold text-foreground">Pages</h3>
                      <p className="text-sm text-muted-foreground">Drag thumbnails to reorder your final PDF.</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="flex items-center gap-1 rounded-2xl border border-border/50 bg-background/75 p-1 shadow-sm">
                      <Button variant="ghost" size="icon" onClick={undo} disabled={historyIndex <= 0} className="h-8 w-8 rounded-lg">
                        <Undo2 className="h-4 w-4" />
                      </Button>
                      <Button variant="ghost" size="icon" onClick={redo} disabled={historyIndex >= history.length - 1} className="h-8 w-8 rounded-lg">
                        <Redo2 className="h-4 w-4" />
                      </Button>
                    </div>
                    <Button
                      variant="ghost"
                      className="rounded-2xl border border-army-olive/20 bg-army-olive/5 px-4 py-2.5 text-xs font-semibold uppercase tracking-[0.16em] text-army-olive shadow-sm hover:bg-army-olive/10"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      <Plus className="h-4 w-4" />
                      Add Files
                    </Button>
                    <Button
                      onClick={handleExport}
                      disabled={isProcessing}
                      className="rounded-2xl bg-army-olive text-white shadow-lg shadow-army-olive/20 hover:bg-army-olive/90"
                    >
                      {isProcessing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                      Export
                    </Button>
                  </div>
                </div>

                {activeSourceFiles.length > 0 && (
                  <div className="mb-5 rounded-[1.45rem] border border-border/50 bg-[linear-gradient(145deg,rgba(255,255,255,0.94),rgba(248,250,252,0.9))] p-4 shadow-sm dark:bg-[linear-gradient(145deg,rgba(24,24,27,0.9),rgba(39,39,42,0.76))]">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">Uploaded Files</p>
                        <p className="mt-1 text-sm text-foreground">Remove files from session</p>
                      </div>
                      <span className="rounded-full border border-army-olive/20 bg-army-olive/8 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-army-olive">
                        {activeSourceFiles.length}
                      </span>
                    </div>

                    <div className="grid gap-3">
                      {activeSourceFiles.map((file) => (
                        <div
                          key={file.id}
                          className="flex flex-col gap-3 rounded-[1.2rem] border border-border/50 bg-background/80 px-4 py-3 shadow-sm md:flex-row md:items-center md:justify-between"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-foreground">{file.name}</p>
                            <p className="mt-1 text-xs text-muted-foreground">
                              {file.activePageCount} page{file.activePageCount === 1 ? '' : 's'}
                            </p>
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDeleteSourceFile(file.id)}
                            className="h-9 rounded-xl border border-destructive/15 bg-destructive/5 px-3 text-destructive hover:bg-destructive/10"
                          >
                            <Trash2 className="mr-2 h-4 w-4" />
                            Remove
                          </Button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex-1 min-h-0 overflow-y-auto">
                  <PageGrid />
                </div>
              </div>
            </div>

            {/* Right: Preview - Single Page */}
            <Card className="flex h-full min-h-0 flex-col overflow-hidden rounded-[1.75rem] border border-border/60 bg-[linear-gradient(160deg,rgba(255,255,255,0.99),rgba(248,250,252,0.97),rgba(244,244,245,0.96))] shadow-[0_24px_70px_-42px_rgba(0,0,0,0.45)] dark:bg-[linear-gradient(160deg,rgba(24,24,27,0.99),rgba(39,39,42,0.96),rgba(24,24,27,0.99))] dark:shadow-black/30">
              <CardHeader className="border-b border-border/40 pb-4 bg-[linear-gradient(90deg,rgba(255,255,255,0.8),rgba(120,145,72,0.06))] dark:bg-[linear-gradient(90deg,rgba(24,24,27,0.78),rgba(120,145,72,0.08))] shrink-0">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Eye className="h-5 w-5 text-army-olive" />
                  Document Preview
                </CardTitle>
                <CardDescription className="mt-1">
                  {activePreviewPage ? `Viewing page ${currentPreviewPageNumber} of ${totalPreviewPages}` : 'Select a page to preview'}
                </CardDescription>
                {activePreviewSourceFile && (
                  <div className="mt-3 inline-flex max-w-full items-center gap-2 rounded-2xl border border-border/50 bg-background/75 px-3 py-2 text-xs text-muted-foreground shadow-sm">
                    <span className="rounded-full bg-army-olive/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-army-olive">
                      File
                    </span>
                    <span className="truncate font-medium text-foreground">{activePreviewSourceFile.name}</span>
                  </div>
                )}
              </CardHeader>

              <CardContent className="flex flex-col gap-3 pt-3 pb-4 flex-1 overflow-hidden">
                <div className="flex items-center justify-between shrink-0">
                  <div className="flex items-center gap-1 rounded-[1.35rem] border border-border/50 bg-[linear-gradient(145deg,rgba(255,255,255,0.92),rgba(248,250,252,0.88))] p-1.5 shadow-sm dark:bg-[linear-gradient(145deg,rgba(24,24,27,0.88),rgba(39,39,42,0.72))]">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setPreviewZoomMultiplier((zoom) => Math.min(3, zoom + 0.15))}
                      className="h-8 w-8 rounded-xl p-0 hover:bg-muted/70"
                      disabled={!activePreviewPage}
                    >
                      <ZoomIn size={13} />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setPreviewZoomMultiplier((zoom) => Math.max(0.5, zoom - 0.15))}
                      className="h-8 w-8 rounded-xl p-0 hover:bg-muted/70"
                      disabled={!activePreviewPage}
                    >
                      <ZoomOut size={13} />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setPreviewZoomMultiplier(DEFAULT_PREVIEW_FIT_MULTIPLIER)}
                      title="Fit page"
                      className="h-8 w-8 rounded-xl p-0 hover:bg-muted/70"
                      disabled={!activePreviewPage}
                    >
                      <Maximize size={13} />
                    </Button>
                    <span className="rounded-full bg-background/80 px-2.5 py-1 text-xs tabular-nums text-muted-foreground shadow-sm">
                      {Math.round(previewScale * 100)}%
                    </span>
                  </div>
                  {activePreviewPage && (
                    <div className="flex items-center gap-1 rounded-[1.35rem] border border-border/50 bg-[linear-gradient(145deg,rgba(255,255,255,0.92),rgba(248,250,252,0.88))] p-1.5 shadow-sm dark:bg-[linear-gradient(145deg,rgba(24,24,27,0.88),rgba(39,39,42,0.72))]">
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={activePreviewIndex <= 0}
                        onClick={() => goToPreviewPage(activePreviewIndex - 1)}
                        className="h-8 w-8 rounded-xl p-0 hover:bg-muted/70"
                      >
                        <ChevronLeft size={13} />
                      </Button>
                      <span className="min-w-16 rounded-full bg-background/80 px-2 py-1 text-center text-xs tabular-nums text-muted-foreground shadow-sm">
                        {currentPreviewPageNumber} / {totalPreviewPages}
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={activePreviewIndex >= totalPreviewPages - 1}
                        onClick={() => goToPreviewPage(activePreviewIndex + 1)}
                        className="h-8 w-8 rounded-xl p-0 hover:bg-muted/70"
                      >
                        <ChevronRight size={13} />
                      </Button>
                    </div>
                  )}
                </div>

                <div
                  ref={viewerRef}
                  className={`flex-1 overflow-auto rounded-[1.5rem] border border-border/40 bg-[radial-gradient(circle_at_top,rgba(120,145,72,0.08),transparent_28%),linear-gradient(145deg,rgba(244,244,245,0.90),rgba(255,255,255,0.99))] px-4 py-5 select-none shadow-inner dark:bg-[radial-gradient(circle_at_top,rgba(120,145,72,0.10),transparent_30%),linear-gradient(145deg,rgba(39,39,42,0.92),rgba(24,24,27,0.99))] ${
                    activePreviewPage ? 'cursor-grab active:cursor-grabbing' : ''
                  }`}
                  onMouseDown={handleMouseDown}
                  onMouseMove={handleMouseMove}
                  onMouseUp={stopDragging}
                  onMouseLeave={stopDragging}
                >
                  {activePreviewPage && activePreviewSourceFile ? (
                    <div className="mx-auto flex min-h-full w-fit max-w-full items-center justify-center">
                      <Document
                        key={activePreviewSourceFile.id}
                        file={activePreviewSourceFile.url}
                        onLoadError={() => setPreviewError('Failed to load page.')}
                        loading={
                          <div className="flex h-48 w-48 items-center justify-center">
                            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                          </div>
                        }
                      >
                        <Page
                          key={`${activePreviewPage.id}-${activePreviewPage.rotation}`}
                          pageNumber={activePreviewPage.originalIndex + 1}
                          scale={previewScale}
                          rotate={activePreviewPage.rotation}
                          renderTextLayer={false}
                          renderAnnotationLayer={false}
                          onLoadSuccess={(loadedPage) => {
                            const appliedRotation = (((loadedPage.rotate ?? 0) + activePreviewPage.rotation) % 360 + 360) % 360;
                            const viewport = loadedPage.getViewport({ scale: 1, rotation: appliedRotation });
                            setPreviewPageSize({ width: viewport.width, height: viewport.height });
                          }}
                        />
                      </Document>
                      {previewError && (
                        <p className="text-destructive text-xs p-2">{previewError}</p>
                      )}
                    </div>
                  ) : (
                    <div className="flex h-full items-center justify-center px-6 text-center text-muted-foreground">
                      <div className="w-full max-w-sm space-y-3 rounded-[1.6rem] border border-dashed border-border/60 bg-background/55 px-6 py-8 shadow-sm">
                        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-army-olive/20 bg-army-olive/8">
                          <Eye className="h-7 w-7 text-army-olive/70" />
                        </div>
                        <p className="font-medium text-foreground">No page selected</p>
                        <p className="text-sm">Click a page in the grid to preview.</p>
                      </div>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default OrganizePdfPage;
