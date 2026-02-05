'use client';

import React, { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Shield, Download, Eye, EyeOff, Loader2, AlertCircle, Lock } from 'lucide-react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { toast } from '@/Hooks/useToast';
import { protectPdf } from '@/lib/constants';
import axios from 'axios';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import UtilityFileUpload from '@/Components/UI/UtilityFileUpload';

const ProtectPdf = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [password, setPassword] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [protectedFileUrl, setProtectedFileUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);

  const handleFileSelect = (file: File | null) => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }

    setSelectedFile(file);
    setError(null);
    setProtectedFileUrl(null);
    setPreviewUrl(null);

    if (file) {
      const url = URL.createObjectURL(file);
      setPreviewUrl(url);
    }
  };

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

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      formData.append('password', password);

      const response = await axios.post(protectPdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const blob = new Blob([response.data], {
        type: 'application/pdf',
      });
      const url = URL.createObjectURL(blob);
      setProtectedFileUrl(url);

      toast({
        title: 'PDF protected successfully',
        description: 'Your PDF has been password protected.',
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Failed to protect PDF. Please try again.';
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

  const handleDownload = () => {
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
  };

  const resetForm = () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    if (protectedFileUrl) {
      URL.revokeObjectURL(protectedFileUrl);
    }

    setSelectedFile(null);
    setPassword('');
    setProtectedFileUrl(null);
    setPreviewUrl(null);
    setError(null);
    setShowPreview(false);
  };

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
              <Button onClick={resetForm} variant="outline" disabled={isProcessing}>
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

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Eye className="h-5 w-5 text-army-olive" />
              Document Preview
            </CardTitle>
            <CardDescription>View your PDF before protection</CardDescription>
          </CardHeader>
          <CardContent className="flex-1">
            {!showPreview || !previewUrl ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <Shield className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No preview available</p>
                    <p className="text-sm">Upload a PDF and enable preview to view</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="h-full w-full">
                <iframe
                  src={previewUrl}
                  className="w-full h-full rounded-lg border border-border"
                  title="PDF Preview"
                />
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default ProtectPdf;
