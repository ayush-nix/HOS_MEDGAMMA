import React, { useEffect, useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Badge } from '@/Components/UI/Badge';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/Components/UI/accordion';
import { useToast } from '@/Hooks/useToast';
import { Bot, FileText, Plus, Trash2, Download, Send, Loader2, Users, Pencil, AlertCircle, PlusCircle, MinusCircle, Eye, Search } from 'lucide-react';
import axios, { AxiosError } from 'axios';
import {
  getUnpublishedCategories,
  deleteDomain,
  deleteMILBotFile,
  publishMILBot,
  publishMILBotStatus,
  deleteCategory,
  addFileToMILBot,
  assignSubadmin,
  removeSubadmin,
  getAllUsers,
  getPendingChanges,
  downloadAllFiles,
} from '@/lib/constants';
import { useRouter } from 'next/navigation';
import { sessionLoggedOut } from '@/lib/utils';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import SubadminManager, { User } from './SubadminManager';
import { Input } from '@/Components/UI/Input';

interface FileInfo {
  filename: string;
}

interface MILBot {
  name: string;
  description: string;
  files: FileInfo[];
  subadmins?: string[];
  is_private?: boolean;
}

interface UnpublishedCategory {
  category: string;
  domains: MILBot[];
}

interface PendingFileInfo {
  filename: string;
  added_at?: string;
  deleted_at?: string;
}

interface PendingChanges {
  domain: string;
  pending_added_files: (PendingFileInfo | string)[];
  pending_deleted_files: (PendingFileInfo | string)[];
  last_published_files: string[];
  last_published_at?: string;
}

interface UnpublishedCategoriesProps {
  handleDownloadFile: (botName: string, filename: string) => void;
}

