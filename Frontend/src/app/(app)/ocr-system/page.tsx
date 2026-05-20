'use client';

import React, { useState, useRef, useEffect } from 'react';
import Image from 'next/image';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import {
  ScanText,
  Upload,
  Image as ImageIcon,
  Download,
  Loader2,
  AlertCircle,
  Eye,
  FileText,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  X,
  Sparkles,
  ZoomIn,
  ZoomOut,
  Maximize,
} from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { getOcrResponse, exportMarkdownDocument } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import { validateUploadLimit } from '@/lib/utilityHelpers';
import 'react-pdf/dist/Page/AnnotationLayer.css';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

interface OCRResult {
  extractedText: string;
  markdown: string;
  cleanedText: string;
}

const OCRSystem = () => {
  const MAX_FILE_BYTES = 30 * 1024 * 1024;
  const allowedExtensions = ['.png', '.jpg', '.jpeg', '.pdf', '.docx', '.doc'];
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [ocrResults, setOcrResults] = useState<OCRResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [previewFile, setPreviewFile] = useState<string | null>(null);
  const [showDownloadDropdown, setShowDownloadDropdown] = useState(false);
  const [showCleanedDownloadDropdown, setShowCleanedDownloadDropdown] = useState(false);
  const [pdfNumPages, setPdfNumPages] = useState<number>(0);
  const [pdfPageNumber, setPdfPageNumber] = useState(1);
  const [pdfZoom, setPdfZoom] = useState(1);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [isDraggingPreview, setIsDraggingPreview] = useState(false);
  const [dragStartPos, setDragStartPos] = useState({ x: 0, y: 0 });
  const [scrollStartPos, setScrollStartPos] = useState({ left: 0, top: 0 });
  const fileInputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const cleanedDropdownRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setShowDownloadDropdown(false);
      }
      if (cleanedDropdownRef.current && !cleanedDropdownRef.current.contains(event.target as Node)) {
        setShowCleanedDownloadDropdown(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    const errors: string[] = [];
    const validFiles = files.filter((file) => {
      const validation = validateUploadLimit(file, MAX_FILE_BYTES, allowedExtensions);
      if (!validation.valid) {
        errors.push(validation.error || 'File upload not allowed.');
        return false;
      }
      return true;
    });

    if (errors.length > 0) {
      const message = errors[0];
      toast({
        title: 'File upload not allowed',
        description: message,
        variant: 'destructive',
      });
      setError(message);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }

    if (validFiles.length > 0) {
      setSelectedFiles((prev) => [...prev, ...validFiles]);
      setError(null);

      if (validFiles.length > 0 && !previewFile) {
        const firstFile = validFiles[0];
        setPreviewError(null);
        setPdfPageNumber(1);
        setPdfZoom(1);
        if (firstFile.type.startsWith('image/')) {
          const reader = new FileReader();
          reader.onload = (e) => setPreviewFile(e.target?.result as string);
          reader.readAsDataURL(firstFile);
        } else if (firstFile.type === 'application/pdf') {
          const reader = new FileReader();
          reader.onload = (e) => setPreviewFile(e.target?.result as string);
          reader.readAsDataURL(firstFile);
        } else {
          setPreviewFile('document');
        }
      }
    }

    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const removeFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
    if (selectedFiles.length === 1) {
      setPreviewFile(null);
      setPreviewError(null);
      setPdfPageNumber(1);
      setPdfNumPages(0);
    }
  };

  const handleOCRProcess = async () => {
    if (selectedFiles.length === 0) {
      toast({
        title: 'No files selected',
        description: 'Please select at least one file to process.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);

    try {
      const results: OCRResult[] = [];

      for (let i = 0; i < selectedFiles.length; i++) {
        const file = selectedFiles[i];
        const formData = new FormData();
        formData.append('file', file);

        const response = await axios.post(getOcrResponse, formData, {
          withCredentials: true,
        });

        const responseData = response.data;
        const ocrText = typeof responseData === 'string' ? responseData : responseData.ocr_text || '';
        const llmCleanedText = typeof responseData === 'string' ? '' : responseData.cleaned_text || '';

        const cleanedMarkdown = ocrText
          .replace(/^# Document Extraction\s*\n\n/, '')
          .replace(/\*\*Source:\*\*.*?\n\n---\s*\n\n/, '')
          .replace(/## Page \d+\s*\n\n/g, '')
          .replace(/## Content\s*\n\n/g, '')
          .trim();

        const extractedText = cleanedMarkdown
          .replace(/\*\*(.*?)\*\*/g, '$1')
          .replace(/\*(.*?)\*/g, '$1')
          .replace(/#+\s*/g, '')
          .trim();

        results.push({ extractedText, markdown: cleanedMarkdown, cleanedText: llmCleanedText });
      }

      setOcrResults(results);
      toast({
        title: 'OCR completed',
        description: `Successfully processed ${selectedFiles.length} file(s).`,
      });
    } catch (error) {
      setError('Failed to process files. Please try again.');
      toast({
        title: 'Error',
        description: error instanceof Error ? error.message : 'Failed to extract text from files.',
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDownloadResults = async (format: 'markdown' | 'txt' | 'pdf', source: 'extracted' | 'cleaned' = 'extracted') => {
    if (selectedFiles.length === 0) {
      toast({
        title: 'No files to process',
        description: 'Please select and process files first.',
        variant: 'destructive',
      });
      return;
    }

    if (ocrResults.length === 0) {
      toast({
        title: 'No results available',
        description: 'Please process files first.',
        variant: 'destructive',
      });
      return;
    }

    let content: string;
    let mimeType: string;
    let fileExtension: string;
    let description: string;

    if (format === 'txt') {
      content = ocrResults
        .map((result) => source === 'cleaned' ? result.cleanedText : result.extractedText)
        .join('\n\n---\n\n');
      mimeType = 'text/plain';
      fileExtension = 'txt';
      description = 'Text file downloaded successfully.';
    } else {
      content = ocrResults
        .map((result) => source === 'cleaned' ? result.cleanedText : result.markdown)
        .join('\n\n---\n\n');
      mimeType = 'text/markdown';
      fileExtension = 'md';
      description = 'Markdown file downloaded successfully.';
    }

    if (format === 'pdf') {
      try {
        toast({
          title: 'Generating PDF',
          description: 'Please wait while we generate your PDF...',
        });
        const response = await axios.post(exportMarkdownDocument, {
          markdown: content,
          title: `OCR Results (${source})`,
          format: 'pdf'
        }, {
          responseType: 'blob',
          withCredentials: true
        });

        const blob = new Blob([response.data], { type: 'application/pdf' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `ocr_${source}_results_${new Date().toISOString().split('T')[0]}.pdf`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        
        toast({
          title: 'Download completed',
          description: 'PDF file downloaded successfully.',
        });
      } catch (err) {
        toast({
          title: 'Download failed',
          description: 'Failed to generate PDF.',
          variant: 'destructive'
        });
      }
      return;
    }

    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ocr_${source}_results_${new Date().toISOString().split('T')[0]}.${fileExtension}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    toast({
      title: 'Download completed',
      description: description,
    });
  };

  const handlePreviewMouseDown = (e: React.MouseEvent) => {
    if (!viewerRef.current) {
      return;
    }
    setIsDraggingPreview(true);
    setDragStartPos({ x: e.clientX, y: e.clientY });
    setScrollStartPos({
      left: viewerRef.current.scrollLeft,
      top: viewerRef.current.scrollTop,
    });
  };

  const handlePreviewMouseMove = (e: React.MouseEvent) => {
    if (!isDraggingPreview || !viewerRef.current) {
      return;
    }
    const deltaX = e.clientX - dragStartPos.x;
    const deltaY = e.clientY - dragStartPos.y;
    viewerRef.current.scrollLeft = scrollStartPos.left - deltaX;
    viewerRef.current.scrollTop = scrollStartPos.top - deltaY;
  };

  const handlePreviewMouseUp = () => {
    setIsDraggingPreview(false);
  };

  // const showFilePreview = (file: File) => {
  //   if (file.type.startsWith('image/')) {
  //     const reader = new FileReader();
  //     reader.onload = (e) => setPreviewFile(e.target?.result as string);
  //     reader.readAsDataURL(file);
  //   } else if (file.type === 'application/pdf') {
  //     const reader = new FileReader();
  //     reader.onload = (e) => setPreviewFile(e.target?.result as string);
  //     reader.readAsDataURL(file);
  //   } else {
  //     setPreviewFile('document');
  //   }
  // };

  return (
    <DashboardLayout
      title="OCR SYSTEM"
      description="Optical Character Recognition for text extraction from documents"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Processing Images"
        description="Extracting text from your images using OCR technology..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-[460px_minmax(0,1fr)_minmax(0,1fr)] gap-4 h-[83dvh]">
        {/* Column 1: Upload + Preview */}
        <div className="flex flex-col gap-3 h-full min-h-0 min-w-0 w-full">
          {/* Upload Card - Compact */}
          <Card className="flex-shrink-0">
            <CardHeader className="pb-2 pt-4 px-4">
              <CardTitle className="flex items-center gap-2 text-sm">       
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 px-4 pb-2 pt-0">
              <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-2 text-center bg-muted/30 dark:bg-army-olive/10">
                <Input
                  ref={fileInputRef}
                  type="file"
                  accept=".png,.jpg,.jpeg,.pdf,.docx,.doc"
                  multiple={false}
                  disabled={selectedFiles.length >= 1}
                  onChange={handleFileSelect}
                  className="hidden"
                />
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={selectedFiles.length >= 1}
                >
                  <Upload size={14} className="mr-1" /> Upload Document
                </Button>
                <p className="text-[11px] text-muted-foreground mt-1">PNG, JPG, PDF, DOCX</p>
                <p className="text-xs text-muted-foreground">Max file size: 30MB</p>
              </div>

              {selectedFiles.length > 0 && (
                <div className="flex items-center gap-2 text-xs bg-army-olive/20 dark:bg-army-olive/30 p-2 rounded">
                  {selectedFiles[0].type.startsWith('image/') ? (
                    <ImageIcon className="h-3 w-3 text-army-olive" />
                  ) : (
                    <FileText className="h-3 w-3 text-army-olive" />
                  )}
                  <span className="flex-1 truncate font-medium text-foreground">
                    {selectedFiles[0].name}
                  </span>
                  <span className="text-muted-foreground">({(selectedFiles[0].size / 1024).toFixed(0)}KB)</span>
                  <X
                    onClick={() => removeFile(0)}
                    className="cursor-pointer text-red-600 dark:text-black flex-shrink-0"
                    size={16}
                  />
                </div>
              )}

              {error && (
                <div className="flex items-center gap-2 text-xs text-destructive bg-destructive/5 p-2 rounded">
                  <AlertCircle className="h-3 w-3" />
                  <span>{error}</span>
                </div>
              )}

              <Button
                onClick={handleOCRProcess}
                disabled={selectedFiles.length === 0 || isProcessing}
                className="w-full"
                variant="gradient"
                size="sm"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-3 w-3 mr-1 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <ScanText className="h-3 w-3 mr-1" />
                    Extract Text
                  </>
                )}
              </Button>
            </CardContent>
          </Card>

          {/* Preview Card */}
          <Card className="flex-[1.35] min-h-0 w-full flex flex-col overflow-hidden">
            <CardHeader className="pb-2 pt-4 px-4">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Eye className="h-4 w-4 text-army-olive" />
                Document Preview
              </CardTitle>
            </CardHeader>
            <CardContent className="flex-1 min-h-0 overflow-hidden px-4 pb-4 pt-0">
              {previewFile ? (
                <div className="h-full w-full min-w-0 flex items-center justify-center">
                  {previewFile === 'document' ? (
                    <div className="text-center space-y-3">
                      <div className="mx-auto w-16 h-20 rounded-lg bg-army-olive/10 flex items-center justify-center">
                        <FileText className="h-8 w-8 text-army-olive" />
                      </div>
                      <div>
                        <p className="text-sm font-medium">Document Selected</p>
                        <p className="text-xs text-muted-foreground">
                          {selectedFiles.length > 0 && selectedFiles[0].name}
                        </p>
                        <p className="text-xs text-muted-foreground mt-1">
                          DOCX preview not available
                        </p>
                      </div>
                    </div>
                  ) : previewFile.startsWith('data:application/pdf') ? (
                    <div className="h-full w-full min-w-0 flex flex-col gap-2">
                      <div className="flex items-center justify-between shrink-0">
                        <div className="flex items-center gap-1">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setPdfZoom((z) => Math.min(3, z + 0.2))}
                            className="h-7 w-7 p-0"
                          >
                            <ZoomIn size={13} />
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setPdfZoom((z) => Math.max(0.5, z - 0.2))}
                            className="h-7 w-7 p-0"
                          >
                            <ZoomOut size={13} />
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setPdfZoom(1)}
                            title="Reset zoom"
                            className="h-7 w-7 p-0"
                          >
                            <Maximize size={13} />
                          </Button>
                          <span className="text-xs text-muted-foreground px-1 tabular-nums">
                            {Math.round(pdfZoom * 100)}%
                          </span>
                        </div>

                        {pdfNumPages > 0 && (
                          <div className="flex items-center gap-1">
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={pdfPageNumber <= 1}
                              onClick={() => setPdfPageNumber((p) => Math.max(1, p - 1))}
                              className="h-7 w-7 p-0"
                            >
                              <ChevronLeft size={13} />
                            </Button>
                            <span className="text-xs w-16 text-center text-muted-foreground tabular-nums">
                              {pdfPageNumber} / {pdfNumPages}
                            </span>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={pdfPageNumber >= pdfNumPages}
                              onClick={() => setPdfPageNumber((p) => Math.min(pdfNumPages, p + 1))}
                              className="h-7 w-7 p-0"
                            >
                              <ChevronRight size={13} />
                            </Button>
                          </div>
                        )}
                      </div>

                      <div
                        ref={viewerRef}
                        className="flex-1 min-h-0 overflow-auto rounded-lg border bg-muted/30 p-3 cursor-grab active:cursor-grabbing"
                        onMouseDown={handlePreviewMouseDown}
                        onMouseUp={handlePreviewMouseUp}
                        onMouseLeave={handlePreviewMouseUp}
                        onMouseMove={handlePreviewMouseMove}
                      >
                        {previewError ? (
                          <div className="h-full flex items-center justify-center text-destructive text-sm">
                            {previewError}
                          </div>
                        ) : (
                          <div className="w-full flex justify-center">
                            <Document
                              file={previewFile}
                              onLoadSuccess={({ numPages }) => {
                                setPdfNumPages(numPages);
                                setPdfPageNumber(1);
                              }}
                              onLoadError={(err) => setPreviewError(err?.message || 'Failed to load PDF')}
                              loading={<div className="p-4 text-center text-sm">Loading PDF...</div>}
                            >
                              <Page pageNumber={pdfPageNumber} scale={pdfZoom} renderTextLayer={false} renderAnnotationLayer={false} />
                            </Document>
                          </div>
                        )}
                      </div>
                    </div>
                  ) : (
                    <Image
                      src={previewFile}
                      alt="Preview"
                      width={400}
                      height={300}
                      className="max-w-full max-h-full object-contain rounded-lg shadow-sm"
                      unoptimized
                    />
                  )}
                </div>
              ) : (
                <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                  <div className="space-y-2">
                    <ImageIcon className="h-8 w-8 mx-auto opacity-50" />
                    <div>
                      <p className="text-sm font-medium">No document selected</p>
                      <p className="text-xs">Upload a document to see preview</p>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Column 2: OCR Extraction */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ScanText className="h-5 w-5 text-army-olive" />
              OCR Extraction
            </CardTitle>
            <CardDescription>Raw OCR output from document</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col p-0">
            {ocrResults.length === 0 ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-2">
                  <ScanText className="h-8 w-8 mx-auto opacity-50" />
                  <div>
                    <p className="text-sm font-medium">No text extracted yet</p>
                    <p className="text-xs">Process documents to see OCR results</p>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <div className="flex-1 overflow-y-auto p-6 min-h-0">
                  {ocrResults.map((result, index) => (
                    <div key={index} className="space-y-3">
                      <div className="flex items-center justify-between mb-3">
                        <span className="font-medium text-sm">
                          {selectedFiles[index]?.name || 'Unknown'}
                        </span>
                      </div>

                      <div className="prose prose-sm max-w-none bg-white p-4 rounded-lg border h-[calc(100vh-350px)] overflow-y-auto">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          rehypePlugins={[rehypeRaw]}
                          components={{
                            h1: ({ children }) => (
                              <h1 className="text-xl font-bold mb-4">{children}</h1>
                            ),
                            h2: ({ children }) => (
                              <h2 className="text-lg font-semibold mb-3">{children}</h2>
                            ),
                            h3: ({ children }) => (
                              <h3 className="text-base font-medium mb-2">{children}</h3>
                            ),
                            p: ({ children }) => <p className="mb-3 leading-relaxed">{children}</p>,
                            strong: ({ children }) => (
                              <strong className="font-semibold">{children}</strong>
                            ),
                            em: ({ children }) => <em className="italic">{children}</em>,
                            ul: ({ children }) => (
                              <ul className="list-disc pl-6 mb-3">{children}</ul>
                            ),
                            ol: ({ children }) => (
                              <ol className="list-decimal pl-6 mb-3">{children}</ol>
                            ),
                            li: ({ children }) => <li className="mb-1">{children}</li>,
                          }}
                        >
                          {result.markdown}
                        </ReactMarkdown>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="p-6 pt-0">
                  <div className="relative" ref={dropdownRef}>
                    <Button
                      variant="gradient"
                      className="w-full"
                      onClick={() => setShowDownloadDropdown(!showDownloadDropdown)}
                    >
                      <Download className="h-4 w-4 mr-2" />
                      Download Results
                      <ChevronDown className="h-4 w-4 ml-2" />
                    </Button>

                    {showDownloadDropdown && (
                      <div className="absolute bottom-full left-0 right-0 mb-2 bg-white border rounded-lg shadow-lg overflow-hidden z-10">
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors"
                          onClick={() => {
                            handleDownloadResults('markdown', 'extracted');
                            setShowDownloadDropdown(false);
                          }}
                        >
                          <Download className="h-4 w-4 mr-2" />
                          Download as Markdown (.md)
                        </button>
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                          onClick={() => {
                            handleDownloadResults('txt', 'extracted');
                            setShowDownloadDropdown(false);
                          }}
                        >
                          <FileText className="h-4 w-4 mr-2" />
                          Download as Text (.txt)
                        </button>
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                          onClick={() => {
                            handleDownloadResults('pdf', 'extracted');
                            setShowDownloadDropdown(false);
                          }}
                        >
                          <FileText className="h-4 w-4 mr-2" />
                          Download as PDF (.pdf)
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        {/* Column 3: Cleaned Text */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-army-olive" />
              Cleaned Text
            </CardTitle>
            <CardDescription>LLM-processed clean output</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col p-0">
            {ocrResults.length === 0 || !ocrResults.some(r => r.cleanedText) ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-2">
                  <Sparkles className="h-8 w-8 mx-auto opacity-50" />
                  <div>
                    <p className="text-sm font-medium">No cleaned text yet</p>
                    <p className="text-xs">Process documents to see LLM-cleaned output</p>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <div className="flex-1 overflow-y-auto p-6 min-h-0">
                  {ocrResults.map((result, index) => (
                    <div key={index} className="space-y-3">
                      <div className="flex items-center justify-between mb-3">
                        <span className="font-medium text-sm">
                          {selectedFiles[index]?.name || 'Unknown'}
                        </span>
                      </div>

                      <div className="prose prose-sm max-w-none bg-white p-4 rounded-lg border h-[calc(100vh-350px)] overflow-y-auto">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          rehypePlugins={[rehypeRaw]}
                          components={{
                            h1: ({ children }) => (
                              <h1 className="text-xl font-bold mb-4">{children}</h1>
                            ),
                            h2: ({ children }) => (
                              <h2 className="text-lg font-semibold mb-3">{children}</h2>
                            ),
                            h3: ({ children }) => (
                              <h3 className="text-base font-medium mb-2">{children}</h3>
                            ),
                            p: ({ children }) => <p className="mb-3 leading-relaxed">{children}</p>,
                            strong: ({ children }) => (
                              <strong className="font-semibold">{children}</strong>
                            ),
                            em: ({ children }) => <em className="italic">{children}</em>,
                            ul: ({ children }) => (
                              <ul className="list-disc pl-6 mb-3">{children}</ul>
                            ),
                            ol: ({ children }) => (
                              <ol className="list-decimal pl-6 mb-3">{children}</ol>
                            ),
                            li: ({ children }) => <li className="mb-1">{children}</li>,
                          }}
                        >
                          {result.cleanedText}
                        </ReactMarkdown>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="p-6 pt-0">
                  <div className="relative" ref={cleanedDropdownRef}>
                    <Button
                      variant="gradient"
                      className="w-full"
                      onClick={() => setShowCleanedDownloadDropdown(!showCleanedDownloadDropdown)}
                    >
                      <Download className="h-4 w-4 mr-2" />
                      Download Results
                      <ChevronDown className="h-4 w-4 ml-2" />
                    </Button>

                    {showCleanedDownloadDropdown && (
                      <div className="absolute bottom-full left-0 right-0 mb-2 bg-white border rounded-lg shadow-lg overflow-hidden z-10">
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors"
                          onClick={() => {
                            handleDownloadResults('markdown', 'cleaned');
                            setShowCleanedDownloadDropdown(false);
                          }}
                        >
                          <Download className="h-4 w-4 mr-2" />
                          Download as Markdown (.md)
                        </button>
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                          onClick={() => {
                            handleDownloadResults('txt', 'cleaned');
                            setShowCleanedDownloadDropdown(false);
                          }}
                        >
                          <FileText className="h-4 w-4 mr-2" />
                          Download as Text (.txt)
                        </button>
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                          onClick={() => {
                            handleDownloadResults('pdf', 'cleaned');
                            setShowCleanedDownloadDropdown(false);
                          }}
                        >
                          <FileText className="h-4 w-4 mr-2" />
                          Download as PDF (.pdf)
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default OCRSystem;
