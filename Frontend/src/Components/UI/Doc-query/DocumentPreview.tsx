import React, { useState, useEffect, useRef } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/Components/UI/Card';
import { ScrollArea } from '@/Components/UI/scroll-area';
import { FileText, Eye, EyeOff } from 'lucide-react';
import { Button } from '@/Components/UI/Button';
import { UploadedFile } from '@/lib/stores/docQueryStore';
import axios from 'axios';
import { previewDoc } from '@/lib/constants';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import '@/styles/pdf_layers.css';

interface DocumentPreviewProps {
  selectedFile: UploadedFile | null;
  onClose: () => void;
  chatId: string;
}

const DocumentPreview: React.FC<DocumentPreviewProps> = ({ selectedFile, onClose, chatId }) => {
  const [fileContent, setFileContent] = useState<string>('');
  const [isLoading, setIsLoading] = useState(false);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [targetPage, setTargetPage] = useState<number | null>(null);
  const [isFading, setIsFading] = useState<boolean>(false);
  const [numPages, setNumPages] = useState<number>(0);
  const pageRefs = useRef<Array<HTMLDivElement | null>>([]);
  const [blobBaseUrl, setBlobBaseUrl] = useState<string | null>(null);
  const [scale, setScale] = useState(0.8);

  pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

  useEffect(() => {
    let urlToRevoke: string | null = null;
    const fetchPdfFromBackend = async (fileName: string, chatId: string) => {
      setIsLoading(true);
      const formData = new FormData();
      formData.append('filename', fileName);
      formData.append('chat_id', chatId);
      try {
        const response = await axios.post(`${previewDoc}`, formData, {
          responseType: 'blob',
          withCredentials: true,
        });
        const url = URL.createObjectURL(response.data);
        setBlobBaseUrl(url);
        urlToRevoke = url;
      } catch {
        setPdfUrl(null);
      } finally {
        setIsLoading(false);
      }
    };

    if (selectedFile) {
      const fileExtension = selectedFile.file.name.split('.').pop()?.toLowerCase();
      if (fileExtension === 'pdf') {
        // If the File object is empty (e.g., rehydrated from persisted state or loaded
        // from old chat history), fetch the original file from the backend instead
        // of creating a blob URL from an empty file.
        if (selectedFile.file.size === 0) {
          fetchPdfFromBackend(selectedFile.file.name, chatId);
        } else {
          const baseUrl = URL.createObjectURL(selectedFile.file);
          setBlobBaseUrl(baseUrl);
          urlToRevoke = baseUrl;
        }
      } else if (fileExtension === 'txt') {
        setPdfUrl(null);
        loadFileContent(selectedFile.file);
      } else if (['docx', 'doc', 'pptx', 'ppt'].includes(fileExtension ?? '')) {
        setPdfUrl(null);
        fetchPdfFromBackend(selectedFile.file.name, chatId);
      } else {
        setPdfUrl(null);
      }
    } else {
      setPdfUrl(null);
    }
    return () => {
      if (urlToRevoke) {
        URL.revokeObjectURL(urlToRevoke);
      }
    };
  }, [selectedFile, chatId]);

  // Never append `#page=N` to the URL we hand to react-pdf. react-pdf ignores
  // the fragment, but mutating the URL causes <Document /> to treat it as a
  // new file and re-parse the blob — which resets `numPages`/`pageRefs` and
  // races the scroll effect below, producing the browser-dependent behavior
  // where scrolling to the right page only works in some browsers.
  useEffect(() => {
    if (blobBaseUrl) setPdfUrl(blobBaseUrl);
  }, [blobBaseUrl]);

  // Listen for navigation requests from ChatHistory
  useEffect(() => {
    const handleNavigate = (e: Event) => {
      const detail = (e as CustomEvent).detail as { fileId?: string; page?: number };
      if (!selectedFile) return;
      if (detail && detail.page) {
        // Apply a subtle fade animation on change
        setIsFading(true);
        setTargetPage(detail.page);
        setTimeout(() => setIsFading(false), 200);
      }
    };

    window.addEventListener('doc-preview:navigate', handleNavigate as EventListener);
    return () =>
      window.removeEventListener('doc-preview:navigate', handleNavigate as EventListener);
  }, [selectedFile]);

  // Scroll to the requested page when it (or the PDF's page count) changes.
  // Retries until the target Page's wrapper ref is mounted, because react-pdf
  // mounts pages asynchronously after the Document parses — different browsers
  // finish this at different times, which is why the old single-shot scroll
  // worked in some browsers and not others.
  useEffect(() => {
    if (!targetPage) return;
    let attempts = 0;
    let cancelled = false;

    const tryScroll = () => {
      if (cancelled) return;
      const el = pageRefs.current[targetPage - 1];
      if (!el) {
        if (attempts++ < 40) {
          window.setTimeout(tryScroll, 100);
        }
        return;
      }
      // `block: 'start'` is honored consistently across browsers (unlike
      // `nearest`). Safari <15.4 falls back to instant for `smooth`, which is
      // still fine.
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      el.classList.add('ring-2', 'ring-brand-purple/50');
      window.setTimeout(
        () => el.classList.remove('ring-2', 'ring-brand-purple/50'),
        600,
      );
    };

    tryScroll();
    return () => {
      cancelled = true;
    };
  }, [targetPage, numPages]);

  const loadFileContent = async (file: File) => {
    const fileExtension = file.name.split('.').pop()?.toLowerCase();
    if (fileExtension === 'txt') {
      setIsLoading(true);
      try {
        const text = await file.text();
        setFileContent(text);
      } catch {
        setFileContent('Error reading file content');
      } finally {
        setIsLoading(false);
      }
    }
  };

  const renderPreviewContent = () => {
    if (!selectedFile) {
      return (
        <div className=" flex items-center justify-center text-muted-foreground min-h-[85%]">
          <div className="text-center">
            <EyeOff className="h-16 w-16 mx-auto mb-4 opacity-50" />
            <p className="text-lg font-medium">No Document Selected</p>
            <p className="text-sm">Select a file from the uploaded files list to preview</p>
          </div>
        </div>
      );
    }

    const fileExtension = selectedFile.file.name.split('.').pop()?.toLowerCase();
    const fileSize = (selectedFile.file.size / 1024).toFixed(1) + ' KB';

    switch (fileExtension) {
      case 'txt':
        return (
          <div className="flex flex-col h-full">
            <div className="flex-shrink-0 p-4 border-b bg-muted/30">
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-medium text-sm">{selectedFile.file.name}</p>
                  <p className="text-xs text-muted-foreground">Text File • {fileSize}</p>
                </div>
              </div>
            </div>
            <div className="flex-1 p-4 overflow-hidden">
              {isLoading ? (
                <div className="flex items-center justify-center h-32">
                  <p className="text-sm text-muted-foreground">Loading content...</p>
                </div>
              ) : (
                <ScrollArea className="h-full">
                  <div className="bg-muted/20 rounded-lg p-4">
                    <pre className="text-sm font-mono leading-relaxed whitespace-pre-wrap break-words">
                      {fileContent || 'File content will appear here...'}
                    </pre>
                  </div>
                </ScrollArea>
              )}
            </div>
          </div>
        );
      case 'pdf':
      case 'doc':
      case 'docx':
      case 'pptx':
      case 'ppt':
        return (
          <div className="h-full flex flex-col overflow-hidden">
            <div className="flex-1 flex items-center justify-center p-2 overflow-hidden">
              {isLoading ? (
                <div className="text-center">Loading preview...</div>
              ) : pdfUrl ? (
                <div
                  className={`w-full h-full rounded border transition-opacity duration-200 overflow-hidden flex flex-col ${isFading ? 'opacity-50' : 'opacity-100'}`}
                >
                  <div className="flex gap-2 justify-center py-2">
                    <button
                      onClick={() => setScale((prev) => Math.max(prev - 0.2, 0.4))}
                      className="px-3 py-1 bg-muted-foreground/20 rounded"
                    >
                      -
                    </button>
                    <span className="px-2">Zoom: {(scale * 100).toFixed(0)}%</span>
                    <button
                      onClick={() => setScale((prev) => Math.min(prev + 0.2, 3))}
                      className="px-3 py-1 bg-muted-foreground/20 rounded"
                    >
                      +
                    </button>
                  </div>
               <div className="flex-1 min-h-0 overflow-y-auto overflow-x-auto custom-scrollbar">
                    <div className="py-4 w-fit mx-auto text-black">
                      <Document
                        file={pdfUrl}
                        onLoadSuccess={({ numPages: n }) => setNumPages(n)}
                        loading={<div className="p-4 text-center text-sm">Loading PDF...</div>}
                      >
                        {Array.from(new Array(numPages), (_, i) => (
                          <div
                            key={`page_wrap_${i + 1}`}
                            ref={(el) => {
                              pageRefs.current[i] = el;
                            }}
                          >
                            <Page
                              key={`page_${i + 1}`}
                              pageNumber={i + 1}
                              scale={scale}
                              renderTextLayer={false}
                              renderAnnotationLayer={false}
                              className="mb-4 shadow-md border rounded"
                            />
                          </div>
                        ))}
                      </Document>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="text-center max-w-md">
                  <FileText className="h-20 w-20 mx-auto mb-6 text-brand-purple" />
                  <p className="font-medium text-lg mb-2">Document Ready</p>
                  <p className="text-sm text-muted-foreground mb-4">
                    This document has been uploaded and processed successfully. You can now ask
                    questions about its content using the query interface.
                  </p>
                  <div className="bg-muted/30 rounded-lg p-4">
                    <p className="text-xs text-muted-foreground">
                      <strong>File Info:</strong>
                      <br />
                      Name: {selectedFile.file.name}
                      <br />
                      Size: {fileSize}
                      <br />
                      Type: {fileExtension?.toUpperCase()} Document
                      <br />
                      Status: Ready for queries
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        );
      default:
        return (
          <div className="h-full flex items-center justify-center">
            <div className="text-center">
              <FileText className="h-16 w-16 mx-auto mb-4 text-muted-foreground" />
              <p className="font-medium">Unsupported File Type</p>
              <p className="text-sm text-muted-foreground">
                Cannot preview {fileExtension?.toUpperCase()} files
              </p>
            </div>
          </div>
        );
    }
  };

  return (
    <Card className="h-[calc(80vh-2.5rem)] overflow-hidden">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-lg">
            <Eye className="h-4 w-4 text-brand-purple" />
            Document Preview
          </CardTitle>
          {selectedFile && (
            <Button variant="ghost" size="sm" onClick={onClose}>
              <EyeOff className="h-4 w-4" />
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex-1 p-0 overflow-hidden">
        <div className="h-[calc(80vh-6rem)] overflow-hidden">{renderPreviewContent()}</div>
      </CardContent>
    </Card>
  );
};

export default DocumentPreview;
