'use client';

import React, { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import {
  FilePlus,
  Download,
  Loader2,
  AlertCircle,
  X,
  FileText,
  ArrowUp,
  ArrowDown,
} from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { mergePdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';

const MergePdf = () => {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [mergedFileUrl, setMergedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (files) {
      const pdfFiles = Array.from(files).filter((file) => file.name.endsWith('.pdf'));

      if (pdfFiles.length !== files.length) {
        toast({
          title: 'Invalid files detected',
          description: 'Only PDF files are allowed.',
          variant: 'destructive',
        });
      }

      setSelectedFiles((prev) => [...prev, ...pdfFiles]);
      setError(null);
      setMergedFileUrl(null);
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

  const handleMerge = async () => {
    if (selectedFiles.length < 2) {
      toast({
        title: 'Insufficient files',
        description: 'Please select at least 2 PDF files to merge.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);

    try {
      const formData = new FormData();
      selectedFiles.forEach((file) => {
        formData.append('files', file);
      });

      const response = await axios.post(mergePdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const blob = new Blob([response.data], {
        type: 'application/pdf',
      });
      const url = URL.createObjectURL(blob);
      setMergedFileUrl(url);

      toast({
        title: 'Merge successful',
        description: `${selectedFiles.length} PDF files have been merged successfully.`,
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Failed to merge PDFs. Please try again.';
      setError(errorMessage);
      toast({
        title: 'Merge failed',
        description: errorMessage,
        variant: 'destructive',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDownload = () => {
    if (!mergedFileUrl) return;

    const a = document.createElement('a');
    a.href = mergedFileUrl;
    a.download = 'merged.pdf';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);

    toast({
      title: 'Download started',
      description: 'Your merged PDF is being downloaded.',
    });
  };

  const resetForm = () => {
    if (mergedFileUrl) {
      URL.revokeObjectURL(mergedFileUrl);
    }

    setSelectedFiles([]);
    setMergedFileUrl(null);
    setError(null);
    setShowPreview(false);
  };

  return (
    <DashboardLayout
      title="MERGE PDF"
      description="Combine multiple PDF files into a single document"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Merging PDFs"
        description="Combining your PDF documents, please wait..."
      />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FilePlus className="h-5 w-5 text-army-olive" />
              Upload PDFs
            </CardTitle>
            <CardDescription>Select multiple PDF files to merge</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-8 text-center space-y-4 bg-muted/30 dark:bg-army-olive/10">
              <div className="mx-auto w-16 h-16 rounded-full bg-army-olive/10 flex items-center justify-center">
                <FilePlus className="h-8 w-8 text-army-olive" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium">Choose PDF files</h3>
                <p className="text-sm text-muted-foreground">
                  Select multiple PDF files to merge into one
                </p>
              </div>
              <div className="space-y-4">
                <Input
                  id="file-upload"
                  type="file"
                  accept=".pdf"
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
                  <FilePlus size={14} className="mr-1" /> Add PDF Files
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
                        <FileText className="h-4 w-4 text-army-olive dark:text-black flex-shrink-0" />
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
                onClick={handleMerge}
                disabled={selectedFiles.length < 2 || isProcessing}
                className="flex-1"
                variant="gradient"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Merging...
                  </>
                ) : (
                  <>
                    <FilePlus className="h-4 w-4 mr-2" />
                    Merge PDFs ({selectedFiles.length})
                  </>
                )}
              </Button>
              <Button onClick={resetForm} variant="outline" disabled={isProcessing}>
                Reset
              </Button>
            </div>

            {mergedFileUrl && (
              <div className="flex gap-3">
                <Button onClick={handleDownload} variant="gradient" className="flex-1">
                  <Download className="h-4 w-4 mr-2" />
                  Download Merged PDF
                </Button>
                <Button onClick={() => setShowPreview(true)} variant="outline" className="flex-1">
                  <FileText className="h-4 w-4 mr-2" />
                  Preview
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-army-olive" />
              Merge Preview
            </CardTitle>
            <CardDescription>Order of files in the merged PDF</CardDescription>
          </CardHeader>
          <CardContent className="flex-1">
            {showPreview && mergedFileUrl ? (
              <div className="h-full flex flex-col space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium">Merged PDF Preview</p>
                  <Button variant="outline" size="sm" onClick={() => setShowPreview(false)}>
                    Close Preview
                  </Button>
                </div>
                <div className="flex-1">
                  <iframe
                    src={mergedFileUrl}
                    className="w-full h-full rounded-lg border border-border"
                    title="Merged PDF Preview"
                  />
                </div>
              </div>
            ) : selectedFiles.length === 0 ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <FilePlus className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No files selected</p>
                    <p className="text-sm">Add PDF files to see the merge order</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="p-4 bg-muted/30 dark:bg-army-olive/10 rounded-lg">
                  <p className="text-sm text-muted-foreground mb-2">Merge Order:</p>
                  <div className="max-h-[calc(100vh-400px)] overflow-y-auto custom-scrollbar space-y-2 pr-2">
                    {selectedFiles.map((file, index) => (
                      <div
                        key={index}
                        className="flex items-center gap-3 p-2 bg-background dark:bg-army-olive/20 rounded border border-border"
                      >
                        <div className="flex items-center justify-center w-6 h-6 rounded-full bg-army-olive text-white dark:bg-army-arcade-yellow dark:text-black text-xs font-bold">
                          {index + 1}
                        </div>
                        <span className="text-sm truncate flex-1">{file.name}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default MergePdf;
