'use client';

import React, { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { FileText, Download, Eye, EyeOff, Loader2, AlertCircle } from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { pptToPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import UtilityFileUpload from '@/Components/UI/UtilityFileUpload';

const PptToPdf = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [convertedFileUrl, setConvertedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleFileSelect = (file: File | null) => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }

    setSelectedFile(file);
    setError(null);
    setConvertedFileUrl(null);
    setPreviewUrl(null);
  };

  const handleConvert = async () => {
    if (!selectedFile) {
      toast({
        title: 'No file selected',
        description: 'Please select a PowerPoint file to convert.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);

      const response = await axios.post(pptToPdf, formData, {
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
        description: 'PowerPoint has been converted to PDF.',
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Failed to convert PowerPoint. Please try again.';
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
    a.download = selectedFile?.name.replace(/\.(pptx|ppt)$/i, '.pdf') || 'converted.pdf';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);

    toast({
      title: 'Download started',
      description: 'Your PDF document is being downloaded.',
    });
  };

  const resetForm = () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    if (convertedFileUrl) {
      URL.revokeObjectURL(convertedFileUrl);
    }

    setSelectedFile(null);
    setConvertedFileUrl(null);
    setPreviewUrl(null);
    setError(null);
    setShowPreview(false);
  };

  return (
    <DashboardLayout
      title="PPT TO PDF CONVERTER"
      description="Convert PowerPoint presentations to PDF format"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Converting PowerPoint to PDF"
        description="Converting your presentation, please wait..."
      />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-army-olive" />
              Upload PowerPoint
            </CardTitle>
            <CardDescription>Select a PowerPoint file to convert to PDF</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <UtilityFileUpload
              selectedFile={selectedFile}
              onFileSelect={handleFileSelect}
              acceptedFormats=".ppt,.pptx"
              title="Choose a PowerPoint file"
              description="Upload your presentation for conversion"
            />

            {error && (
              <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/5 p-3 rounded-lg">
                <AlertCircle className="h-4 w-4" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex gap-3">
              <Button
                onClick={handleConvert}
                disabled={!selectedFile || isProcessing}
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
                    Convert to PDF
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
              <Eye className="h-5 w-5 text-army-olive" />
              Document Preview
            </CardTitle>
            <CardDescription>Preview your converted PDF</CardDescription>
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
                    <EyeOff className="h-4 w-4 mr-2" />
                    Close Preview
                  </Button>
                </div>
                <iframe
                  src={convertedFileUrl}
                  className="w-full flex-1 rounded-lg border border-border"
                  title="PDF Preview"
                />
              </div>
            ) : (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <FileText className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No preview available</p>
                    <p className="text-sm">Convert your PowerPoint to preview the PDF</p>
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

export default PptToPdf;
