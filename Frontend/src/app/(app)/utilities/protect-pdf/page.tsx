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
  Shield,
  Download,
  Eye,
  EyeOff,
  Loader2,
  AlertCircle,
  Lock,
  ZoomIn,
  ZoomOut,
  Maximize,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
} from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { protectPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import UtilityFileUpload from '@/Components/UI/UtilityFileUpload';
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

const ProtectPdf = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [password, setPassword] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [protectedFileUrl, setProtectedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);

  /* ── preview state ── */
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
      setPreviewUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
      setProtectedFileUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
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
  const handleFileSelect = useCallback((file: File | null) => {
    setPreviewUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setProtectedFileUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });

    setError(null);
    setPdfError(null);
    setPageNumber(1);
    setNumPages(0);

    if (file) {
      // Validate file extension and size
      const validation = validateFile(file, ['.pdf']);
      if (!validation.valid) {
        setError(validation.error || 'Invalid file');
        toast({
          title: 'Invalid file',
          description: validation.error || 'Invalid file',
          variant: 'destructive',
        });
        setSelectedFile(null);
        return;
      }
      
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    } else {
      setSelectedFile(null);
    }
  }, []);

  /* ── protect ── */
  const handleProtect = async () => {
    if (!selectedFile) {
      toast({
        title: 'No file selected',
        description: 'Please select a PDF file to protect.',
        variant: 'destructive',
      });
      return;
    }

    if (!password || password.trim() === '') {
      toast({
        title: 'Password required',
        description: 'Please enter a password to protect the PDF.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);
    setPdfError(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      formData.append('password', password);

      const response = await axios.post(protectPdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const blob = new Blob([response.data], { type: 'application/pdf' });

      setProtectedFileUrl(prev => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blob);
      });

      toast({
        title: 'PDF protected successfully',
        description: 'Your PDF has been password protected.',
      });
    } catch (err) {
      let errorMessage = 'Failed to protect PDF. Please try again.';
      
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
        title: 'Protection failed',
        description: errorMessage,
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  /* ── download ── */
  const handleDownload = useCallback(() => {
    if (!protectedFileUrl) return;
    const a = document.createElement('a');
    a.href = protectedFileUrl;
    a.download = selectedFile?.name.replace('.pdf', '_protected.pdf') || 'protected.pdf';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    toast({
      title: 'Download started',
      description: 'Your protected PDF is being downloaded.',
    });
  }, [protectedFileUrl, selectedFile]);

  /* ── reset ── */
  const resetForm = useCallback(() => {
    setPreviewUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setProtectedFileUrl(prev => { if (prev) URL.revokeObjectURL(prev); return null; });
    setSelectedFile(null);
    setPassword('');
    setError(null);
    setPdfError(null);
    setPageNumber(1);
    setNumPages(0);
    setZoom(0.8);
  }, []);

  /* ── active preview URL: show original until protected version is ready ── */
  const activeUrl = previewUrl;

  /* ─────────────── render ─────────────── */

  return (
    <DashboardLayout
      title="PROTECT PDF"
      description="Secure your PDF documents with password protection"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Protecting PDF"
        description="Adding password protection to your document..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">

        {/* ── LEFT: upload + controls ── */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-5 w-5 text-army-olive" />
              Upload PDF
            </CardTitle>
            <CardDescription>Select a PDF file to protect with password</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <UtilityFileUpload
              selectedFile={selectedFile}
              onFileSelect={handleFileSelect}
              acceptedFormats=".pdf"
              title="Choose a PDF file"
              description="Upload your PDF document to secure"
            />

            <div className="space-y-2">
              <label htmlFor="password" className="text-sm font-medium flex items-center gap-2">
                <Lock className="h-4 w-4 text-army-olive" />
                Set Password
              </label>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password to set for this PDF"
                  className="bg-background dark:bg-army-olive/20 pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/5 p-3 rounded-lg">
                <AlertCircle className="h-4 w-4" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex gap-3">
              <Button
                onClick={handleProtect}
                disabled={!selectedFile || !password || isProcessing}
                className="flex-1"
                variant="gradient"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Protecting...
                  </>
                ) : (
                  <>
                    <Shield className="h-4 w-4 mr-2" />
                    Protect PDF
                  </>
                )}
              </Button>
              <Button onClick={resetForm} variant="outline" disabled={isProcessing} className="gap-1.5 text-muted-foreground hover:text-destructive hover:border-destructive/50 transition-colors">
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </Button>
            </div>

            {protectedFileUrl && (
              <Button onClick={handleDownload} variant="gradient" className="w-full">
                <Download className="h-4 w-4 mr-2" />
                Download Protected PDF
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
                  <Eye className="h-5 w-5 text-army-olive" />
                  Document Preview
                </CardTitle>
                <CardDescription className="mt-1">
                  {activeUrl ? 'Scroll, zoom or drag to explore' : 'Upload a PDF to preview'}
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
                ${activeUrl ? 'cursor-grab active:cursor-grabbing' : ''}
              `}
              onMouseDown={handleMouseDown}
              onMouseUp={handleMouseUp}
              onMouseLeave={handleMouseLeave}
              onMouseMove={handleMouseMove}
            >
              {activeUrl ? (
                <div className="inline-block border border-border/40 rounded-xl bg-white dark:bg-zinc-900 shadow-xl shadow-black/15 p-2 min-w-fit">
                  <Document
                    file={activeUrl}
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
                    <Shield size={28} className="opacity-40" />
                  </div>
                  <p className="text-sm opacity-60">No PDF selected</p>
                  <p className="text-xs opacity-40">Upload a PDF and it will appear here</p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

      </div>
    </DashboardLayout>
  );
};

export default ProtectPdf;
