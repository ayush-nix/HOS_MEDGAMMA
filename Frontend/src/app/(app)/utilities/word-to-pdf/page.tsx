'use client';

import React, { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { FileText, Download, Eye, EyeOff, Loader2, AlertCircle } from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { wordToPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import UtilityFileUpload from '@/Components/UI/UtilityFileUpload';

const WordToPdf = () => {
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

    if (file) {
      const url = URL.createObjectURL(file);
      setPreviewUrl(url);
    }
  };

  const handleConvert = async () => {
    if (!selectedFile) {
      toast({
        title: 'No file selected',
        description: 'Please select a Word file to convert.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);

      const response = await axios.post(wordToPdf, formData, {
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
        description: 'Word document has been converted to PDF format.',
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Failed to convert Word document. Please try again.';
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
    a.download = selectedFile?.name.replace(/\.(docx?|doc)$/i, '.pdf') || 'converted.pdf';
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
      title="WORD TO PDF CONVERTER"
      description="Convert Word documents to PDF format"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Converting Word to PDF"
        description="Processing your document, please wait..."
      />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-army-olive" />
              Upload Word Document
            </CardTitle>
            <CardDescription>Select a DOCX file to convert to PDF format</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <UtilityFileUpload
              selectedFile={selectedFile}
              onFileSelect={handleFileSelect}
              acceptedFormats=".docx"
              title="Choose a DOCX file"
              description="Upload your DOCX document for conversion"
            />

            <div className="flex items-center justify-between p-3 bg-muted/30 dark:bg-army-olive/10 rounded-lg">
              <span className="text-sm font-medium">Preview Document</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowPreview(!showPreview)}
                disabled={!selectedFile}
              >
                {showPreview ? (
                  <>
                    <EyeOff className="h-4 w-4 mr-2" />
                    Hide Preview
                  </>
                ) : (
                  <>
                    <Eye className="h-4 w-4 mr-2" />
                    Show Preview
                  </>
                )}
              </Button>
            </div>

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
              <Button onClick={handleDownload} variant="gradient" className="w-full">
                <Download className="h-4 w-4 mr-2" />
                Download PDF Document
              </Button>
            )}
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Eye className="h-5 w-5 text-army-olive" />
              Document Preview
            </CardTitle>
            <CardDescription>View your Word document before conversion</CardDescription>
          </CardHeader>
          <CardContent className="flex-1">
            {!showPreview || !previewUrl ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <FileText className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No preview available</p>
                    <p className="text-sm">Upload a Word document and enable preview to view</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="h-full w-full flex items-center justify-center bg-muted/30 dark:bg-army-olive/10 rounded-lg">
                <div className="text-center space-y-3">
                  <FileText className="h-16 w-16 mx-auto text-army-olive opacity-50" />
                  <div>
                    <p className="font-medium">Word Document Selected</p>
                    <p className="text-sm text-muted-foreground">{selectedFile?.name}</p>
                    <p className="text-xs text-muted-foreground mt-2">
                      Preview not available for Word documents
                    </p>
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

export default WordToPdf;
