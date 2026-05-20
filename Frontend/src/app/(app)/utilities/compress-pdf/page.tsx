'use client';

import React, {
  useState,
  useRef,
  useEffect,
  useCallback,
  useMemo,
} from "react";
import {
  Card, CardContent, CardHeader, CardTitle, CardDescription,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import { Badge } from "@/Components/UI/Badge";
import {
  FileArchive, Download, ZoomIn, ZoomOut,
  ChevronLeft, ChevronRight, Loader2, Maximize, Eye, RotateCcw,
} from "lucide-react";

import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { toast } from "@/Hooks/useToast";
import { compressPdf } from "@/lib/constants";
import axios from "axios";
import UtilityFileUpload from "@/Components/UI/UtilityFileUpload";
import ProcessingOverlay from "@/Components/UI/ProcessingOverlay";
import { Document, Page, pdfjs } from "react-pdf";
import 'react-pdf/dist/Page/TextLayer.css';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import { validateFile } from "@/lib/utilityHelpers";

pdfjs.GlobalWorkerOptions.workerSrc =
  new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

/* ─────────────────────────── helpers ─────────────────────────── */

const formatSize = (bytes: number) => {
  const mb = bytes / (1024 * 1024);
  return mb >= 0.1 ? `${mb.toFixed(2)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
};

const reductionPercent = (original: number, compressed: number) =>
  `${(((original - compressed) / original) * 100).toFixed(1)}%`;

/* ─────────────────────────── types ─────────────────────────── */

type PreviewMode = "original" | "compressed";

interface DragState {
  active: boolean;
  startX: number;
  startY: number;
  scrollLeft: number;
  scrollTop: number;
}

/* ─────────────────────────── component ─────────────────────────── */

const CompressPdf = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [originalUrl, setOriginalUrl] = useState<string | null>(null);
  const [compressedUrl, setCompressedUrl] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [numPages, setNumPages] = useState(0);
  const [pageNumber, setPageNumber] = useState(1);
  const [zoom, setZoom] = useState(0.8);
  const [originalSize, setOriginalSize] = useState<number | null>(null);
  const [compressedSize, setCompressedSize] = useState<number | null>(null);
  const [previewMode, setPreviewMode] = useState<PreviewMode>("original");
  const [pdfError, setPdfError] = useState<string | null>(null);

  const viewerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<DragState>({
    active: false,
    startX: 0,
    startY: 0,
    scrollLeft: 0,
    scrollTop: 0,
  });

  /* ── active preview URL ── */
  const activeUrl = previewMode === "compressed" && compressedUrl
    ? compressedUrl
    : originalUrl;

  /* ── memoised stats ── */
  const stats = useMemo(() => {
    if (!originalSize || !compressedSize) return null;
    return {
      original: formatSize(originalSize),
      compressed: formatSize(compressedSize),
      reduction: reductionPercent(originalSize, compressedSize),
      savedBytes: originalSize - compressedSize,
    };
  }, [originalSize, compressedSize]);

  /* ── reset all state ── */
  const handleReset = useCallback(() => {
    setOriginalUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setCompressedUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setSelectedFile(null);
    setOriginalSize(null);
    setCompressedSize(null);
    setPageNumber(1);
    setNumPages(0);
    setZoom(0.8);
    setPreviewMode("original");
    setPdfError(null);
  }, []);

  /* ── file select ── */
  const handleFileSelect = useCallback((file: File | null) => {
    // revoke previous object URLs to prevent memory leaks
    setOriginalUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setCompressedUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });

    if (!file) {
      setSelectedFile(null);
      setOriginalSize(null);
      setCompressedSize(null);
      setPageNumber(1);
      setNumPages(0);
      setPdfError(null);
      return;
    }

    // Validate file extension and size
    const validation = validateFile(file, ['.pdf']);
    if (!validation.valid) {
      toast({
        title: 'Invalid file',
        description: validation.error || 'Invalid file',
        variant: 'destructive',
      });
      setSelectedFile(null);
      setOriginalSize(null);
      setCompressedSize(null);
      setPageNumber(1);
      setNumPages(0);
      setPdfError(null);
      return;
    }

    setSelectedFile(file);
    setOriginalUrl(URL.createObjectURL(file));
    setOriginalSize(file.size);
    setCompressedSize(null);
    setPageNumber(1);
    setPreviewMode("original");
    setPdfError(null);
  }, []);

  /* ── cleanup on unmount ── */
  useEffect(() => {
    return () => {
      setOriginalUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
      setCompressedUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    };
  }, []);

  /* ── compress ── */
  const handleCompress = async () => {
    if (!selectedFile) return;

    setIsProcessing(true);
    setPdfError(null);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await axios.post(compressPdf, formData, {
        responseType: "blob",
        withCredentials: true,
      });

      const blob = new Blob([response.data], { type: "application/pdf" });

      // ✅ Read actual sizes from backend headers, not blob.size
      const originalSizeHeader   = response.headers["x-original-size"];
      const compressedSizeHeader = response.headers["x-compressed-size"];

      setCompressedUrl(prev => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blob);
      });

      // Use headers if available, fall back to blob.size
      setOriginalSize(
        originalSizeHeader ? parseInt(originalSizeHeader) : selectedFile.size
      );
      setCompressedSize(
        compressedSizeHeader ? parseInt(compressedSizeHeader) : blob.size
      );

      setPreviewMode("compressed");

      toast({ title: "Compression complete", description: "PDF compressed successfully." });

    } catch (err) {
      let errorMessage = 'Server error during compression';
      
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

      toast({ title: "Compression failed", description: errorMessage, variant: "destructive" });

    } finally {
      setIsProcessing(false);
    }
  };

  /* ── download ── */
  const handleDownload = useCallback(() => {
    if (!compressedUrl || !selectedFile) return;
    const a = document.createElement("a");
    a.href = compressedUrl;
    a.download = selectedFile.name.replace(/\.pdf$/i, "_compressed.pdf");
    a.click();
  }, [compressedUrl, selectedFile]);

  /* ── zoom via Ctrl+scroll ── */
  useEffect(() => {
    const container = viewerRef.current;
    if (!container) return;

    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      setZoom(z => Math.min(Math.max(z - e.deltaY * 0.001, 0.5), 3));
    };

    container.addEventListener("wheel", onWheel, { passive: false });
    return () => container.removeEventListener("wheel", onWheel);
  }, []);

  /* ── keyboard page navigation (only when a PDF is loaded) ── */
  useEffect(() => {
    if (!numPages) return;

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") setPageNumber(p => Math.min(numPages, p + 1));
      if (e.key === "ArrowLeft")  setPageNumber(p => Math.max(1, p - 1));
    };

    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [numPages]);

  /* ── drag-to-pan (using a ref avoids stale closure issues) ── */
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

  /* ─────────────── render ─────────────── */

  return (
    <DashboardLayout
      title="COMPRESS PDF"
      description="Reduce PDF file size while maintaining quality"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Compressing PDF"
        description="Optimising file size…"
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[84vh]">

        {/* ── LEFT: upload + controls ── */}
        <Card className="flex flex-col bg-gradient-to-b from-card to-card/80 border border-border/60 shadow-lg shadow-black/10 dark:shadow-black/30">
          <CardHeader className="border-b border-border/40 pb-4">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="flex items-center gap-2 text-foreground">
                  <span className="p-1.5 rounded-md bg-primary/10 text-primary">
                    <FileArchive className="h-4 w-4" />
                  </span>
                  Upload PDF
                </CardTitle>
                <CardDescription className="mt-1">Select a PDF to compress</CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-4 flex flex-col pt-5">
            <UtilityFileUpload
              selectedFile={selectedFile}
              onFileSelect={handleFileSelect}
              acceptedFormats=".pdf"
              title="Choose PDF"
              description="Drop or browse your PDF"
            />

            <div className="flex gap-3 items-center">
              <Button
                onClick={handleCompress}
                disabled={!selectedFile || isProcessing}
                className="flex-1"
                variant="gradient"
              >
                {isProcessing ? (
                  <><Loader2 className="animate-spin mr-2 h-4 w-4" /> Compressing…</>
                ) : (
                  <><FileArchive className="mr-2 h-4 w-4" /> Compress PDF</>
                )}
              </Button>

              {/* Reset button — aligned right after compress button */}
              {selectedFile && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={handleReset}
                  className="gap-1.5 text-muted-foreground hover:text-destructive hover:border-destructive/50 transition-colors"
                  title="Reset and start over"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </Button>
              )}
            </div>

            {compressedUrl && (
              <Button onClick={handleDownload} className="w-full" variant="gradient">
                <Download className="mr-2 h-4 w-4" />
                Download Compressed PDF
              </Button>
            )}

            {/* stats panel */}
            {stats && (
              <div className="rounded-xl border border-border/50 bg-gradient-to-br from-muted/60 to-muted/30 p-4 text-sm space-y-2.5 shadow-inner">
                <Row label="Original"   value={stats.original} />
                <Row label="Compressed" value={stats.compressed} />
                <div className="flex justify-between items-center pt-2 border-t border-border/50">
                  <span className="text-green-600 dark:text-green-400 font-semibold">Size reduction</span>
                  <Badge
                    variant="outline"
                    className="text-green-600 dark:text-green-400 border-green-500/40 bg-green-500/10 font-semibold px-2.5"
                  >
                    −{stats.reduction}
                  </Badge>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* ── RIGHT: preview ── */}
        <Card className="flex flex-col overflow-hidden bg-gradient-to-b from-card to-card/80 border border-border/60 shadow-lg shadow-black/10 dark:shadow-black/30">
          <CardHeader className="border-b border-border/40 pb-4">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="text-foreground">Preview</CardTitle>
                <CardDescription className="mt-1">
                  {compressedUrl ? "Toggle between versions" : "Upload a PDF to preview"}
                </CardDescription>
              </div>

              {/* original / compressed toggle */}
              {compressedUrl && (
                <div className="flex rounded-lg border border-border/60 overflow-hidden text-xs font-medium shadow-sm">
                  {(["original", "compressed"] as PreviewMode[]).map(mode => (
                    <button
                      key={mode}
                      onClick={() => setPreviewMode(mode)}
                      className={`px-3 py-1.5 capitalize transition-all duration-150 ${
                        previewMode === mode
                          ? "bg-primary text-primary-foreground shadow-inner"
                          : "hover:bg-muted/70 text-muted-foreground"
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </CardHeader>

          <CardContent className="flex flex-col h-full gap-3 pt-4">
            {/* zoom + pagination toolbar */}
            <div className="flex items-center justify-between shrink-0">
              <div className="flex gap-1 items-center">
                <Button size="sm" variant="outline" onClick={() => setZoom(z => Math.min(3, z + 0.2))}
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70">
                  <ZoomIn size={13} />
                </Button>
                <Button size="sm" variant="outline" onClick={() => setZoom(z => Math.max(0.5, z - 0.2))}
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70">
                  <ZoomOut size={13} />
                </Button>
                <Button size="sm" variant="outline" onClick={() => setZoom(0.8)} title="Reset zoom"
                  className="h-7 w-7 p-0 border-border/50 hover:bg-muted/70">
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
                ${activeUrl ? "cursor-grab active:cursor-grabbing" : ""}
              `}
              onMouseDown={handleMouseDown}
              onMouseUp={handleMouseUp}
              onMouseLeave={handleMouseLeave}
              onMouseMove={handleMouseMove}
            >
              {activeUrl ? (
                <div className="inline-block border border-border/40 rounded-xl bg-white dark:bg-zinc-900 shadow-xl shadow-black/15 p-2 min-w-fit">
                  <div className="text-[10px] text-center text-muted-foreground mb-1 uppercase tracking-widest font-medium">
                    {previewMode}
                  </div>
                  <Document
                    file={activeUrl}
                    onLoadSuccess={({ numPages }) => setNumPages(numPages)}
                    onLoadError={() => setPdfError("Failed to load PDF preview.")}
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
                  <p className="text-sm opacity-60">No PDF selected</p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

      </div>
    </DashboardLayout>
  );
};

/* ── tiny presentational helper ── */
const Row = ({ label, value }: { label: string; value: string }) => (
  <div className="flex justify-between items-center">
    <span className="text-muted-foreground">{label}</span>
    <span className="font-semibold text-foreground tabular-nums">{value}</span>
  </div>
);

export default CompressPdf;
