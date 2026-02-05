"use client";

import { Button } from "@/Components/UI/Button";
import { Upload, FileText, X, Plus, Trash2, List, RefreshCw } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { useUserStore } from "@/lib/stores/userStore";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import axios from "axios";
import {
  getMyDomains,
  addFileToMILBot,
  deleteMILBotFile,
  addFileToPublishedMILBot,
  deleteFileFromPublishedMILBot,
} from "@/lib/constants";
import { sessionLoggedOut } from "@/lib/utils";
import { toast } from "@/Hooks/useToast";
import { motion } from "framer-motion";
import { Label } from "@/Components/UI/Label";

interface Domain {
  name: string;
  description: string;
  category: { name: string };
  files: { filename: string }[];
  is_published: boolean;
}

interface UploadedFile {
  id: string;
  name: string;
  size: number;
  file: File;
}

const SubadminPanel: React.FC = () => {
  const router = useRouter();
  const { role } = useUserStore();
  const [myDomains, setMyDomains] = useState<Domain[]>([]);
  const [selectedDomain, setSelectedDomain] = useState<Domain | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    if (role !== "user") {
      router.push("/dashboard");
    }
  }, [role, router]);

  useEffect(() => {
    fetchMyDomains();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchMyDomains = async () => {
    try {
      setLoading(true);
      const response = await axios.get(getMyDomains, {
        withCredentials: true,
      });
      setMyDomains(response.data.domains || []);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const allowedExtensions = ['pdf', 'txt'];
    
    // Check if all files have valid extensions
    const invalidFiles = files.filter((file) => {
      const extension = file.name.split('.').pop()?.toLowerCase() || '';
      return !allowedExtensions.includes(extension);
    });
    
    if (invalidFiles.length > 0) {
      toast({
        title: "Invalid File Type",
        description: `Only ${allowedExtensions.join(', ')} files are allowed. Please remove invalid files and try again.`,
        variant: "destructive",
      });
      // Reset the file input
      e.target.value = '';
      return;
    }
    
    const newFiles: UploadedFile[] = files.map((file) => ({
      id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
      name: file.name,
      size: file.size,
      file: file,
    }));

    setUploadedFiles((prev) => [...prev, ...newFiles]);
    toast({
      title: "Files selected",
      description: `${files.length} file(s) ready to upload`,
    });
  };

  const removeFile = (fileId: string) => {
    setUploadedFiles((prev) => prev.filter((f) => f.id !== fileId));
  };

  const handleUploadFiles = async () => {
    if (!selectedDomain || uploadedFiles.length === 0) return;

    try {
      setUploading(true);
      const formData = new FormData();
      formData.append("domain", selectedDomain.name);
      uploadedFiles.forEach((uploadedFile) => {
        formData.append("files", uploadedFile.file);
      });

      const endpoint = selectedDomain.is_published
        ? addFileToPublishedMILBot
        : addFileToMILBot;

      await axios.post(endpoint, formData, {
        withCredentials: true,
      });

      toast({
        title: "Files uploaded, please refresh to see changes",
        description: `Successfully uploaded ${uploadedFiles.length} file(s) to ${selectedDomain.name}`,
      });

      setUploadedFiles([]);
      fetchMyDomains();
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteFile = async (filename: string) => {
    if (!selectedDomain) return;

    try {
      const formData = new FormData();
      formData.append("domain", selectedDomain.name);
      formData.append("filename", filename);

      const endpoint = selectedDomain.is_published
        ? deleteFileFromPublishedMILBot
        : deleteMILBotFile;

      await axios.post(endpoint, formData, {
        withCredentials: true,
      });

      toast({
        title: "File deleted",
        description: `Successfully deleted ${filename}`,
      });

      fetchMyDomains();
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  };

  if (loading) {
    return (
      <DashboardLayout
        title="Subadmin Panel"
        description="Manage your assigned MIL bots"
      >
        <div className="flex items-center justify-center h-64">
          <p className="text-muted-foreground">Loading your domains...</p>
        </div>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="Subadmin Panel"
      description="Manage files for your assigned MIL bots"
    >
      <div className="flex max-h-[85dvh] overflow-y-auto custom-scrollbar gap-6">
        {/* Left Sidebar - Domain List */}
        <motion.div
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          className="w-80 min-w-80 max-w-80 flex-shrink-0 bg-card/90 backdrop-blur-sm border-r border-border/50 shadow-lg flex flex-col h-full"
        >
          <div className="p-6 border-b border-border/50">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-army-olive">My MIL Bots</h2>
                <p className="text-xs text-muted-foreground mt-1">
                  {myDomains.length} bot(s) assigned to you
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={fetchMyDomains}
                disabled={loading}
                className="h-8 w-8 p-0"
                title="Refresh list"
              >
                <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              </Button>
            </div>
          </div>

          <nav className="p-4 space-y-3 flex-1 overflow-y-auto">
            {myDomains.length === 0 ? (
              <div className="text-center py-8">
                <List className="h-12 w-12 mx-auto text-muted-foreground mb-3" />
                <p className="text-sm text-muted-foreground">
                  No MIL bots assigned yet
                </p>
                <p className="text-xs text-muted-foreground mt-2">
                  Contact your admin to get access
                </p>
              </div>
            ) : (
              myDomains.map((domain, index) => (
                <motion.div
                  key={domain.name}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.1 }}
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.98 }}
                >
                  <Button
                    variant={
                      selectedDomain?.name === domain.name ? "default" : "ghost"
                    }
                    className={`w-full justify-start h-auto p-4 rounded-lg transition-all duration-200 ${
                      selectedDomain?.name === domain.name
                        ? "army-gradient-primary text-white shadow-lg border border-army-olive/30"
                        : "hover:bg-army-olive/10 border border-transparent hover:border-army-olive/20"
                    }`}
                    onClick={() => setSelectedDomain(domain)}
                  >
                    <div className="text-left w-full">
                      <div className="font-medium text-sm">{domain.name}</div>
                      <div
                        className={`text-xs mt-1 ${
                          selectedDomain?.name === domain.name
                            ? "text-white/80"
                            : "text-muted-foreground"
                        }`}
                      >
                        {domain.category.name} • {domain.files.length} files
                      </div>
                      <div className="text-xs mt-1">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] ${
                            domain.is_published
                              ? "bg-green-500/20 text-black"
                              : " text-black"
                          }`}
                        >
                          {domain.is_published ? "Published" : "Unpublished"}
                        </span>
                      </div>
                    </div>
                  </Button>
                </motion.div>
              ))
            )}
          </nav>
        </motion.div>

        {/* Right Content - File Management */}
        <motion.div
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          className="flex-1 overflow-y-auto max-h-[85dhv] custom-scrollbar"
        >
          {!selectedDomain ? (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <FileText className="h-16 w-16 mx-auto text-muted-foreground mb-4" />
                <p className="text-muted-foreground">
                  Select a MIL bot to manage its files
                </p>
              </div>
            </div>
          ) : (
            <div className="p-6 space-y-6">
              {/* Domain Info */}
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-xl">
                    {selectedDomain.name}
                  </CardTitle>
                  <CardDescription>
                    {selectedDomain.description}
                  </CardDescription>
                </CardHeader>
              </Card>

              {/* Upload Files */}
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <Upload className="h-4 w-4" />
                    Upload New Files
                  </CardTitle>
                  <CardDescription className="text-sm">
                    Add documents to this MIL bot
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div
                    className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-6 text-center hover:border-muted-foreground/40 transition-colors cursor-pointer"
                    onClick={() =>
                      document.getElementById("file-upload-subadmin")?.click()
                    }
                  >
                    <Upload className="h-8 w-8 mx-auto mb-2 text-muted-foreground" />
                    <p className="text-sm text-muted-foreground mb-1">
                      Drop files here or click to browse
                    </p>
                    <p className="text-xs text-muted-foreground mb-3">
                      PDF, TXT (Max 100MB each)
                    </p>
                    <input
                      type="file"
                      multiple
                      accept=".pdf,.txt"
                      onChange={handleFileUpload}
                      className="hidden"
                      id="file-upload-subadmin"
                    />
                    <Button variant="outline" size="sm">
                      Select Files
                    </Button>
                  </div>

                  {uploadedFiles.length > 0 && (
                    <div className="space-y-2">
                      <Label className="text-sm">
                        Selected Files ({uploadedFiles.length})
                      </Label>
                      <div className="space-y-1.5 max-h-32 overflow-y-auto">
                        {uploadedFiles.map((file) => (
                          <div
                            key={file.id}
                            className="flex items-center justify-between p-2.5 bg-muted/50 rounded-lg"
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              <FileText className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                              <div className="min-w-0">
                                <p className="text-sm font-medium truncate">
                                  {file.name}
                                </p>
                                <p className="text-xs text-muted-foreground">
                                  {formatFileSize(file.size)}
                                </p>
                              </div>
                            </div>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => removeFile(file.id)}
                              className="text-destructive hover:text-destructive h-8 w-8 p-0"
                            >
                              <X className="h-4 w-4" />
                            </Button>
                          </div>
                        ))}
                      </div>
                      <Button
                        onClick={handleUploadFiles}
                        disabled={uploading}
                        className="w-full"
                      >
                        <Plus className="h-4 w-4 mr-2" />
                        {uploading
                          ? "Uploading..."
                          : `Upload ${uploadedFiles.length} File(s)`}
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Existing Files */}
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="flex items-center gap-2 text-lg">
                        <FileText className="h-4 w-4" />
                        Existing Files
                      </CardTitle>
                      <CardDescription className="text-sm">
                        {selectedDomain.files.length} file(s) in this bot
                      </CardDescription>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={fetchMyDomains}
                      disabled={loading}
                      className="h-8 w-8 p-0"
                      title="Refresh file list"
                    >
                      <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
                    </Button>
                  </div>
                </CardHeader>
                <CardContent>
                  {selectedDomain.files.length === 0 ? (
                    <p className="text-sm text-muted-foreground text-center py-8">
                      No files uploaded yet
                    </p>
                  ) : (
                    <div className="space-y-2 max-h-96 overflow-y-auto">
                      {selectedDomain.files.map((file, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between p-3 bg-muted/50 rounded-lg hover:bg-muted/70 transition-colors"
                        >
                          <div className="flex items-center gap-3 min-w-0">
                            <FileText className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                            <p className="text-sm font-medium truncate">
                              {file.filename}
                            </p>
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDeleteFile(file.filename)}
                            className="text-destructive hover:text-destructive"
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          )}
        </motion.div>
      </div>
    </DashboardLayout>
  );
};

export default SubadminPanel;