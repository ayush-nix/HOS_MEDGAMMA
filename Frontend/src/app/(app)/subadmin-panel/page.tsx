"use client";

import { Button } from "@/Components/UI/Button";
import { Upload, FileText, X, Plus, Trash2, List, RefreshCw, Shield, Search, Loader2, Copy, Code, Rocket } from "lucide-react";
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
  unpublishMILBot,
  addWhitelistedUser,
  removeWhitelistedUser,
  getWhitelistedUsers,
  getAllUsers,
  aiaasGetMyRequests,
  aiaasGetWidgetCode,
  aiaasPublishChatbot,
  publishMILBotStatus,
} from "@/lib/constants";
import { sessionLoggedOut } from "@/lib/utils";
import { toast } from "@/Hooks/useToast";
import { motion } from "framer-motion";
import { Label } from "@/Components/UI/Label";
import ConfirmDialog from "@/Components/UI/ConfirmDialog";
import { Badge } from "@/Components/UI/Badge";

interface Domain {
  name: string;
  description: string;
  category: { name: string };
  files: { filename: string }[];
  is_published: boolean;
  is_publishing?: boolean;
  publish_job_id?: string;
  is_private?: boolean;
  whitelisted_users?: string[];
}

interface User {
  id: string;
  role: string;
  is_active: boolean;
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
  const [refreshing, setRefreshing] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({
    isOpen: false,
    title: '',
    description: '',
    onConfirm: () => { },
  });

