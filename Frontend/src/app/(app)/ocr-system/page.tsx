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
  X,
} from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { getOcrResponse } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

interface OCRResult {
  extractedText: string;
  markdown: string;
}

const OCRSystem = () => {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [ocrResults, setOcrResults] = useState<OCRResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [previewFile, setPreviewFile] = useState<string | null>(null);
  const [showDownloadDropdown, setShowDownloadDropdown] = useState(false);
  const [showPreviewPanel, setShowPreviewPanel] = useState(true);
  const [pdfNumPages, setPdfNumPages] = useState<number>(0);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setShowDownloadDropdown(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    const allowedTypes = [
      'image/png',
      'image/jpeg',
      'image/jpg',
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'application/msword',
    ];

    const validFiles = files.filter((file) => {
      if (!allowedTypes.includes(file.type)) {
        setError('Please select PNG, JPG, PDF, or DOCX files only.');
        return false;
      }
      return true;
    });

    if (validFiles.length > 0) {
      setSelectedFiles((prev) => [...prev, ...validFiles]);
      setError(null);

      if (validFiles.length > 0 && !previewFile) {
        const firstFile = validFiles[0];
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
  };

  const removeFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
    if (selectedFiles.length === 1) {
      setPreviewFile(null);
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
          headers: { Accept: 'text/markdown' },
          withCredentials: true,
        });

        const markdownText = response.data;

        const cleanedMarkdown = markdownText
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

        results.push({ extractedText, markdown: cleanedMarkdown });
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

  const handleDownloadResults = async (format: 'markdown' | 'txt') => {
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
        .map((result) => {
          return result.extractedText;
        })
        .join('\n\n---\n\n');
      mimeType = 'text/plain';
      fileExtension = 'txt';
      description = 'Text file downloaded successfully.';
    } else {
      content = ocrResults.map((result) => result.markdown).join('\n\n---\n\n');
      mimeType = 'text/markdown';
      fileExtension = 'md';
      description = 'Markdown file downloaded successfully.';
    }

    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ocr_results_${new Date().toISOString().split('T')[0]}.${fileExtension}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    toast({
      title: 'Download completed',
      description: description,
    });
  };

  const resetForm = () => {
    setSelectedFiles([]);
    setOcrResults([]);
    setError(null);
    setPreviewFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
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

      <div
        className={`grid grid-cols-1 ${showPreviewPanel ? 'lg:grid-cols-3' : 'lg:grid-cols-2'} gap-6 h-[83dvh]`}
      >
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ScanText className="h-5 w-5 text-army-olive" />
              Document Upload
            </CardTitle>
            <CardDescription>Upload documents for OCR text extraction</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-4">
            <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-4 text-center space-y-3 bg-muted/30 dark:bg-army-olive/10">
              <div className="mx-auto w-10 h-10 rounded-full bg-army-olive/10 flex items-center justify-center">
                <Upload className="h-5 w-5 text-army-olive" />
              </div>
              <div className="space-y-1">
                <h3 className="text-sm font-medium">Upload Documents</h3>
                <p className="text-xs text-muted-foreground">PNG, JPG, PDF, DOCX</p>
              </div>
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
            </div>

            {selectedFiles.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-sm font-medium">Selected Files ({selectedFiles.length})</h4>
                <div className="space-y-2 max-h-24 overflow-y-auto">
                  {selectedFiles.map((file, index) => (
                    <div
                      key={index}
                      className="flex items-center gap-2 text-xs bg-army-olive/20 dark:bg-army-olive/30 p-2 rounded"
                    >
                      {file.type.startsWith('image/') ? (
                        <ImageIcon className="h-3 w-3 text-army-olive" />
                      ) : (
                        <FileText className="h-3 w-3 text-army-olive" />
                      )}
                      <span className="flex-1 truncate font-medium text-foreground">
                        {file.name}
                      </span>
                      <span className="text-muted-foreground">
                        ({(file.size / 1024).toFixed(0)}KB)
                      </span>
                      <X
                        onClick={() => removeFile(index)}
                        className="cursor-pointer text-red-600 dark:text-black flex-shrink-0"
                        size={16}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {error && (
              <div className="flex items-center gap-2 text-xs text-destructive bg-destructive/5 p-2 rounded">
                <AlertCircle className="h-3 w-3" />
                <span>{error}</span>
              </div>
            )}

            <div className="space-y-2">
              <Button
                onClick={handleOCRProcess}
                disabled={selectedFiles.length === 0 || isProcessing}
                className="w-full"
                variant="gradient"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <ScanText className="h-4 w-4 mr-2" />
                    Extract Text
                  </>
                )}
              </Button>
              <div className="flex gap-2">
                <Button
                  onClick={resetForm}
                  variant="outline"
                  className="flex-1"
                  disabled={isProcessing}
                >
                  Reset
                </Button>
                <Button
                  onClick={() => setShowPreviewPanel(!showPreviewPanel)}
                  variant="outline"
                  className="flex-1"
                  disabled={isProcessing}
                >
                  <Eye className="h-4 w-4 mr-2" />
                  {showPreviewPanel ? 'Hide' : 'Show'} Preview
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        {showPreviewPanel && (
          <Card className="flex flex-col">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Eye className="h-5 w-5 text-army-olive" />
                Document Preview
              </CardTitle>
              <CardDescription>Preview of selected document</CardDescription>
            </CardHeader>
            <CardContent className="flex-1">
              {previewFile ? (
                <div className="h-full flex items-center justify-center">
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
                    <div className="w-full max-h-[calc(83dvh-10rem)] overflow-auto">
                      <Document
                        file={previewFile}
                        onLoadSuccess={({ numPages }) => setPdfNumPages(numPages)}
                        loading={<div className="p-4 text-center text-sm">Loading PDF...</div>}
                      >
                        {Array.from(new Array(pdfNumPages), (_, i) => (
                          <Page
                            key={`page_${i + 1}`}
                            pageNumber={i + 1}
                            scale={0.6}
                            renderTextLayer={false}
                            renderAnnotationLayer={false}
                            className="mb-2 shadow-sm border rounded"
                          />
                        ))}
                      </Document>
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
        )}

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-army-olive" />
              Extraction Results
            </CardTitle>
            <CardDescription>Preview of OCR output</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col p-0">
            {ocrResults.length === 0 ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-2">
                  <ScanText className="h-8 w-8 mx-auto opacity-50" />
                  <div>
                    <p className="text-sm font-medium">No text extracted yet</p>
                    <p className="text-xs">Process documents to see structured OCR results</p>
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
                            handleDownloadResults('markdown');
                            setShowDownloadDropdown(false);
                          }}
                        >
                          <Download className="h-4 w-4 mr-2" />
                          Download as Markdown (.md)
                        </button>
                        <button
                          className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                          onClick={() => {
                            handleDownloadResults('txt');
                            setShowDownloadDropdown(false);
                          }}
                        >
                          <FileText className="h-4 w-4 mr-2" />
                          Download as Text (.txt)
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