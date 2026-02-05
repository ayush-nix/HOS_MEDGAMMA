'use client';

import React, { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import {
 Image as ImageIconIcon,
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
import { jpegToPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';

const JpegToPdf = () => {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [convertedFileUrl, setConvertedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (files) {
      const imageFiles = Array.from(files).filter((file) =>
        file.type.match(/^image\/(jpeg|jpg|png)$/i)
      );

      if (imageFiles.length !== files.length) {
        toast({
          title: 'Invalid files detected',
          description: 'Only JPEG, JPG, and PNG files are allowed.',
          variant: 'destructive',
        });
      }

      setSelectedFiles((prev) => [...prev, ...imageFiles]);
      setError(null);
      setConvertedFileUrl(null);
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

    try {
      const formData = new FormData();
      selectedFiles.forEach((file) => {
        formData.append('files', file);
      });

      const response = await axios.post(jpegToPdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const blob = new Blob([response.data], {
        type: 'application/pdf',
      });
      const url = URL.createObjectURL(blob);
      setConvertedFileUrl(url);

      toast({
        title: 'Conversion successful',
        description: `${selectedFiles.length} image(s) have been converted to PDF.`,
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Failed to convert images. Please try again.';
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

  const handleDownload = () => {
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
  };

  const resetForm = () => {
    if (convertedFileUrl) {
      URL.revokeObjectURL(convertedFileUrl);
    }

    setSelectedFiles([]);
    setConvertedFileUrl(null);
    setError(null);
    setShowPreview(false);
  };

  return (
    <DashboardLayout
      title="JPEG TO PDF CONVERTER"
      description="Convert multiple images into a single PDF document"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Converting ImageIconIcons to PDF"
        description="Creating your PDF document, please wait..."
      />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ImageIconIcon className="h-5 w-5 text-army-olive" />
              Upload ImageIconIcons
            </CardTitle>
            <CardDescription>Select JPEG/PNG images to convert to PDF</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-8 text-center space-y-4 bg-muted/30 dark:bg-army-olive/10">
              <div className="mx-auto w-16 h-16 rounded-full bg-army-olive/10 flex items-center justify-center">
                <ImageIconIcon className="h-8 w-8 text-army-olive" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium">Choose image files</h3>
                <p className="text-sm text-muted-foreground">
                  Select JPEG, JPG or PNG images to convert
                </p>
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
                  <ImageIconIcon size={14} className="mr-1" /> Add ImageIconIcon Files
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
                        <ImageIconIcon className="h-4 w-4 text-army-olive dark:text-black flex-shrink-0" />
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
              <Button onClick={resetForm} variant="outline" disabled={isProcessing}>
                Reset
              </Button>
            </div>

            {convertedFileUrl && (
              <div className="flex gap-3">
                <Button onClick={handleDownload} variant="gradient" className="flex-1">
                  <Download className="h-4 w-4 mr-2" />
                  Download PDF Document
                </Button>
                <Button
                  onClick={() => setShowPreview(true)}
                  variant="outline"
                  className="flex-1"
                >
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
              ImageIconIcon Order
            </CardTitle>
            <CardDescription>Order of images in the PDF</CardDescription>
          </CardHeader>
          <CardContent className="flex-1">
            {showPreview && convertedFileUrl ? (
              <div className="h-full w-full flex flex-col">
                <div className="flex justify-end mb-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setShowPreview(false)}
                  >
                    <X className="h-4 w-4 mr-2" />
                    Close Preview
                  </Button>
                </div>
                <iframe
                  src={convertedFileUrl}
                  className="w-full flex-1 rounded-lg border border-border"
                  title="PDF Preview"
                />
              </div>
            ) : selectedFiles.length === 0 ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <ImageIconIcon className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No files selected</p>
                    <p className="text-sm">Add images to see the order in PDF</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="p-4 bg-muted/30 dark:bg-army-olive/10 rounded-lg">
                  <p className="text-sm text-muted-foreground mb-2">ImageIconIcon Order:</p>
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

export default JpegToPdf;