  // Whitelist state for selected domain
  const [whitelistedUsers, setWhitelistedUsers] = useState<string[]>([]);
  const [loadingWhitelist, setLoadingWhitelist] = useState(false);
  const [availableUsers, setAvailableUsers] = useState<User[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [whitelistSearchQuery, setWhitelistSearchQuery] = useState("");
  const [widgetCode, setWidgetCode] = useState<string | null>(null);
  const [loadingWidgetCode, setLoadingWidgetCode] = useState(false);
  const [showWidgetCode, setShowWidgetCode] = useState(false);
  const [publishing, setPublishing] = useState(false);

  useEffect(() => {
    if (role !== "user") {
      router.push("/dashboard");
    }
  }, [role, router]);

  useEffect(() => {
    fetchMyDomains();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load all active users (for whitelist selection UI)
  useEffect(() => {
    const fetchUsers = async () => {
      try {
        setLoadingUsers(true);
        const response = await axios.get(getAllUsers, {
          withCredentials: true,
        });
        const users = response.data.filter(
          (user: User) => user.role === "user" && user.is_active
        );
        setAvailableUsers(users);
      } catch {
        toast({
          title: "Warning",
          description: "Could not load users for whitelist management.",
          variant: "destructive",
        });
      } finally {
        setLoadingUsers(false);
      }
    };

    fetchUsers();
  }, []);

  // Sync selectedDomain when myDomains updates (e.g. after file upload/delete)
  useEffect(() => {
    if (selectedDomain && myDomains.length > 0) {
      const updated = myDomains.find(d => d.name === selectedDomain.name);
      if (updated && JSON.stringify(updated) !== JSON.stringify(selectedDomain)) {
        setSelectedDomain(updated);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [myDomains]);

  // Detect if selected domain is already publishing and show toast + start polling
  useEffect(() => {
    if (selectedDomain?.is_publishing && selectedDomain?.publish_job_id) {
      toast({ title: 'Publishing In Progress', description: `${selectedDomain.name} is currently being published. Please wait.` });
      setPublishing(true);
      pollPublishStatus(selectedDomain.publish_job_id);
    } else {
      setPublishing(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedDomain?.name, selectedDomain?.is_publishing]);

  const pollPublishStatus = (jobId: string) => {
    const interval = setInterval(async () => {
      try {
        const res = await axios.get(publishMILBotStatus(jobId), { withCredentials: true });
        const status = res.data?.status;
        if (status === 'succeeded') {
          clearInterval(interval);
          setPublishing(false);
          toast({ title: 'Published', description: 'Bot published successfully!' });
          fetchMyDomains(true);
        } else if (status === 'failed') {
          clearInterval(interval);
          setPublishing(false);
          toast({ title: 'Publish Failed', description: res.data?.error || 'Publishing failed. Please try again.', variant: 'destructive' });
          fetchMyDomains(true);
        }
      } catch {
        clearInterval(interval);
        setPublishing(false);
      }
    }, 3000);
  };

  // Load whitelist whenever selected domain changes (for private bots)
  useEffect(() => {
    const fetchWhitelist = async () => {
      if (!selectedDomain || !selectedDomain.is_private) {
        setWhitelistedUsers([]);
        return;
      }
      try {
        setLoadingWhitelist(true);
        const resp = await axios.get(getWhitelistedUsers(selectedDomain.name), {
          withCredentials: true,
        });
        const list: string[] = resp.data?.whitelisted_users || [];
        setWhitelistedUsers(list);
      } catch (error) { // eslint-disable-line @typescript-eslint/no-unused-vars
        // Subadmin is allowed on backend; if it fails, surface a warning but don't break panel
        toast({
          title: "Warning",
          description: "Could not load whitelist for this bot.",
          variant: "destructive",
        });
      } finally {
        setLoadingWhitelist(false);
      }
    };

    fetchWhitelist();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedDomain?.name, selectedDomain?.is_private]);

  const fetchMyDomains = async (isRefresh: boolean = false) => {
    try {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      const response = await axios.get(getMyDomains, {
        withCredentials: true,
      });
      setMyDomains(response.data.domains || []);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    } finally {
      if (isRefresh) {
        setRefreshing(false);
      } else {
        setLoading(false);
      }
    }
  };

  // Re-fetch current domain status to ensure we have the latest is_published state
  const getCurrentDomainStatus = async (domainName: string): Promise<Domain | null> => {
    try {
      const response = await axios.get(getMyDomains, {
        withCredentials: true,
      });
      const domains: Domain[] = response.data.domains || [];
      return domains.find(d => d.name === domainName) || null;
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      return null;
    }
  };


  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const allowedExtensions = ['pdf', 'txt', 'docx', 'doc', 'pptx', 'ppt'];
    const allowedFiles = files.filter((file) => allowedExtensions.includes(file.name.split('.').pop()?.toLowerCase() || ''));

    if (allowedFiles.length !== files.length) {
      toast({
        title: "Invalid File Type",
        description: `Only ${allowedExtensions.join(', ')} files are allowed. ${files.length - allowedFiles.length} file(s) were skipped.`,
        variant: "destructive",
      });
    }

    if (allowedFiles.length === 0) {
      return;
    }

    const newFiles: UploadedFile[] = allowedFiles.map((file) => ({
      id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
      name: file.name,
      size: file.size,
      file: file,
    }));

    setUploadedFiles((prev) => [...prev, ...newFiles]);
    toast({
      title: "Files selected",
      description: `${allowedFiles.length} file(s) ready to upload`,
    });
  };

  const removeFile = (fileId: string) => {
    setUploadedFiles((prev) => prev.filter((f) => f.id !== fileId));
  };

  const handleUploadFiles = async () => {
    if (!selectedDomain || uploadedFiles.length === 0) return;

    // Re-fetch current domain status to ensure we have latest is_published state
    const currentDomain = await getCurrentDomainStatus(selectedDomain.name);
    const isCurrentlyPublished = currentDomain?.is_published ?? selectedDomain.is_published;

    if (isCurrentlyPublished) {
      setConfirmDialog({
        isOpen: true,
        title: 'Unpublish & Upload',
        description: selectedDomain.category.name === 'reqaiaas'
          ? 'Adding a file will unpublish this domain. Please publish it again. Do you want to proceed?'
          : 'Adding a file will unpublish this domain. Please contact admin to publish it again. Do you want to proceed?',
        onConfirm: async () => {
          await handleUnpublish(false);
          executeUploadFiles();
        }
      });
    } else {
      executeUploadFiles();
    }
  };

  const executeUploadFiles = async () => {
    if (!selectedDomain) return;

    try {
      setUploading(true);
      const formData = new FormData();
      formData.append("domain", selectedDomain.name);
      uploadedFiles.forEach((uploadedFile) => {
        formData.append("files", uploadedFile.file);
      });

      const endpoint = addFileToMILBot;

      await axios.post(endpoint, formData, {
        withCredentials: true,
      });

      toast({
        title: "Files uploaded, please refresh to see changes",
        description: `Successfully uploaded ${uploadedFiles.length} file(s) to ${selectedDomain.name}`,
      });

      setUploadedFiles([]);
      fetchMyDomains(true);
    } catch (error) {
      // Handle publishing-in-progress error
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({
          title: "Publishing In Progress",
          description: "This domain is currently being published. Please wait and try again.",
          variant: "destructive",
        });
        fetchMyDomains(true); // Refresh to get latest status
        return;
      }
      sessionLoggedOut(error, toast, router);
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteFile = async (filename: string) => {
    if (!selectedDomain) return;

    // Re-fetch current domain status to ensure we have latest is_published state
    const currentDomain = await getCurrentDomainStatus(selectedDomain.name);
    const isCurrentlyPublished = currentDomain?.is_published ?? selectedDomain.is_published;

    if (isCurrentlyPublished) {
      setConfirmDialog({
        isOpen: true,
        title: 'Unpublish & Delete',
        description: selectedDomain.category.name === 'reqaiaas'
          ? 'Deleting a file will unpublish this domain. Please publish it again. Do you want to proceed?'
          : 'Deleting a file will unpublish this domain. Please contact admin to publish it again. Do you want to proceed?',
        onConfirm: async () => {
          await handleUnpublish(false);
          executeDeleteFile(filename);
        }
      });
    } else {
      executeDeleteFile(filename);
    }
  };

  const executeDeleteFile = async (filename: string) => {
    if (!selectedDomain) return;

    try {
      const formData = new FormData();
      formData.append("domain", selectedDomain.name);
      formData.append("filename", filename);

      const endpoint = deleteMILBotFile;

      await axios.post(endpoint, formData, {
        withCredentials: true,
      });

      toast({
        title: "File deleted",
        description: `Successfully deleted ${filename}`,
      });

      fetchMyDomains(true);
    } catch (error) {
      // Handle publishing-in-progress error
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({
          title: "Publishing In Progress",
          description: "This domain is currently being published. Please wait and try again.",
          variant: "destructive",
        });
        fetchMyDomains(true); // Refresh to get latest status
        return;
      }
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleUnpublish = async (showToast: boolean = true) => {
    if (!selectedDomain) return;

    try {
      setRefreshing(true);
      const formData = new FormData();
      formData.append("domain", selectedDomain.name);

      await axios.post(unpublishMILBot, formData, {
        withCredentials: true,
      });

      if (showToast) {
        toast({
          title: "MIL Bot Unpublished",
          description: `${selectedDomain.name} is now unpublished. You can now add or delete files.`,
        });
      }

      fetchMyDomains(true);
      // Update selected domain in state
      setSelectedDomain(prev => prev ? { ...prev, is_published: false } : null);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    } finally {
      setRefreshing(false);
    }
  };
  const handleToggleWhitelistUser = async (userId: string) => {
    if (!selectedDomain) return;

    const isSelected = whitelistedUsers.includes(userId);
    try {
      if (isSelected) {
        await axios.post(
          removeWhitelistedUser,
          { domain: selectedDomain.name, user_id: userId },
          { withCredentials: true },
        );
        setWhitelistedUsers((prev) => prev.filter((id) => id !== userId));
        toast({
          title: "User removed",
          description: `${userId} removed from whitelist.`,
        });
      } else {
        await axios.post(
          addWhitelistedUser,
          { domain: selectedDomain.name, user_id: userId },
          { withCredentials: true },
        );
        if (!whitelistedUsers.includes(userId)) {
          setWhitelistedUsers((prev) => [...prev, userId]);
        }
        toast({
          title: "User whitelisted",
          description: `${userId} can now access this private bot.`,
        });
      }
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
    <>
      <ConfirmDialog
        isOpen={confirmDialog.isOpen}
        onClose={() => setConfirmDialog({ ...confirmDialog, isOpen: false })}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant="warning"
        confirmText="Yes, Proceed"
      />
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
                  onClick={() => fetchMyDomains(true)}
                  disabled={refreshing}
                  className="h-8 w-8 p-0"
                  title="Refresh list"
                >
                  <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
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
                      className={`w-full justify-start h-auto p-4 rounded-lg transition-all duration-200 ${selectedDomain?.name === domain.name
                        ? "army-gradient-primary text-white shadow-lg border border-army-olive/30"
                        : "hover:bg-army-olive/10 border border-transparent hover:border-army-olive/20"
                        }`}
                      onClick={() => setSelectedDomain(domain)}
                    >
                      <div className="text-left w-full">
                        <div className="font-medium text-sm">{domain.name}</div>
                        <div
                          className={`text-xs mt-1 ${selectedDomain?.name === domain.name
                            ? "text-white/80"
                            : "text-muted-foreground"
                            }`}
                        >
                          {domain.category.name} • {domain.files.length} files
                        </div>
                        <div className="text-xs mt-1">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] ${domain.is_published
                              ? "bg-green-500/20 text-black"
                              : " text-black"
                              }`}
                          >
                            {domain.is_published ? "Published" : "Unpublished"}
                          </span>
                          {domain.is_private && (
                            <span className="ml-2 px-2 py-0.5 rounded-full text-[10px] bg-red-500/15 text-red-700 border border-red-500/40">
                              Private
                            </span>
                          )}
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
                  <CardHeader className="pb-3 flex flex-row items-center justify-between">
                    <div>
                      <CardTitle className="text-xl flex items-center gap-2">
                        {selectedDomain.name}
                        {selectedDomain.is_private && (
                          <Badge variant="destructive" className="text-xs">
                            Private
                          </Badge>
                        )}
                      </CardTitle>
                      <CardDescription>
                        {selectedDomain.description}
                      </CardDescription>
                    </div>
                  </CardHeader>
                </Card>

                {/* Widget Code — only for reqaiaas category domains */}
                {selectedDomain.category.name === 'reqaiaas' && (
                  <Card>
                    <CardHeader className="pb-3">
                      <CardTitle className="flex items-center gap-2 text-lg">
                        <Code className="h-4 w-4" />
                        Embeddable Widget Code
                      </CardTitle>
                      <CardDescription className="text-sm">
                        Copy and paste this code before <code className="bg-muted px-1 rounded text-xs">&lt;/body&gt;</code> in your website&apos;s HTML to embed the chatbot.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {!showWidgetCode ? (
                        <Button
                          onClick={async () => {
                            try {
                              setLoadingWidgetCode(true);
                              // Fetch user's aiaas requests to find the one matching this domain
                              const reqsRes = await axios.get(aiaasGetMyRequests, { withCredentials: true });
                              const matchingReq = reqsRes.data.find(
                                (r: { milbot_domain_name: string; status: string }) =>
                                  r.milbot_domain_name === selectedDomain.name && r.status === 'approved'
                              );
                              if (!matchingReq) {
                                toast({ title: 'Error', description: 'No approved AIaaS request found for this domain', variant: 'destructive' });
                                return;
                              }
                              const codeRes = await axios.get(aiaasGetWidgetCode(matchingReq.id), { withCredentials: true });
                              setWidgetCode(codeRes.data.widget_code);
                              setShowWidgetCode(true);
                            } catch (error) {
                              sessionLoggedOut(error, toast, router);
                            } finally {
                              setLoadingWidgetCode(false);
                            }
                          }}
                          disabled={loadingWidgetCode}
                          variant="outline"
                          className="border-army-olive text-army-olive hover:bg-army-olive/10"
                        >
                          {loadingWidgetCode ? <Loader2 className="animate-spin mr-2 h-4 w-4" /> : <Code className="mr-2 h-4 w-4" />}
                          Show Widget Code
                        </Button>
                      ) : (
                        <>
                          <div className="flex justify-end gap-2">
                            <Button
                              size="sm"
                              onClick={() => {
                                if (widgetCode) {
                                  navigator.clipboard.writeText(widgetCode);
                                  toast({ title: 'Copied!', description: 'Widget code copied to clipboard' });
                                }
                              }}
                              className="bg-army-olive text-white text-xs"
                            >
                              <Copy className="mr-1 h-3 w-3" /> Copy Code
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setShowWidgetCode(false)}
                              className="text-xs"
                            >
                              Hide
                            </Button>
                          </div>
                          <pre className="bg-gray-900 text-green-400 p-4 rounded-lg text-xs max-h-[300px] overflow-y-auto font-mono whitespace-pre-wrap break-all max-w-full overflow-x-hidden">
                            {widgetCode}
                          </pre>
                        </>
                      )}
                    </CardContent>
                  </Card>
                )}

                {/* Publish Button — only for reqaiaas category domains */}
                {selectedDomain.category.name === 'reqaiaas' && (
                  <Card>
                    <CardHeader className="pb-3">
                      <CardTitle className="flex items-center gap-2 text-lg">
                        <Rocket className="h-4 w-4" />
                        Publish Bot
                      </CardTitle>
                      <CardDescription className="text-sm">
                        {selectedDomain.is_published
                          ? 'This bot is currently published and live.'
                          : 'Publish this bot to make it available for querying via the widget.'}
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      {selectedDomain.is_published ? (
                        <div className="flex items-center gap-2">
                          <Badge className="bg-green-100 text-green-800 border-green-200 border">Published</Badge>
                          <span className="text-xs text-gray-500">Bot is live and serving queries</span>
                        </div>
                      ) : (
                        <Button
                          onClick={async () => {
                            try {
                              setPublishing(true);
                              const reqsRes = await axios.get(aiaasGetMyRequests, { withCredentials: true });
                              const matchingReq = reqsRes.data.find(
                                (r: { milbot_domain_name: string; status: string; approved_features: string[] | null }) =>
                                  r.milbot_domain_name === selectedDomain.name && r.status === 'approved' && r.approved_features?.includes('chatbot')
                              );
                              if (!matchingReq) {
                                toast({ title: 'Error', description: 'No approved AIaaS chatbot request found for this domain', variant: 'destructive' });
                                setPublishing(false);
                                return;
                              }
                              const pubRes = await axios.post(aiaasPublishChatbot(matchingReq.id), {}, { withCredentials: true });
                              const jobId = pubRes.data?.job_id;
                              toast({ title: 'Publishing Started', description: `${selectedDomain.name} is being published. This may take a moment.` });
                              if (jobId) {
                                pollPublishStatus(jobId);
                              }
                            } catch (error) {
                              if (axios.isAxiosError(error) && error.response?.status === 409) {
                                toast({ title: 'Publishing In Progress', description: 'This domain is already being published.', variant: 'destructive' });
                              } else {
                                sessionLoggedOut(error, toast, router);
                              }
                              setPublishing(false);
                            }
                          }}
                          disabled={publishing || selectedDomain.files.length === 0}
                          className="army-gradient-primary text-white font-bold"
                        >
                          {publishing ? <Loader2 className="animate-spin mr-2 h-4 w-4" /> : <Rocket className="mr-2 h-4 w-4" />}
                          {publishing ? 'Publishing...' : 'Publish Bot'}
                        </Button>
                      )}
                      {selectedDomain.files.length === 0 && !selectedDomain.is_published && (
                        <p className="text-xs text-amber-600 mt-2">Upload at least one file before publishing.</p>
                      )}
                    </CardContent>
                  </Card>
                )}

                {/* Access Control / Whitelist (only for private bots, excluding chatbot-feature bots) */}
                {selectedDomain.is_private && selectedDomain.category.name !== 'reqaiaas' && (
                  <Card>
                    <CardHeader className="pb-3">
                      <CardTitle className="flex items-center gap-2 text-lg">
                        <Shield className="h-4 w-4" />
                        Access Control
                      </CardTitle>
                      <CardDescription className="text-sm">
                        Manage whitelisted users who can access this private bot.
                        Admins always have access.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {/* Search users */}
                      <div className="space-y-2">
                        <Label className="text-sm">Search Users</Label>
                        <div className="relative">
                          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                          <input
                            type="text"
                            value={whitelistSearchQuery}
                            onChange={(e) => setWhitelistSearchQuery(e.target.value)}
                            className="pl-9 h-9 w-full rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                            placeholder="Search users by user Id..."
                          />
                          {whitelistSearchQuery && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => setWhitelistSearchQuery("")}
                              className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0"
                            >
                              <X className="h-3 w-3" />
                            </Button>
                          )}
                        </div>
                      </div>

                      {/* Selected whitelist pills */}
                      {whitelistedUsers.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 p-2 bg-muted/30 rounded-lg">
                          {whitelistedUsers.map((userId) => (
                            <Badge
                              key={userId}
                              variant="secondary"
                              className="flex items-center gap-1 pr-1"
                            >
                              <span className="text-xs truncate max-w-[150px]">
                                {userId}
                              </span>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => handleToggleWhitelistUser(userId)}
                                className="h-4 w-4 p-0 hover:bg-transparent"
                              >
                                <X className="h-3 w-3" />
                              </Button>
                            </Badge>
                          ))}
                        </div>
                      )}

                      {/* User list with checkboxes */}
                      <div className="space-y-2">
                        <Label className="text-sm">
                          Whitelisted Users{" "}
                          {loadingWhitelist && (
                            <span className="text-xs text-muted-foreground">
                              (loading current whitelist...)
                            </span>
                          )}
                          {loadingUsers && (
                            <span className="text-xs text-muted-foreground ml-2 inline-flex items-center gap-1">
                              <Loader2 className="h-3 w-3 animate-spin" />
                              Loading users...
                            </span>
                          )}
                        </Label>
                        <div className="border rounded-lg max-h-56 overflow-y-auto">
                          {availableUsers.length === 0 && !loadingUsers ? (
                            <p className="text-xs text-muted-foreground text-center py-4">
                              No users available.
                            </p>
                          ) : (
                            (() => {
                              const query = whitelistSearchQuery.toLowerCase().trim();
                              const filtered = query
                                ? availableUsers.filter((u) =>
                                  u.id.toLowerCase().includes(query)
                                )
                                : availableUsers;

                              if (filtered.length === 0) {
                                return (
                                  <p className="text-xs text-muted-foreground text-center py-4">
                                    No users match your search.
                                  </p>
                                );
                              }

                              return filtered.map((user) => {
                                const isSelected = whitelistedUsers.includes(user.id);
                                return (
                                  <div
                                    key={user.id}
                                    onClick={() => handleToggleWhitelistUser(user.id)}
                                    className={`flex items-center gap-2 p-2.5 cursor-pointer transition-colors border-b last:border-b-0 ${isSelected
                                      ? "bg-primary/10 hover:bg-primary/15"
                                      : "hover:bg-muted/50"
                                      }`}
                                  >
                                    <input
                                      type="checkbox"
                                      checked={isSelected}
                                      onChange={() => { }}
                                      className="rounded border-gray-300 text-primary focus:ring-primary"
                                    />
                                    <span className="text-sm flex-1 truncate">{user.id}</span>
                                    {isSelected && (
                                      <Badge
                                        variant="default"
                                        className="text-[10px] px-1.5 py-0 whitespace-nowrap"
                                      >
                                        Whitelisted
                                      </Badge>
                                    )}
                                  </div>
                                );
                              });
                            })()
                          )}
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                )}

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
                      className="border-2 border-dashed rounded-lg p-6 text-center transition-colors border-muted-foreground/25 hover:border-muted-foreground/40 cursor-pointer"
                      onClick={() => {
                        document.getElementById("file-upload-subadmin")?.click()
                      }}
                    >
                      <Upload className="h-8 w-8 mx-auto mb-2 text-muted-foreground" />
                      <p className="text-sm text-muted-foreground mb-1">
                        Drop files here or click to browse
                      </p>
                      <p className="text-xs text-muted-foreground mb-3">
                        PDF, TXT, DOCX, DOC, PPTX, PPT (Max 100MB each)
                      </p>
                      <input
                        type="file"
                        multiple
                        accept=".pdf,.txt,.docx,.doc,.pptx,.ppt"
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
                        onClick={() => fetchMyDomains(true)}
                        disabled={refreshing}
                        className="h-8 w-8 p-0"
                        title="Refresh file list"
                      >
                        <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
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
    </>
  );
};

export default SubadminPanel;