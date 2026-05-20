'use client';

import React, {
  useState,
  useRef,
  useEffect,
  useCallback,
} from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import {
  Image as ImageIcon,
  Download,
  Loader2,
  AlertCircle,
  X,
  FileText,
  ArrowUp,
  ArrowDown,
  Eye,
  ZoomIn,
  ZoomOut,
  Maximize,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
} from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { jpegToPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import { validateFile } from '@/lib/utilityHelpers';

pdfjs.GlobalWorkerOptions.workerSrc =
  new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url).toString();

/* ─────────────────────────── types ─────────────────────────── */

interface DragState {
  active: boolean;
  startX: number;
  startY: number;
  scrollLeft: number;
  scrollTop: number;
}

/* ─────────────────────────── component ─────────────────────────── */

const JpegToPdf = () => {
  const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [convertedFileUrl, setConvertedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  /* ── preview state (ported from CompressPdf) ── */
  const [numPages, setNumPages] = useState(0);
  const [pageNumber, setPageNumber] = useState(1);
  const [zoom, setZoom] = useState(0.8);
  const [pdfError, setPdfError] = useState<string | null>(null);

  const viewerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<DragState>({
    active: false,
    startX: 0,
    startY: 0,
    scrollLeft: 0,
    scrollTop: 0,
  });

  /* ── cleanup on unmount ── */
  useEffect(() => {
    return () => {
      setConvertedFileUrl(prev => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
    };
  }, []);

  /* ── zoom via Ctrl+scroll ── */
  useEffect(() => {
    const container = viewerRef.current;
    if (!container) return;

    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      setZoom(z => Math.min(Math.max(z - e.deltaY * 0.001, 0.5), 3));
    };

    container.addEventListener('wheel', onWheel, { passive: false });
    return () => container.removeEventListener('wheel', onWheel);
  }, []);

  /* ── keyboard page navigation ── */
  useEffect(() => {
    if (!numPages) return;

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') setPageNumber(p => Math.min(numPages, p + 1));
      if (e.key === 'ArrowLeft')  setPageNumber(p => Math.max(1, p - 1));
    };

    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [numPages]);

  /* ── drag-to-pan ── */
  const handleMouseDown = (e: React.MouseEvent) => {
    const container = viewerRef.current;
    if (!container) return;
    dragRef.current = {
      active: true,
      startX: e.pageX - container.offsetLeft,
      startY: e.pageY - container.offsetTop,
      scrollLeft: container.scrollLeft,
      scrollTop: container.scrollTop,
    };
  };

  const handleMouseUp    = () => { dragRef.current.active = false; };
  const handleMouseLeave = () => { dragRef.current.active = false; };

  const handleMouseMove = (e: React.MouseEvent) => {
    const drag = dragRef.current;
    if (!drag.active || !viewerRef.current) return;
    e.preventDefault();
    const x = e.pageX - viewerRef.current.offsetLeft;
    const y = e.pageY - viewerRef.current.offsetTop;
    viewerRef.current.scrollLeft = drag.scrollLeft - (x - drag.startX);
    viewerRef.current.scrollTop  = drag.scrollTop  - (y - drag.startY);
  };

  /* ── file select ── */
  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (files) {
      const allowedExtensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'];
      const validFiles: File[] = [];
      const invalidFiles: string[] = [];

      Array.from(files).forEach((file) => {
        const validation = validateFile(file, allowedExtensions, MAX_IMAGE_BYTES);
        if (validation.valid) {
          validFiles.push(file);
        } else {
          invalidFiles.push(`${file.name}: ${validation.error}`);
        }
      });

      if (invalidFiles.length > 0) {
        toast({
          title: 'Invalid files detected',
          description: invalidFiles[0], // Show first error
          variant: 'destructive',
        });
      }

      if (validFiles.length > 0) {
        setSelectedFiles((prev) => [...prev, ...validFiles]);
      }
      
      setError(null);
      setConvertedFileUrl(null);
      setPdfError(null);
      event.target.value = '';
    }
  };

  const removeFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const moveFileUp = (index: number) => {
    if (index === 0) return;
    setSelectedFiles((prev) => {
      const newFiles = [...prev];
      [newFiles[index - 1], newFiles[index]] = [newFiles[index], newFiles[index - 1]];
      return newFiles;
    });
  };

  const moveFileDown = (index: number) => {
    if (index === selectedFiles.length - 1) return;
    setSelectedFiles((prev) => {
      const newFiles = [...prev];
      [newFiles[index], newFiles[index + 1]] = [newFiles[index + 1], newFiles[index]];
      return newFiles;
    });
  };

  /* ── convert ── */
  const handleConvert = async () => {
    if (selectedFiles.length === 0) {
      toast({
        title: 'No files selected',
        description: 'Please select at least one image file to convert.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);
    setPdfError(null);

    try {
      const formData = new FormData();
      selectedFiles.forEach((file) => {
        formData.append('files', file);
      });

      const response = await axios.post(jpegToPdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const blob = new Blob([response.data], { type: 'application/pdf' });

      setConvertedFileUrl(prev => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blob);
      });

      // Reset preview state for new PDF
      setPageNumber(1);
      setNumPages(0);
      setZoom(0.8);

      toast({
        title: 'Conversion successful',
        description: `${selectedFiles.length} image(s) have been converted to PDF.`,
      });
    } catch (err) {
      let errorMessage = 'Failed to convert images. Please try again.';
      
      // Handle axios error responses
      if (axios.isAxiosError(err)) {
        if (err.response?.status === 400 || err.response?.status === 500) {
          if (err.response.data instanceof Blob) {
            const text = await err.response.data.text();
            try {
              const jsonData = JSON.parse(text);
              errorMessage = jsonData.error || errorMessage;
            } catch {
              errorMessage = text || errorMessage;
            }
          } else if (typeof err.response.data === 'object' && 'error' in err.response.data) {
            errorMessage = (err.response.data as { error: string }).error;
          }
        }
      }
      
      setError(errorMessage);
      toast({
        title: 'Conversion failed',
        description: errorMessage,
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  /* ── download ── */
  const handleDownload = useCallback(() => {
    if (!convertedFileUrl) return;
    const a = document.createElement('a');
    a.href = convertedFileUrl;
    a.download = 'images.pdf';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    toast({
      title: 'Download started',
      description: 'Your PDF document is being downloaded.',
    });
  }, [convertedFileUrl]);

  /* ── reset ── */
  const resetForm = useCallback(() => {
    setConvertedFileUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setSelectedFiles([]);
    setError(null);
    setPdfError(null);
    setPageNumber(1);
    setNumPages(0);
    setZoom(0.8);
  }, []);

  /* ─────────────── render ─────────────── */

  return (
    <DashboardLayout
      title="IMAGE TO PDF CONVERTER"
      description="Convert multiple images into a single PDF document"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Converting Images to PDF"
        description="Creating your PDF document, please wait..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">

        {/* ── LEFT: upload + controls ── */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ImageIcon className="h-5 w-5 text-army-olive" />
              Upload Images
            </CardTitle>
            <CardDescription>Select JPEG/PNG images to convert to PDF</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-8 text-center space-y-4 bg-muted/30 dark:bg-army-olive/10">
              <div className="mx-auto w-16 h-16 rounded-full bg-army-olive/10 flex items-center justify-center">
                <ImageIcon className="h-8 w-8 text-army-olive" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium">Choose image files</h3>
                <p className="text-sm text-muted-foreground">
                  Select JPEG, JPG or PNG images to convert
                </p>
                <p className="text-xs text-muted-foreground">Max file size: 10MB per file</p>
              </div>
              <div className="space-y-4">
                <Input
                  id="file-upload"
                  type="file"
                  accept=".jpg,.jpeg,.png"
                  onChange={handleFileSelect}
                  className="hidden"
                  multiple
                />
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs"
                  onClick={() => document.getElementById('file-upload')?.click()}
                >
                  <ImageIcon size={14} className="mr-1" /> Add Image Files
                </Button>
              </div>
            </div>

            {selectedFiles.length > 0 && (
              <div className="space-y-2">
                <p className="text-sm font-medium">Selected Files ({selectedFiles.length})</p>
                <div className="max-h-[180px] overflow-y-auto custom-scrollbar space-y-2 pr-2">
                  {selectedFiles.map((file, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-3 bg-army-olive/10 dark:bg-army-olive/30 rounded-lg border border-army-olive/20"
                    >
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <ImageIcon className="h-4 w-4 text-army-olive dark:text-black flex-shrink-0" />
                        <span className="text-sm font-medium truncate">
                          {index + 1}. {file.name}
                        </span>
                      </div>
                      <div className="flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 w-7 p-0"
                          onClick={() => moveFileUp(index)}
                          disabled={index === 0}
                        >
                          <ArrowUp className="h-3 w-3" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 w-7 p-0"
                          onClick={() => moveFileDown(index)}
                          disabled={index === selectedFiles.length - 1}
                        >
                          <ArrowDown className="h-3 w-3" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 w-7 p-0 text-red-600 dark:text-red-500"
                          onClick={() => removeFile(index)}
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {error && (
              <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/5 p-3 rounded-lg">
                <AlertCircle className="h-4 w-4" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex gap-3">
              <Button
                onClick={handleConvert}
                disabled={selectedFiles.length === 0 || isProcessing}
                className="flex-1"
                variant="gradient"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Converting...
                  </>
                ) : (
                  <>
                    <FileText className="h-4 w-4 mr-2" />
                    Convert to PDF ({selectedFiles.length})
                  </>
                )}
              </Button>
              <Button onClick={resetForm} variant="outline" disabled={isProcessing} className="gap-1.5 text-muted-foreground hover:text-destructive hover:border-destructive/50 transition-colors">
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </Button>
            </div>

            {convertedFileUrl && (
              <Button onClick={handleDownload} variant="gradient" className="w-full">
                <Download className="h-4 w-4 mr-2" />
                Download PDF Document
              </Button>
            )}
          </CardContent>
        </Card>

        {/* ── RIGHT: preview ── */}
        <Card className="flex flex-col overflow-hidden bg-gradient-to-b from-card to-card/80 border border-border/60 shadow-lg shadow-black/10 dark:shadow-black/30">
          <CardHeader className="border-b border-border/40 pb-4">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <FileText className="h-5 w-5 text-army-olive" />
                  Preview
                </CardTitle>
                <CardDescription className="mt-1">
                  {convertedFileUrl ? 'Scroll, zoom or drag to explore' : 'Convert images to preview the PDF'}
                </CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="flex flex-col h-full gap-3 pt-4">
            {/* zoom + pagination toolbar */}
            <div className="flex items-center justify-between shrink-0">
              <div className="flex gap-1 items-center">
                <Button
                  size="sm" variant="outline"
                  onClick={() => setZoom(z => Math.min(3, z + 0.2))}
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70"
                >
                  <ZoomIn size={13} />
                </Button>
                <Button
                  size="sm" variant="outline"
                  onClick={() => setZoom(z => Math.max(0.5, z - 0.2))}
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70"
                >
                  <ZoomOut size={13} />
                </Button>
                <Button
                  size="sm" variant="outline"
                  onClick={() => setZoom(0.8)}
                  title="Reset zoom"
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70"
                >
                  <Maximize size={13} />
                </Button>
                <span className="text-xs text-muted-foreground px-1.5 tabular-nums">
                  {Math.round(zoom * 100)}%
                </span>
              </div>

              {numPages > 0 && (
                <div className="flex items-center gap-1">
                  <Button
                    size="sm" variant="outline"
                    disabled={pageNumber <= 1}
                    onClick={() => setPageNumber(p => p - 1)}
                    className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70"
                  >
                    <ChevronLeft size={13} />
                  </Button>
                  <span className="text-xs w-16 text-center text-muted-foreground tabular-nums">
                    {pageNumber} / {numPages}
                  </span>
                  <Button
                    size="sm" variant="outline"
                    disabled={pageNumber >= numPages}
                    onClick={() => setPageNumber(p => p + 1)}
                    className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70"
                  >
                    <ChevronRight size={13} />
                  </Button>
                </div>
              )}
            </div>

            {/* scrollable PDF viewer */}
            <div
              ref={viewerRef}
              className={`flex-1 overflow-auto rounded-xl border border-border/30 bg-gradient-to-br from-muted/40 to-muted/20 p-4 select-none shadow-inner
                ${convertedFileUrl ? 'cursor-grab active:cursor-grabbing' : ''}
              `}
              onMouseDown={handleMouseDown}
              onMouseUp={handleMouseUp}
              onMouseLeave={handleMouseLeave}
              onMouseMove={handleMouseMove}
            >
              {convertedFileUrl ? (
                <div className="inline-block border border-border/40 rounded-xl bg-white dark:bg-zinc-900 shadow-xl shadow-black/15 p-2 min-w-fit">
                  <Document
                    file={convertedFileUrl}
                    onLoadSuccess={({ numPages }) => {
                      setNumPages(numPages);
                      setPageNumber(1);
                    }}
                    onLoadError={() => setPdfError('Failed to load PDF preview.')}
                    loading={
                      <div className="flex items-center justify-center h-48 w-48">
                        <Loader2 className="animate-spin h-6 w-6 text-muted-foreground" />
                      </div>
                    }
                  >
                    <Page
                      pageNumber={pageNumber}
                      scale={zoom}
                      renderTextLayer={false}
                      renderAnnotationLayer={false}
                    />
                  </Document>
                  {pdfError && (
                    <p className="text-destructive text-xs p-2">{pdfError}</p>
                  )}
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
                  <div className="p-4 rounded-full bg-muted/50 border border-border/40">
                    <Eye size={28} className="opacity-40" />
                  </div>
                  <p className="text-sm opacity-60">No PDF to preview</p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

      </div>
    </DashboardLayout>
  );
};

export default JpegToPdf;
