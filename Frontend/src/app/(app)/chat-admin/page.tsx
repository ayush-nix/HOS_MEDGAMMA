"use client";
import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useUserStore } from "@/lib/stores/userStore";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import {
  Upload,
  FileText,
  AlertCircle,
  CheckCircle2,
  Trash2,
  Download,
  Search,
} from "lucide-react";
import axios from "axios";
import { useToast } from "@/Hooks/useToast";
import { sessionLoggedOut } from "@/lib/utils";
import { motion } from "framer-motion";
import {
  chatAdminUpload,
  chatAdminDocuments,
  chatAdminDeleteDocument,
  chatAdminDownloadDocument,
} from "@/lib/constants";
import { validateUploadLimit } from "@/lib/utilityHelpers";
interface UploadedFile {
  filename: string;
  source?: string;
  chunks?: number;
}

const ChatAdmin = () => {
  const MAX_FILE_BYTES = 100 * 1024 * 1024;
  const router = useRouter();
  const { role } = useUserStore();
  const { toast } = useToast();
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [isLoadingFiles, setIsLoadingFiles] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [deletingFiles, setDeletingFiles] = useState<Set<string>>(new Set());

  const fetchUploadedFiles = async () => {
    try {
      setIsLoadingFiles(true);
      const response = await axios.get(chatAdminDocuments, {
        withCredentials: true,
      });
      if (response.data.success && response.data.documents) {
        setUploadedFiles(response.data.documents);
      } else {
        setUploadedFiles([]);
      }
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      setUploadedFiles([]);
    } finally {
      setIsLoadingFiles(false);
    }
  };

  useEffect(() => {
    if (role !== "admin") {
      router.push("/dashboard");
    } else {
      void fetchUploadedFiles();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [role, router]);
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const pdfFiles: File[] = [];
    const invalidFileNames: string[] = [];

    for (const file of files) {
      const validation = validateUploadLimit(file, MAX_FILE_BYTES, [".pdf"]);
      if (!validation.valid) {
        invalidFileNames.push(file.name);
        continue;
      }
      pdfFiles.push(file);
    }

    if (invalidFileNames.length > 0) {
      toast({
        title: "Invalid files skipped",
        description: `${invalidFileNames.join(", ")} ${invalidFileNames.length === 1 ? "is" : "are"} not eligible. Only PDF files up to 100MB are supported.`,
        variant: "destructive",
      });
    }

    // Add new files to existing ones, avoiding duplicates
    setSelectedFiles((prev) => {
      const newFiles = [...prev];
      pdfFiles.forEach((file) => {
        // Check if file with same name and size doesn't already exist
        const isDuplicate = newFiles.some(
          (existingFile) =>
            existingFile.name === file.name && existingFile.size === file.size
        );
        if (!isDuplicate) {
          newFiles.push(file);
        }
      });
      return newFiles;
    });
    // Show toast if duplicates were found
    const duplicateCount =
      pdfFiles.length -
      pdfFiles.filter(
        (file) =>
          !selectedFiles.some(
            (existingFile) =>
              existingFile.name === file.name && existingFile.size === file.size
          )
      ).length;
    if (duplicateCount > 0) {
      toast({
        title: "Duplicate Files Skipped",
        description: `${duplicateCount} file(s) already in the list were skipped.`,
      });
    }
    setUploadSuccess(false);
    // Reset the input so the same file can be selected again if needed
    e.target.value = "";
  };
  const handleUpload = async () => {
    if (selectedFiles.length === 0) {
      toast({
        title: "No Files Selected",
        description: "Please select at least one PDF file to upload.",
        variant: "destructive",
      });
      return;
    }
    try {
      setIsUploading(true);
      const formData = new FormData();
      selectedFiles.forEach((file) => {
        formData.append("files", file);
      });
      await axios.post(chatAdminUpload, formData, {
        withCredentials: true,
      });
      setUploadSuccess(true);
      toast({
        title: "Upload Successful",
        description: `${selectedFiles.length} file(s) uploaded successfully.`,
      });
      // Clear selected files after successful upload
      setSelectedFiles([]);
      // Reset file input
      const fileInput = document.getElementById(
        "file-input"
      ) as HTMLInputElement;
      if (fileInput) {
        fileInput.value = "";
      }
      // Refresh uploaded files list
      await fetchUploadedFiles();
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Upload Failed",
        description:
          "An error occurred while uploading files. Please try again.",
        variant: "destructive",
      });
    } finally {
      setIsUploading(false);
    }
  };
  const removeFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };
  const clearAllFiles = () => {
    setSelectedFiles([]);
    setUploadSuccess(false);
  };

  const handleDeleteFile = async (filename: string) => {
    if (!confirm(`Are you sure you want to delete "${filename}"?`)) {
      return;
    }

    try {
      setDeletingFiles((prev) => new Set(prev).add(filename));
      await axios.delete(`${chatAdminDeleteDocument}/${filename}`, {
        withCredentials: true,
      });
      toast({
        title: "File Deleted",
        description: `${filename} has been deleted successfully.`,
      });
      await fetchUploadedFiles();
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Delete Failed",
        description: "An error occurred while deleting the file.",
        variant: "destructive",
      });
    } finally {
      setDeletingFiles((prev) => {
        const newSet = new Set(prev);
        newSet.delete(filename);
        return newSet;
      });
    }
  };

  const handleDownloadFile = async (filename: string) => {
    try {
      const response = await axios.get(`${chatAdminDownloadDocument}/${filename}/download`, {
        withCredentials: true,
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast({
        title: "Download Started",
        description: `${filename} is being downloaded.`,
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Download Failed",
        description: "An error occurred while downloading the file.",
        variant: "destructive",
      });
    }
  };

  const filteredFiles = uploadedFiles.filter((file) =>
    file.filename.toLowerCase().includes(searchQuery.toLowerCase())
  );
  return (
    <DashboardLayout
      title="Chat Admin"
      description="Upload documents for chat administration"
    >
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Disclaimer Card */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <Card className="border-amber-500/50 bg-amber-50/50 dark:bg-amber-950/20">
            <CardHeader className="pb-3">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-5 w-5 text-amber-600 dark:text-amber-400" />
                <CardTitle className="text-lg text-amber-900 dark:text-amber-100">
                  Important Notice
                </CardTitle>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-amber-800 dark:text-amber-200">
                This upload feature only supports PDF files. Please ensure all
                documents are in PDF format before uploading.
              </p>
            </CardContent>
          </Card>
        </motion.div>
        {/* Upload Card */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.1 }}
        >
          <Card className="army-card border-army-olive/30">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Upload className="h-6 w-6 text-army-olive" />
                Document Upload
              </CardTitle>
              <CardDescription>
                Select and upload PDF documents for chat administration
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* File Input */}
              <div className="space-y-4">
                <div className="flex items-center gap-4 flex-wrap">
                  <input
                    id="file-input"
                    type="file"
                    multiple
                    accept=".pdf,application/pdf"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                  <Button
                    onClick={() =>
                      document.getElementById("file-input")?.click()
                    }
                    variant="outline"
                    className="border-army-olive text-army-olive hover:bg-army-olive hover:text-white"
                    disabled={isUploading}
                  >
                    <FileText className="h-4 w-4 mr-2" />
                    Select PDF Files
                  </Button>
                  {selectedFiles.length > 0 && (
                    <Button
                      onClick={clearAllFiles}
                      variant="outline"
                      className="border-red-500 text-red-500 hover:bg-red-500 hover:text-white"
                      disabled={isUploading}
                    >
                      <Trash2 className="h-4 w-4 mr-2" />
                      Clear All
                    </Button>
                  )}
                  <span className="text-sm text-muted-foreground">
                    {selectedFiles.length > 0
                      ? `${selectedFiles.length} file(s) selected`
                      : "No files selected"}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    Max file size: 100MB per file
                  </span>
                </div>
                {/* Selected Files List */}
                {selectedFiles.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-sm font-medium">Selected Files:</p>
                    <div className="space-y-2 max-h-60 overflow-y-auto custom-scrollbar">
                      {selectedFiles.map((file, index) => (
                        <div
                          key={index}
                          className="flex items-center justify-between p-3 bg-muted rounded-lg"
                        >
                          <div className="flex items-center gap-2 flex-1 min-w-0">
                            <FileText className="h-4 w-4 text-army-olive flex-shrink-0" />
                            <span className="text-sm truncate">
                              {file.name}
                            </span>
                            <span className="text-xs text-muted-foreground flex-shrink-0">
                              ({(file.size / 1024 / 1024).toFixed(2)} MB)
                            </span>
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => removeFile(index)}
                            disabled={isUploading}
                            className="ml-2 flex-shrink-0"
                          >
                            Remove
                          </Button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {/* Upload Button */}
                <Button
                  onClick={handleUpload}
                  disabled={selectedFiles.length === 0 || isUploading}
                  className="w-full bg-army-olive hover:bg-army-olive/90 text-white"
                >
                  {isUploading ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2" />
                      Uploading...
                    </>
                  ) : (
                    <>
                      <Upload className="h-4 w-4 mr-2" />
                      Upload Documents
                    </>
                  )}
                </Button>
                {/* Success Message */}
                {uploadSuccess && (
                  <motion.div
                    initial={{ opacity: 0, y: -10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="flex items-center gap-2 p-3 bg-green-50 dark:bg-green-950/20 border border-green-200 dark:border-green-800 rounded-lg"
                  >
                    <CheckCircle2 className="h-5 w-5 text-green-600 dark:text-green-400" />
                    <span className="text-sm text-green-800 dark:text-green-200">
                      Documents uploaded successfully!
                    </span>
                  </motion.div>
                )}
              </div>
            </CardContent>
          </Card>
        </motion.div>

        {/* Uploaded Files List Card */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.2 }}
        >
          <Card className="army-card border-army-olive/30">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FileText className="h-6 w-6 text-army-olive" />
                Uploaded Documents
              </CardTitle>
              <CardDescription>
                View, download, and manage uploaded PDF documents
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {/* Search Bar */}
              <div className="relative">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Search files by name..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-10 pr-4 py-2 border border-input rounded-md bg-background text-sm focus:outline-none focus:ring-2 focus:ring-army-olive focus:ring-offset-2"
                />
              </div>

              {/* Files List */}
              {isLoadingFiles ? (
                <div className="flex items-center justify-center py-8">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-army-olive"></div>
                </div>
              ) : filteredFiles.length === 0 ? (
                <div className="text-center py-8 text-muted-foreground">
                  {searchQuery
                    ? "No files match your search."
                    : "No files uploaded yet."}
                </div>
              ) : (
                <div className="space-y-2 max-h-96 overflow-y-auto custom-scrollbar">
                  {filteredFiles.map((file) => (
                    <div
                      key={file.filename}
                      className="flex items-center justify-between p-3 bg-muted rounded-lg hover:bg-muted/80 transition-colors"
                    >
                      <div className="flex items-center gap-3 flex-1 min-w-0">
                        <FileText className="h-5 w-5 text-army-olive flex-shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium truncate">
                            {file.filename}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleDownloadFile(file.filename)}
                          className="text-army-olive hover:text-army-olive hover:bg-army-olive/10"
                        >
                          <Download className="h-4 w-4 mr-1" />
                          Download
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleDeleteFile(file.filename)}
                          disabled={deletingFiles.has(file.filename)}
                          className="text-red-500 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/20"
                        >
                          {deletingFiles.has(file.filename) ? (
                            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-red-500"></div>
                          ) : (
                            <>
                              <Trash2 className="h-4 w-4 mr-1" />
                              Delete
                            </>
                          )}
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Files Count */}
              {uploadedFiles.length > 0 && (
                <div className="text-sm text-muted-foreground pt-2 border-t">
                  Showing {filteredFiles.length} of {uploadedFiles.length} file(s)
                  {searchQuery && ` matching "${searchQuery}"`}
                </div>
              )}
            </CardContent>
          </Card>
        </motion.div>
      </div>
    </DashboardLayout>
  );
};
export default ChatAdmin;