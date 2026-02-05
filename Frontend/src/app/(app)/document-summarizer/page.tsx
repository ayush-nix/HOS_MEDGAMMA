"use client";

import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeRaw from "rehype-raw";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import { Input } from "@/Components/UI/Input";
import {
  FileSearch,
  Upload,
  FileText,
  Download,
  Loader2,
  AlertCircle,
  ChevronDown,
  X,
} from "lucide-react";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { toast } from "@/Hooks/useToast";
import { getDocSummary } from "@/lib/constants";
import axios from "axios";
import ProcessingOverlay from "@/Components/UI/ProcessingOverlay";

interface SummaryResult {
  summary: string;
  metadata: {
    content_stats: {
      original_length: {
        words: number;
      };
      summary_stats: {
        actual_words: number;
        target_words: number;
        actual_paragraphs: number;
        target_paragraphs: number;
      };
    };
    processing: {
      time_seconds: number;
    };
    quality_indicators: {
      compression_ratio: string;
    };
  };
}

const DocumentSummarizer = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [summaryResult, setSummaryResult] = useState<SummaryResult | null>(
    null
  );
  const [error, setError] = useState<string | null>(null);
  const [targetWords, setTargetWords] = useState<number>(200);
  const [showDownloadDropdown, setShowDownloadDropdown] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [prompt, setPrompt] = useState<string>(
    "Summarise the given content concisely"
  );
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setShowDownloadDropdown(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      const allowedTypes = [
        "application/pdf",
        "text/plain",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      ];
      if (!allowedTypes.includes(file.type)) {
        setError("Please select a PDF, DOC, DOCX, or TXT file.");
        return;
      }

      setSelectedFile(file);
      setError(null);
      setSummaryResult(null);
    }
  };

  const handleSummarize = async () => {
    if (!selectedFile) {
      toast({
        title: "No file selected",
        description: "Please select a document to summarize.",
        variant: "destructive",
      });
      return;
    }

    setIsProcessing(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("word_count", targetWords.toString());
      formData.append("user_prompt", prompt);

      const response = await axios.post(getDocSummary, formData, {
        headers: { Accept: "application/json" },
        withCredentials: true,
      });

      const result = response.data;

      if (!result.success) {
        throw new Error(result.error || "Failed to generate summary");
      }

      const cleanedSummary = result.summary
        .replace(
          /---[\s\S]*?\*\*Generated:\*\*[\s\S]*?\*\*Word Count:\*\*[\s\S]*?\*\*Paragraphs:\*\*[\s\S]*?$/,
          ""
        )
        .trim();

      const summaryData: SummaryResult = {
        summary: cleanedSummary,
        metadata: result.metadata,
      };

      setSummaryResult(summaryData);
      toast({
        title: "Summary generated",
        description: "Document has been successfully summarized.",
      });
    } catch (err) {
      const errorMessage =
        err instanceof Error
          ? err.message
          : "Failed to summarize document. Please try again.";
      setError(errorMessage);
      toast({
        title: "Error",
        description: errorMessage,
        variant: "destructive",
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDownloadSummary = (format: "markdown" | "txt") => {
    if (!summaryResult) {
      toast({
        title: "No summary available",
        description: "Please generate a summary first.",
        variant: "destructive",
      });
      return;
    }

    let content: string;
    let mimeType: string;
    let fileExtension: string;
    let description: string;

    if (format === "txt") {
      content = summaryResult.summary
        .replace(/[#*_`]/g, "")
        .replace(/\n\n/g, "\n");
      mimeType = "text/plain";
      fileExtension = "txt";
      description = "Text file downloaded successfully.";
    } else {
      content = summaryResult.summary;
      mimeType = "text/markdown";
      fileExtension = "md";
      description = "Markdown file downloaded successfully.";
    }

    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selectedFile?.name}_summary.${fileExtension}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    toast({
      title: "Download completed",
      description: description,
    });
  };

  const resetForm = () => {
    setSelectedFile(null);
    setSummaryResult(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const removeFile = () => {
    setSelectedFile(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  return (
    <DashboardLayout
      title="सार"
      description="AI-powered document analysis and summarization system"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Summarizing Document"
        description="Analyzing and creating a concise summary of your document..."
      />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[83dvh]">
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSearch className="h-5 w-5 text-army-olive" />
              Document Upload
            </CardTitle>
            <CardDescription>
              Upload your document for AI-powered summarization
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-6">
            <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-8 text-center space-y-4 bg-muted/30 dark:bg-army-olive/10">
              <div className="mx-auto w-16 h-16 rounded-full bg-army-olive/10 flex items-center justify-center">
                <Upload className="h-8 w-8 text-army-olive" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium">Choose a document</h3>
                <p className="text-sm text-muted-foreground">
                  Support for PDF, DOC, DOCX, and TXT files
                </p>
              </div>
              <div className="space-y-4">
                <Input
                  id="file-upload"
                  type="file"
                  accept=".pdf,.doc,.docx,.txt"
                  onChange={handleFileSelect}
                  className="hidden cursor-pointer"
                  ref={fileInputRef}
                  multiple={false}
                />
                <div className="flex items-center justify-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="text-xs"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <Upload size={14} className="mr-1" /> Upload Document
                  </Button>
                  {selectedFile && (
                    <div className="bg-army-olive/20 dark:bg-army-olive/30 p-2 rounded text-xs flex items-center gap-2">
                      <span className="max-w-[200px] truncate font-medium text-foreground">
                        {selectedFile.name}
                      </span>
                      <X
                        onClick={removeFile}
                        className="cursor-pointer text-red-600 dark:text-black flex-shrink-0"
                        size={16}
                      />
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium">Target Words</label>
                <Input
                  type="number"
                  min="0"
                  max="1000"
                  value={targetWords}
                  onChange={(e) =>
                    setTargetWords(parseInt(e.target.value) || 0)
                  }
                  className="text-sm bg-background dark:bg-army-olive/20"
                />
                {/* {targetWords} */}
                <div className="space-y-2 mt-4">
                  <label htmlFor="prompt">Enter Prompt</label>
                  <Input
                    type="text"
                    id="prompt"
                    className="text-sm w-full bg-background dark:bg-army-olive/20"
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="Enter prompt for the summary"
                  />
                </div>
              </div>
              {/* <div className="space-y-2">
                <label className="text-sm font-medium">Target Paragraphs</label>
                <Input
                  type="number"
                  min="1"
                  max="10"
                  value={targetParagraphs}
                  onChange={(e) => setTargetParagraphs(parseInt(e.target.value) || 2)}
                  className="text-sm bg-background dark:bg-army-olive/20"
                />
              </div> */}
            </div>

            {error && (
              <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/5 p-3 rounded-lg">
                <AlertCircle className="h-4 w-4" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex gap-3">
              <Button
                onClick={handleSummarize}
                disabled={!selectedFile || isProcessing}
                className="flex-1"
                variant="gradient"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <FileSearch className="h-4 w-4 mr-2" />
                    Summarize Document
                  </>
                )}
              </Button>
              <Button
                onClick={resetForm}
                variant="outline"
                disabled={isProcessing}
              >
                Reset
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-army-olive" />
              Summary Results
            </CardTitle>
            <CardDescription>
              AI-generated summary and key insights
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1">
            {!summaryResult ? (
              <div className="h-full flex items-center justify-center text-center text-muted-foreground">
                <div className="space-y-3">
                  <FileSearch className="h-12 w-12 mx-auto opacity-50" />
                  <div>
                    <p className="font-medium">No summary generated yet</p>
                    <p className="text-sm">
                      Upload and process a document to see results{" "}
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                {/* <div className="grid grid-cols-4 gap-4 p-4 bg-muted/20 rounded-lg">
                  <div className="text-center">
                    <div className="text-2xl font-bold text-army-olive">
                      {summaryResult.metadata.content_stats.original_length.words}
                    </div>
                    <div className="text-xs text-muted-foreground">Original Words</div>
                  </div>
                  <div className="text-center">
                    <div className="text-2xl font-bold text-army-olive">
                      {summaryResult.metadata.content_stats.summary_stats.actual_words}
                    </div>
                    <div className="text-xs text-muted-foreground">Summary Words</div>
                  </div>
                  <div className="text-center">
                    <div className="text-2xl font-bold text-army-olive">
                      {summaryResult.metadata.quality_indicators.compression_ratio}
                    </div>
                    <div className="text-xs text-muted-foreground">Compression</div>
                  </div>
                  <div className="text-center">
                    <div className="text-2xl font-bold text-army-olive">
                      {summaryResult.metadata.processing.time_seconds}s
                    </div>
                    <div className="text-xs text-muted-foreground">Processing Time</div>
                  </div>
                </div> */}

                <div className="max-h-[60vh] overflow-y-auto">
                  <div className="prose prose-sm max-w-none bg-white dark:bg-army-forest/20 p-4 rounded-lg border">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      rehypePlugins={[rehypeRaw]}
                      components={{
                        h1: ({ children }) => (
                          <h1 className="text-xl font-bold mb-4">{children}</h1>
                        ),
                        h2: ({ children }) => (
                          <h2 className="text-lg font-semibold mb-3">
                            {children}
                          </h2>
                        ),
                        h3: ({ children }) => (
                          <h3 className="text-base font-medium mb-2">
                            {children}
                          </h3>
                        ),
                        p: ({ children }) => (
                          <p className="mb-3 leading-relaxed">{children}</p>
                        ),
                        strong: ({ children }) => (
                          <strong className="font-semibold">{children}</strong>
                        ),
                        em: ({ children }) => (
                          <em className="italic">{children}</em>
                        ),
                        ul: ({ children }) => (
                          <ul className="list-disc pl-6 mb-3">{children}</ul>
                        ),
                        ol: ({ children }) => (
                          <ol className="list-decimal pl-6 mb-3">{children}</ol>
                        ),
                        li: ({ children }) => (
                          <li className="mb-1">{children}</li>
                        ),
                      }}
                    >
                      {summaryResult.summary}
                    </ReactMarkdown>
                  </div>
                </div>

                <div className="relative" ref={dropdownRef}>
                  <Button
                    variant="gradient"
                    className="w-full"
                    onClick={() =>
                      setShowDownloadDropdown(!showDownloadDropdown)
                    }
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
                          handleDownloadSummary("markdown");
                          setShowDownloadDropdown(false);
                        }}
                      >
                        <Download className="h-4 w-4 mr-2" />
                        Download as Markdown (.md)
                      </button>
                      <button
                        className="w-full px-4 py-3 text-left text-sm hover:bg-gray-50 flex items-center transition-colors border-t"
                        onClick={() => {
                          handleDownloadSummary("txt");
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
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default DocumentSummarizer;