const UnpublishedCategories: React.FC<UnpublishedCategoriesProps> = ({ handleDownloadFile }) => {
  const { toast } = useToast();
  const router = useRouter();
  const [unpublishedCategories, setUnpublishedCategories] = useState<UnpublishedCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploadingBot, setUploadingBot] = useState<string | null>(null);
  const [publishingBot, setPublishingBot] = useState<string | null>(null);
  const [publishStatus, setPublishStatus] = useState<string>('queued');
  const [currentBot, setCurrentBot] = useState<{ categoryName: string; botName: string } | null>(
    null
  );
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

  // Subadmin management state
  const [subadminModalOpen, setSubadminModalOpen] = useState(false);
  const [selectedBotForSubadmin, setSelectedBotForSubadmin] = useState<{ categoryName: string; botName: string; currentSubadmins: string[] } | null>(null);
  const [availableUsers, setAvailableUsers] = useState<User[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);

  // Pending changes state
  const [pendingChangesMap, setPendingChangesMap] = useState<Record<string, PendingChanges>>({});
  const [loadingPendingChanges, setLoadingPendingChanges] = useState<string | null>(null);
  const [expandedPendingChanges, setExpandedPendingChanges] = useState<string | null>(null);

  // Download all state
  const [downloadingAll, setDownloadingAll] = useState<string | null>(null);

  // Search state
  const [domainSearchQuery, setDomainSearchQuery] = useState('');
  const [fileSearchQueries, setFileSearchQueries] = useState<Record<string, string>>({});

  // Helper function to format timestamp
  const formatTimestamp = (isoString: string | null | undefined): string => {
    if (!isoString) return '';
    try {
      const date = new Date(isoString);
      return date.toLocaleString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return '';
    }
  };

  // Helper to get filename from pending file item (handles both old and new format)
  const getFilename = (item: PendingFileInfo | string): string => {
    return typeof item === 'string' ? item : item.filename;
  };

  // Helper to get timestamp from pending file item
  const getAddedAt = (item: PendingFileInfo | string): string | undefined => {
    return typeof item === 'string' ? undefined : item.added_at;
  };

  const getDeletedAt = (item: PendingFileInfo | string): string | undefined => {
    return typeof item === 'string' ? undefined : item.deleted_at;
  };

  const handlePublishBot = async (categoryName: string, botName: string) => {
    try {
      setPublishingBot(botName);
      setPublishStatus('queued');
      const formData = new FormData();
      formData.append('domain', botName);

      const res = await axios.post(publishMILBot, formData, { withCredentials: true });
      const jobId: string = res.data.job_id;

      // Poll for status
      const poll = async (): Promise<void> => {
        return new Promise((resolve, reject) => {
          const interval = setInterval(async () => {
            try {
              const statusRes = await axios.get(publishMILBotStatus(jobId), { withCredentials: true });
              const status: string = statusRes.data.status;
              setPublishStatus(status);

              if (status === 'succeeded') {
                clearInterval(interval);
                resolve();
              } else if (status === 'failed') {
                clearInterval(interval);
                reject(new Error(statusRes.data.error || 'Publishing failed'));
              }
            } catch (err) {
              clearInterval(interval);
              reject(err);
            }
          }, 30000);
        });
      };

      await poll();

      toast({
        title: 'MIL Bot Published',
        description: `${botName} has been successfully published and is now available to users`,
      });

      setUnpublishedCategories((prev) =>
        prev
          .map((category) => {
            if (category.category === categoryName) {
              return {
                ...category,
                domains: category.domains.filter((bot) => bot.name !== botName),
              };
            }
            return category;
          })
          .filter((category) => category.domains.length > 0)
      );
    } catch (error: unknown) {
      if (axios.isAxiosError(error) && error.response?.status === 409) {
        toast({
          title: 'Publish In Progress',
          description: 'A publish is already running for this domain. Please wait.',
          variant: 'destructive',
        });
      } else if (error instanceof Error) {
        toast({
          title: 'Publish Failed',
          description: error.message,
          variant: 'destructive',
        });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    } finally {
      setPublishingBot(null);
      setPublishStatus('queued');
    }
  };

  const handleAddFile = (categoryName: string, botName: string) => {
    setCurrentBot({ categoryName, botName });
    const fileInput = document.getElementById('file-upload-input-unpublished') as HTMLInputElement;
    if (fileInput) {
      fileInput.click();
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const allowedExtensions = ['pdf', 'txt', 'docx', 'doc', 'pptx', 'ppt'];
    const invalidFiles = files.filter(file => {
      const ext = file.name.split('.').pop()?.toLowerCase();
      return !ext || !allowedExtensions.includes(ext);
    });

    if (invalidFiles.length > 0) {
      toast({
        title: "Invalid File Type",
        description: `Only ${allowedExtensions.join(', ')} files are allowed.`,
        variant: "destructive",
      });
      // Filter out invalid files or return if strict
      return;
    }
    if (files.length > 0 && currentBot) {
      handleFileUpload(files, currentBot.categoryName, currentBot.botName);
    }
  };

  const handleFileUpload = async (files: File[], categoryName: string, botName: string) => {
    try {
      setUploadingBot(botName);
      const formData = new FormData();
      formData.append('domain', botName);
      files.forEach((file) => {
        formData.append('files', file);
      });

      await axios.post(addFileToMILBot, formData, { withCredentials: true });

      const newFiles: FileInfo[] = files.map((file) => ({ filename: file.name }));

      setUnpublishedCategories((prev) =>
        prev.map((category) => {
          if (category.category === categoryName) {
            return {
              ...category,
              domains: category.domains.map((bot) => {
                if (bot.name === botName) {
                  return {
                    ...bot,
                    files: [...bot.files, ...newFiles],
                  };
                }
                return bot;
              }),
            };
          }
          return category;
        })
      );

      toast({
        title: 'Files Added',
        description: `${files.length} file(s) have been added to ${botName}`,
      });

      setCurrentBot(null);
      const fileInput = document.getElementById('file-upload-input-unpublished') as HTMLInputElement;
      if (fileInput) {
        fileInput.value = '';
      }

      // Refresh pending changes if currently viewing them
      if (expandedPendingChanges === botName) {
        fetchPendingChanges(botName);
      }
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    } finally {
      setUploadingBot(null);
    }
  };

  const handleDeleteFile = async (categoryName: string, botName: string, filename: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete File',
      description: `Are you sure you want to delete "${filename}"? This action cannot be undone.`,
      onConfirm: () => executeDeleteFile(categoryName, botName, filename),
    });
  };

  const executeDeleteFile = async (categoryName: string, botName: string, filename: string) => {
    try {
      const formData = new FormData();
      formData.append('filename', filename);
      formData.append('domain', botName);
      await axios.post(deleteMILBotFile, formData, { withCredentials: true });

      setUnpublishedCategories((prev) =>
        prev.map((category) => {
          if (category.category === categoryName) {
            return {
              ...category,
              domains: category.domains.map((bot) => {
                if (bot.name === botName) {
                  return {
                    ...bot,
                    files: bot.files.filter((file) => file.filename !== filename),
                  };
                }
                return bot;
              }),
            };
          }
          return category;
        })
      );

      toast({
        title: 'File Deleted',
        description: 'File has been removed from the MIL bot',
      });

      // Refresh pending changes if currently viewing them
      if (expandedPendingChanges === botName) {
        fetchPendingChanges(botName);
      }
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    }
  };

  const handleDeleteBot = async (categoryName: string, botName: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete MIL Bot',
      description: `Are you sure you want to delete the MIL Bot "${botName}" and all its files? This action cannot be undone.`,
      onConfirm: () => executeDeleteBot(categoryName, botName),
    });
  };

  const executeDeleteBot = async (categoryName: string, botName: string) => {
    try {
      const formData = new FormData();
      formData.append('name', botName);
      await axios.post(`${deleteDomain}`, formData, { withCredentials: true });
      setUnpublishedCategories((prev) =>
        prev
          .map((category) => {
            if (category.category === categoryName) {
              return {
                ...category,
                domains: category.domains.filter((bot) => bot.name !== botName),
              };
            }
            return category;
          })
          .filter((category) => category.domains.length > 0)
      );
      toast({
        title: 'MIL Bot Deleted',
        description: 'The unpublished MIL bot has been permanently deleted',
      });
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    }
  };

  const handleDeleteCategory = async (categoryName: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete Category',
      description: `Are you sure you want to delete the entire category "${categoryName}" and all its MIL Bots? This action cannot be undone.`,
      onConfirm: () => executeDeleteCategory(categoryName),
    });
  };

  const executeDeleteCategory = async (categoryName: string) => {
    try {
      const formData = new FormData();
      formData.append('name', categoryName);
      await axios.post(deleteCategory, formData, { withCredentials: true });
      setUnpublishedCategories((prev) =>
        prev.filter((category) => category.category !== categoryName)
      );
      toast({
        title: 'Category Deleted',
        description: 'The category and all its MIL bots have been permanently deleted',
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleEditBot = (categoryName: string, botName: string) => {
    router.push(
      `/sop-admin?view=create&mode=edit&domain=${encodeURIComponent(botName)}&category=${encodeURIComponent(categoryName)}&source=unpublished`
    );
  };

  useEffect(() => {
    const fetchUnpublishedCategories = async () => {
      try {
        const response = await axios.get(getUnpublishedCategories, { withCredentials: true });
        setUnpublishedCategories(response.data);
        setLoading(false);
      } catch (error: unknown) {
        if (error instanceof AxiosError && error.response?.status === 401) {
          sessionLoggedOut(error, toast, router);
        } else {
          console.error('Failed to fetch unpublished categories', error);
          toast({
            title: 'Error',
            description: 'Failed to fetch unpublished categories',
            variant: 'destructive',
          });
        }
        setLoading(false);
      }
    };
    fetchUnpublishedCategories();
  }, [toast, router]);

  const fetchUsers = async () => {
    try {
      setLoadingUsers(true);
      const response = await axios.get(getAllUsers, { withCredentials: true });
      const users = response.data.filter((user: User) => user.role === 'user' && user.is_active);
      setAvailableUsers(users);
    } catch (error) {
      console.error('Failed to fetch users:', error);
      toast({
        title: 'Warning',
        description: 'Could not load users for subadmin assignment.',
        variant: 'destructive',
      });
    } finally {
      setLoadingUsers(false);
    }
  };

  const handleOpenSubadminModal = (categoryName: string, botName: string, currentSubadmins: string[]) => {
    setSelectedBotForSubadmin({ categoryName, botName, currentSubadmins: currentSubadmins || [] });
    setSubadminModalOpen(true);
    fetchUsers();
  };

  const handleAssignSubadmin = async (userId: string) => {
    if (!selectedBotForSubadmin) return;
    try {
      await axios.post(assignSubadmin, {
        domain: selectedBotForSubadmin.botName,
        user_id: userId,
      }, { withCredentials: true });

      setUnpublishedCategories((prev) =>
        prev.map((category) => {
          if (category.category === selectedBotForSubadmin.categoryName) {
            return {
              ...category,
              domains: category.domains.map((bot) => {
                if (bot.name === selectedBotForSubadmin.botName) {
                  return {
                    ...bot,
                    subadmins: [...(bot.subadmins || []), userId],
                  };
                }
                return bot;
              }),
            };
          }
          return category;
        })
      );

      setSelectedBotForSubadmin((prev) => prev ? {
        ...prev,
        currentSubadmins: [...prev.currentSubadmins, userId],
      } : null);

      toast({
        title: 'Subadmin Assigned',
        description: `${userId} has been assigned as subadmin`,
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleRemoveSubadmin = async (userId: string) => {
    if (!selectedBotForSubadmin) return;
    try {
      await axios.post(removeSubadmin, {
        domain: selectedBotForSubadmin.botName,
        user_id: userId,
      }, { withCredentials: true });

      setUnpublishedCategories((prev) =>
        prev.map((category) => {
          if (category.category === selectedBotForSubadmin.categoryName) {
            return {
              ...category,
              domains: category.domains.map((bot) => {
                if (bot.name === selectedBotForSubadmin.botName) {
                  return {
                    ...bot,
                    subadmins: (bot.subadmins || []).filter((id) => id !== userId),
                  };
                }
                return bot;
              }),
            };
          }
          return category;
        })
      );

      setSelectedBotForSubadmin((prev) => prev ? {
        ...prev,
        currentSubadmins: prev.currentSubadmins.filter((id) => id !== userId),
      } : null);

      toast({
        title: 'Subadmin Removed',
        description: `${userId} has been removed as subadmin`,
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const fetchPendingChanges = async (botName: string) => {
    try {
      setLoadingPendingChanges(botName);
      const response = await axios.get(getPendingChanges(botName), { withCredentials: true });
      setPendingChangesMap(prev => ({
        ...prev,
        [botName]: response.data,
      }));
    } catch (error) {
      console.error('Failed to fetch pending changes:', error);
      // Silently fail - pending changes may not exist for all domains
    } finally {
      setLoadingPendingChanges(null);
    }
  };

  const togglePendingChanges = (botName: string) => {
    if (expandedPendingChanges === botName) {
      setExpandedPendingChanges(null);
    } else {
      setExpandedPendingChanges(botName);
      // Always fetch fresh data when opening to avoid stale state
      fetchPendingChanges(botName);
    }
  };

  const handleDownloadAll = async (botName: string) => {
    try {
      setDownloadingAll(botName);

      // Use hidden form submission for true streaming download
      // This lets the browser handle the download natively without buffering
      const form = document.createElement('form');
      form.method = 'POST';
      form.action = downloadAllFiles;
      form.style.display = 'none';

      const domainInput = document.createElement('input');
      domainInput.type = 'hidden';
      domainInput.name = 'domain';
      domainInput.value = botName;
      form.appendChild(domainInput);

      document.body.appendChild(form);
      form.submit();
      document.body.removeChild(form);

      // Show toast after a short delay (download is streaming)
      setTimeout(() => {
        toast({
          title: 'Download Started',
          description: `Downloading all files from ${botName} as ZIP...`,
        });
        setDownloadingAll(null);
      }, 1000);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      setDownloadingAll(null);
    }
  };

  // Filter categories based on domain search query
  const filteredCategories = unpublishedCategories.map(category => {
    if (!domainSearchQuery.trim()) return category;
    const query = domainSearchQuery.toLowerCase();
    const matchingDomains = category.domains.filter(bot =>
      bot.name.toLowerCase().includes(query)
    );
    return { ...category, domains: matchingDomains };
  }).filter(category => category.domains.length > 0);

  const getFilteredFiles = (bot: MILBot) => {
    const query = fileSearchQueries[bot.name]?.toLowerCase() || '';
    if (!query) return bot.files;
    return bot.files.filter(file => file.filename.toLowerCase().includes(query));
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold">Unpublished Categories</h3>
            <p className="text-sm text-muted-foreground">
              Loading unpublished MIL bot categories...
            </p>
          </div>
        </div>
        <Card>
          <CardContent className="py-8 text-center">
            <p className="text-muted-foreground">Loading...</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ProcessingOverlay
        isVisible={Boolean(publishingBot)}
        title="Publishing MIL Bot"
        description={`Publishing ${publishingBot || 'MIL Bot'}... (${publishStatus})`}
      />
      <ConfirmDialog
        isOpen={confirmDialog.isOpen}
        onClose={() => setConfirmDialog({ ...confirmDialog, isOpen: false })}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant="danger"
      />

      {/* Subadmin Management Modal */}
      {subadminModalOpen && selectedBotForSubadmin && (
        <SubadminManager
          botName={selectedBotForSubadmin.botName}
          currentSubadmins={selectedBotForSubadmin.currentSubadmins}
          availableUsers={availableUsers}
          loadingUsers={loadingUsers}
          onAssignSubadmin={handleAssignSubadmin}
          onRemoveSubadmin={handleRemoveSubadmin}
          onClose={() => {
            setSubadminModalOpen(false);
            setSelectedBotForSubadmin(null);
          }}
          mode="modal"
        />
      )}

      {/* Hidden file input */}
      <input
        type="file"
        id="file-upload-input-unpublished"
        multiple
        accept=".pdf,.txt,.docx,.doc,.pptx,.ppt"
        onChange={handleFileSelect}
        className="hidden"
      />

      <div className="flex items-center justify-between mb-6">
        <div>
          <h3 className="text-xl font-semibold text-foreground dark:text-background">
            Unpublished Categories
          </h3>
          <p className="text-sm text-muted-foreground dark:text-background/90 mt-1">
            Review and publish draft MIL bot categories
          </p>
        </div>
        <Badge
          variant="secondary"
          className="px-3 py-1 dark:text-foreground/90 dark:border-border/60"
        >
          {filteredCategories.length} Categories
        </Badge>
      </div>

      <div className="relative mb-6">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search domains..."
          value={domainSearchQuery}
          onChange={(e) => setDomainSearchQuery(e.target.value)}
          className="pl-10"
        />
      </div>

      {unpublishedCategories.length === 0 ? (
        <Card className="border-dashed dark:border-dashed">
          <CardContent className="py-12 text-center">
            <div className="flex flex-col items-center gap-2">
              <Bot className="h-8 w-8 text-muted-foreground/50 dark:text-muted-foreground/60" />
              <p className="text-muted-foreground dark:text-muted-foreground/90 font-medium">
                No unpublished categories available
              </p>
              <p className="text-sm text-muted-foreground/75 dark:text-muted-foreground/80">
                Create new MIL bots to see them here
              </p>
            </div>
          </CardContent>
        </Card>
      ) : filteredCategories.length === 0 ? (
        <Card className="border-dashed dark:border-dashed">
          <CardContent className="py-12 text-center">
            <div className="flex flex-col items-center gap-2">
              <Search className="h-8 w-8 text-muted-foreground/50 dark:text-muted-foreground/60" />
              <p className="text-muted-foreground dark:text-muted-foreground/90 font-medium">
                No matching domains found
              </p>
              <p className="text-sm text-muted-foreground/75 dark:text-muted-foreground/80">
                Try adjusting your search query
              </p>
            </div>
          </CardContent>
        </Card>
      ) : (
        <Accordion type="single" collapsible className="space-y-6">
          {filteredCategories.map((category, categoryIndex) => (
            <AccordionItem key={categoryIndex} value={categoryIndex.toString()}>
              <Card className="border-l-4 border-l-army-olive dark:border-l-white shadow-sm dark:bg-card/50">
                <CardHeader className="w-full py-4">
                  <div className="flex items-center justify-between w-full">
                    <AccordionTrigger className="hover:no-underline flex-1">
                      <div className="text-left flex-1">
                        <CardTitle className="flex items-center gap-2 text-lg">
                          {category.category}
                        </CardTitle>
                        <CardDescription className="mt-1">
                          Unpublished MIL Bot Category
                        </CardDescription>
                      </div>
                    </AccordionTrigger>
                    <div className="flex items-center gap-3 ml-4">
                      <Badge variant="secondary" className="px-2 py-1">
                        {category.domains.length} MIL Bots
                      </Badge>
                      <Button
                        variant="destructive"
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteCategory(category.category);
                        }}
                        className="flex items-center gap-1 h-8"
                      >
                        <Trash2 className="h-3 w-3" />
                        Delete Category
                      </Button>
                    </div>
                  </div>
                </CardHeader>

                <AccordionContent>
                  <CardContent className="pt-0 px-6">
                    <div className="space-y-6">
                      {category.domains.map((bot, botIndex) => (
                        <div
                          key={botIndex}
                          className="bg-muted/20 dark:bg-muted/40 rounded-lg p-4 border border-border/50 dark:border-border/70"
                        >
                          <div className="flex items-start justify-between mb-4">
                            <div className="flex items-start gap-3">
                              <div className="mt-1">
                                <Bot className="h-5 w-5 text-orange-500 dark:text-orange-400" />
                              </div>
                              <div className="flex-1">
                                <h4 className="font-semibold text-base text-foreground dark:text-foreground/95">
                                  {bot.name}
                                </h4>
                                <p className="text-sm text-muted-foreground dark:text-muted-foreground/90 mt-1">
                                  {bot.description}
                                </p>
                                <div className="flex items-center gap-2 mt-2 flex-wrap">
                                  <Badge variant="outline">
                                    {bot.files.length} files
                                  </Badge>
                                  {bot.subadmins && bot.subadmins.length > 0 && (
                                    <Badge variant="secondary" className="flex items-center gap-1">
                                      <Users className="h-3 w-3" />
                                      {bot.subadmins.length} subadmin{bot.subadmins.length > 1 ? 's' : ''}
                                    </Badge>
                                  )}
                                  {bot.is_private && (
                                    <Badge variant="destructive" className="text-xs">
                                      Private
                                    </Badge>
                                  )}
                                  {/* Pending changes indicator
                                  {pendingChangesMap[bot.name] && (
                                    (pendingChangesMap[bot.name].pending_added_files.length > 0 ||
                                     pendingChangesMap[bot.name].pending_deleted_files.length > 0) && (
                                      <Badge variant="outline" className="flex items-center gap-1 border-amber-500 text-amber-600">
                                        <AlertCircle className="h-3 w-3" />
                                        Pending Changes
                                      </Badge>
                                    )
                                  )} */}
                                </div>
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleEditBot(category.category, bot.name)}
                                className="flex items-center gap-1 h-8"
                              >
                                <Pencil className="h-3 w-3" />
                                Edit
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleOpenSubadminModal(category.category, bot.name, bot.subadmins || [])}
                                className="flex items-center gap-1 h-8"
                              >
                                <Users className="h-3 w-3" />
                                Subadmins
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => togglePendingChanges(bot.name)}
                                className={`flex items-center gap-1 h-8 ${expandedPendingChanges === bot.name ? 'ring-2 ring-amber-500' : ''}`}
                              >
                                {loadingPendingChanges === bot.name ? (
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                ) : (
                                  <Eye className="h-3 w-3" />
                                )}
                                Changes
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleDownloadAll(bot.name)}
                                disabled={downloadingAll === bot.name || bot.files.length === 0}
                                className="flex items-center gap-1 h-8"
                                title={bot.files.length === 0 ? 'No files to download' : 'Download all files as ZIP'}
                              >
                                {downloadingAll === bot.name ? (
                                  <>
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                    Downloading...
                                  </>
                                ) : (
                                  <>
                                    <Download className="h-3 w-3" />
                                    Download All
                                  </>
                                )}
                              </Button>
                              <Button
                                variant="destructive"
                                size="sm"
                                onClick={() => handleDeleteBot(category.category, bot.name)}
                                className="flex items-center gap-1 h-8"
                              >
                                <Trash2 className="h-3 w-3" />
                                Delete
                              </Button>
                              <Button
                                onClick={() => handlePublishBot(category.category, bot.name)}
                                size="sm"
                                disabled={publishingBot === bot.name}
                                className="flex items-center gap-1 h-8"
                              >
                                {publishingBot === bot.name ? (
                                  <>
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                    Publishing...
                                  </>
                                ) : (
                                  <>
                                    <Send className="h-3 w-3" />
                                    Publish
                                  </>
                                )}
                              </Button>
                            </div>
                          </div>

                          {/* Pending Changes Section */}
                          {expandedPendingChanges === bot.name && (
                            <div className="border-t border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 pt-4 mt-4 rounded-b-lg p-4">
                              <h5 className="text-sm font-semibold text-amber-800 dark:text-amber-200 mb-3 flex items-center gap-2">
                                <AlertCircle className="h-4 w-4" />
                                Pending Changes
                              </h5>

                              {loadingPendingChanges === bot.name ? (
                                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                  Loading pending changes...
                                </div>
                              ) : pendingChangesMap[bot.name] ? (
                                <div className="space-y-4">
                                  {/* Last Published Date */}
                                  {pendingChangesMap[bot.name].last_published_at && (
                                    <div className="text-xs text-muted-foreground bg-muted/50 p-2 rounded">
                                      <span className="font-medium">Last Published:</span>{' '}
                                      {formatTimestamp(pendingChangesMap[bot.name].last_published_at)}
                                    </div>
                                  )}

                                  {/* Files to be Added */}
                                  <div>
                                    <h6 className="text-xs font-medium text-green-700 dark:text-green-400 mb-2 flex items-center gap-1">
                                      <PlusCircle className="h-3 w-3" />
                                      Files to Add ({pendingChangesMap[bot.name].pending_added_files.length})
                                    </h6>
                                    {pendingChangesMap[bot.name].pending_added_files.length === 0 ? (
                                      <p className="text-xs text-muted-foreground italic">No files pending addition</p>
                                    ) : (
                                      <div className="space-y-1 max-h-40 overflow-y-auto custom-scrollbar">
                                        {pendingChangesMap[bot.name].pending_added_files.map((item, idx) => (
                                          <div key={idx} className="flex items-center justify-between text-sm bg-green-100 dark:bg-green-900/30 p-2 rounded">
                                            <div className="flex items-center gap-2 min-w-0">
                                              <PlusCircle className="h-3 w-3 text-green-600 flex-shrink-0" />
                                              <span className="truncate">{getFilename(item)}</span>
                                            </div>
                                            {getAddedAt(item) && (
                                              <span className="text-xs text-muted-foreground ml-2 flex-shrink-0">
                                                {formatTimestamp(getAddedAt(item))}
                                              </span>
                                            )}
                                          </div>
                                        ))}
                                      </div>
                                    )}
                                  </div>

                                  {/* Files to be Deleted */}
                                  <div>
                                    <h6 className="text-xs font-medium text-red-700 dark:text-red-400 mb-2 flex items-center gap-1">
                                      <MinusCircle className="h-3 w-3" />
                                      Files to Remove ({pendingChangesMap[bot.name].pending_deleted_files.length})
                                    </h6>
                                    {pendingChangesMap[bot.name].pending_deleted_files.length === 0 ? (
                                      <p className="text-xs text-muted-foreground italic">No files pending removal</p>
                                    ) : (
                                      <div className="space-y-1 max-h-40 overflow-y-auto custom-scrollbar">
                                        {pendingChangesMap[bot.name].pending_deleted_files.map((item, idx) => (
                                          <div key={idx} className="flex items-center justify-between text-sm bg-red-100 dark:bg-red-900/30 p-2 rounded">
                                            <div className="flex items-center gap-2 min-w-0">
                                              <MinusCircle className="h-3 w-3 text-red-600 flex-shrink-0" />
                                              <span className="truncate">{getFilename(item)}</span>
                                            </div>
                                            {getDeletedAt(item) && (
                                              <span className="text-xs text-muted-foreground ml-2 flex-shrink-0">
                                                {formatTimestamp(getDeletedAt(item))}
                                              </span>
                                            )}
                                          </div>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                </div>
                              ) : (
                                <p className="text-sm text-muted-foreground">No pending changes data available</p>
                              )}
                            </div>
                          )}

                          <div className="border-t border-border/30 dark:border-border/50 pt-4">
                            <div className="flex items-center justify-between mb-3">
                              <h5 className="text-sm font-medium text-foreground dark:text-foreground">
                                Uploaded Files
                              </h5>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleAddFile(category.category, bot.name)}
                                disabled={uploadingBot === bot.name}
                                className="flex items-center gap-1 h-8"
                              >
                                {uploadingBot === bot.name ? (
                                  <>
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                    Uploading...
                                  </>
                                ) : (
                                  <>
                                    <Plus className="h-3 w-3" />
                                    Add File
                                  </>
                                )}
                              </Button>
                            </div>
                            <div className="grid gap-2 max-h-60 overflow-y-auto pr-2">
                              {/* File Search Input */}
                              <div className="sticky top-0 bg-background z-10 pb-2">
                                <div className="relative">
                                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3 w-3 text-muted-foreground" />
                                  <Input
                                    placeholder="Search files..."
                                    value={fileSearchQueries[bot.name] || ''}
                                    onChange={(e) => setFileSearchQueries(prev => ({ ...prev, [bot.name]: e.target.value }))}
                                    className="pl-8 h-8 text-xs"
                                  />
                                </div>
                              </div>

                              {getFilteredFiles(bot).length === 0 ? (
                                <div className="text-center py-4 text-muted-foreground text-sm border border-dashed rounded-lg">
                                  No files found
                                </div>
                              ) : (
                                getFilteredFiles(bot).map((file, fileIndex) => (
                                  <div
                                    key={fileIndex}
                                    className="flex items-center justify-between p-3 bg-background dark:bg-background/80 rounded-lg border border-border/50 dark:border-border/60 hover:border-border dark:hover:border-border/80 transition-colors"
                                  >
                                    <div className="flex items-center gap-3">
                                      <FileText className="h-4 w-4 text-muted-foreground dark:text-muted-foreground/90 flex-shrink-0" />
                                      <div className="min-w-0 flex-1">
                                        <p className="text-sm font-medium text-foreground dark:text-foreground/95 truncate">
                                          {file.filename}
                                        </p>
                                      </div>
                                    </div>
                                    <div className="flex items-center gap-1 flex-shrink-0">
                                      <Button
                                        variant="ghost"
                                        size="sm"
                                        className="h-8 w-8 p-0 hover:bg-muted dark:hover:bg-muted/80"
                                        onClick={() => handleDownloadFile(bot.name, file.filename)}
                                      >
                                        <Download className="h-3 w-3" />
                                      </Button>
                                      <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() =>
                                          handleDeleteFile(category.category, bot.name, file.filename)
                                        }
                                        className="h-8 w-8 p-0 text-destructive hover:text-destructive hover:bg-destructive/10 dark:hover:bg-destructive/20"
                                      >
                                        <Trash2 className="h-3 w-3" />
                                      </Button>
                                    </div>
                                  </div>
                                ))
                              )}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </AccordionContent>
              </Card>
            </AccordionItem>
          ))}
        </Accordion>
      )}
    </div>
  );
};

export default UnpublishedCategories;