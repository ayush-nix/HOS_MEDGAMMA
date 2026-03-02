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
import { Bot, FileText, Trash2, Download, Loader2, Users, Pencil, ArrowLeft, AlertCircle, PlusCircle, MinusCircle, Search } from 'lucide-react';
import {
  getPublishedCategories,
  deleteCategory,
  deleteDomain,
  deleteFileFromPublishedMILBot,
  addFileToPublishedMILBot,
  assignSubadmin,
  removeSubadmin,
  getAllUsers,
  unpublishMILBot,
  getPendingChanges,
  downloadAllFiles,
  getMILBotDetails,
  setDomainPrivacy,
} from '@/lib/constants';
import axios, { AxiosError } from 'axios';
import { useRouter } from 'next/navigation';
import { sessionLoggedOut } from '@/lib/utils';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import SubadminManager, { User } from './SubadminManager';
import WhitelistManager from './WhitelistManager';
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

interface PublishedCategory {
  category: string;
  domains: MILBot[];
}

interface PendingChanges {
  domain: string;
  pending_added_files: string[];
  pending_deleted_files: string[];
  last_published_files: string[];
}

interface PublishedCategoriesProps {
  handleDownloadFile: (botName: string, filename: string) => void;
}

const PublishedCategories: React.FC<PublishedCategoriesProps> = ({ handleDownloadFile }) => {
  const { toast } = useToast();
  const router = useRouter();
  const [publishedCategories, setPublishedCategories] = useState<PublishedCategory[]>([]);
  const [loading, setLoading] = useState(true);

  const [unpublishingBot, setUnpublishingBot] = useState<string | null>(null);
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

  // Whitelist management state
  const [whitelistModalOpen, setWhitelistModalOpen] = useState(false);
  const [selectedBotForWhitelist, setSelectedBotForWhitelist] = useState<{
    categoryName: string;
    botName: string;
  } | null>(null);

  // Search state
  const [domainSearchQuery, setDomainSearchQuery] = useState('');
  const [fileSearchQueries, setFileSearchQueries] = useState<Record<string, string>>({});

  useEffect(() => {
    const fetchPublishedCategories = async () => {
      try {
        const response = await axios.get(getPublishedCategories, { withCredentials: true });
        setPublishedCategories(response.data);
        setLoading(false);
      } catch (error: unknown) {
        if (error instanceof AxiosError && error.response?.status === 401) {
          sessionLoggedOut(error, toast, router);
        } else {
          console.error('Failed to fetch published categories', error);
          toast({
            title: 'Error',
            description: 'Failed to fetch published categories',
            variant: 'destructive',
          });
        }
        setLoading(false);
      }
    };
    fetchPublishedCategories();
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

  const handleOpenWhitelistModal = (categoryName: string, botName: string) => {
    setSelectedBotForWhitelist({ categoryName, botName });
    setWhitelistModalOpen(true);
    fetchUsers();
  };

  const handleWhitelistSaved = (isPrivate: boolean) => {
    if (!selectedBotForWhitelist) return;

    setPublishedCategories((prev) =>
      prev.map((category) => {
        if (category.category === selectedBotForWhitelist.categoryName) {
          return {
            ...category,
            domains: category.domains.map((bot) =>
              bot.name === selectedBotForWhitelist.botName
                ? { ...bot, is_private: isPrivate }
                : bot
            ),
          };
        }
        return category;
      })
    );
  };

  const handleAssignSubadmin = async (userId: string) => {
    if (!selectedBotForSubadmin) return;
    try {
      await axios.post(assignSubadmin, {
        domain: selectedBotForSubadmin.botName,
        user_id: userId,
      }, { withCredentials: true });

      // Update local state
      setPublishedCategories((prev) =>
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

      // Update local state
      setPublishedCategories((prev) =>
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

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h3 className="text-xl font-semibold text-foreground dark:text-foreground">
              Published Categories
            </h3>
            <p className="text-sm text-muted-foreground dark:text-muted-foreground/90 mt-1">
              Loading published MIL bot categories...
            </p>
          </div>
        </div>
        <Card>
          <CardContent className="py-8 text-center">
            <p className="text-muted-foreground dark:text-muted-foreground/90">Loading...</p>
          </CardContent>
        </Card>
      </div>
    );
  }



  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const allowedExtensions = ['pdf', 'txt', 'docx', 'doc', 'pptx', 'ppt'];
    const allowedFiles = files.filter((file) => allowedExtensions.includes(file.name.split('.').pop()?.toLowerCase() || ''));
    if (allowedFiles.length !== files.length) {
      toast({
        title: "Invalid File Type",
        description: `Only ${allowedExtensions.join(', ')} files are allowed.`,
        variant: "destructive",
      });
    }
    if (files.length > 0 && currentBot) {
      handleFileUpload(files, currentBot.categoryName, currentBot.botName);
    }
  };

  const handleFileUpload = async (files: File[], categoryName: string, botName: string) => {
    try {
      const formData = new FormData();
      formData.append('domain', botName);
      files.forEach((file) => {
        formData.append('files', file);
      });

      await axios.post(addFileToPublishedMILBot, formData, { withCredentials: true });

      const newFiles: FileInfo[] = files.map((file) => ({ filename: file.name }));

      setPublishedCategories((prev) =>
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
      const fileInput = document.getElementById('file-upload-input-published') as HTMLInputElement;
      if (fileInput) {
        fileInput.value = '';
      }
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    }
  };



  const executeDeleteFile = async (categoryName: string, botName: string, filename: string) => {
    try {
      const formData = new FormData();
      formData.append('filename', filename);
      formData.append('domain', botName);
      await axios.post(deleteFileFromPublishedMILBot, formData, { withCredentials: true });

      setPublishedCategories((prev) =>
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
      await axios.post(deleteDomain, formData, { withCredentials: true });

      setPublishedCategories((prev) =>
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
        description: 'The published MIL bot has been permanently deleted',
      });
    } catch (error: unknown) {
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        toast({
          title: 'Error',
          description: 'Failed to delete MIL bot',
          variant: 'destructive',
        });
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

      setPublishedCategories((prev) =>
        prev.filter((category) => category.category !== categoryName)
      );

      toast({
        title: 'Category Deleted',
        description: 'The published category and all its MIL bots have been permanently deleted',
      });
    } catch (error: unknown) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleEditBot = (categoryName: string, botName: string) => {
    router.push(
      `/sop-admin?view=create&mode=edit&domain=${encodeURIComponent(botName)}&category=${encodeURIComponent(categoryName)}&source=published`
    );
  };

  const handleUnpublishBot = async (categoryName: string, botName: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Unpublish MIL Bot',
      description: `Are you sure you want to unpublish "${botName}"? It will be moved back to unpublished status and will no longer be available to users.`,
      onConfirm: () => executeUnpublishBot(categoryName, botName),
    });
  };

  const executeUnpublishBot = async (categoryName: string, botName: string) => {
    try {
      setUnpublishingBot(botName);
      const formData = new FormData();
      formData.append('domain', botName);
      await axios.post(unpublishMILBot, formData, { withCredentials: true });

      toast({
        title: 'MIL Bot Unpublished',
        description: `${botName} has been successfully unpublished and moved back to draft status`,
      });

      setPublishedCategories((prev) =>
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
      if (axios.isAxiosError(error) && error.response?.status === 423) {
        toast({ title: 'Publishing In Progress', description: 'This domain is currently being published. Please wait for the publish to complete.', variant: 'destructive' });
      } else if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        toast({
          title: 'Error',
          description: 'Failed to unpublish MIL bot',
          variant: 'destructive',
        });
      }
    } finally {
      setUnpublishingBot(null);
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
    } finally {
      setLoadingPendingChanges(null);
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
  const filteredCategories = publishedCategories.map(category => {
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

  return (
    <div className="space-y-6">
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

      {/* Whitelist Management Modal */}
      {whitelistModalOpen && selectedBotForWhitelist && (
        <WhitelistManager
          botName={selectedBotForWhitelist.botName}
          isPrivateInitial={
            publishedCategories
              .find((c) => c.category === selectedBotForWhitelist.categoryName)
              ?.domains.find((b) => b.name === selectedBotForWhitelist.botName)?.is_private ?? false
          }
          availableUsers={availableUsers}
          loadingUsers={loadingUsers}
          onSaved={(isPrivate) => {
            handleWhitelistSaved(isPrivate);
          }}
          onClose={() => {
            setWhitelistModalOpen(false);
            setSelectedBotForWhitelist(null);
          }}
        />
      )}

      {/* Hidden file input */}
      <input
        type="file"
        id="file-upload-input-published"
        multiple
        accept=".pdf,.txt,.docx,.doc,.pptx,.ppt"
        onChange={handleFileSelect}
        className="hidden"
      />

      <div className="flex items-center justify-between mb-6">
        <div>
          <h3 className="text-xl font-semibold text-foreground dark:text-background">
            Published Categories
          </h3>
          <p className="text-sm text-muted-foreground dark:text-background/90 mt-1">
            Manage published MIL bot categories and their files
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

      {publishedCategories.length === 0 ? (
        <Card className="border-dashed dark:border-dashed">
          <CardContent className="py-12 text-center">
            <div className="flex flex-col items-center gap-2">
              <Bot className="h-8 w-8 text-muted-foreground/50 dark:text-muted-foreground/60" />
              <p className="text-muted-foreground dark:text-muted-foreground/90 font-medium">
                No published categories available
              </p>
              <p className="text-sm text-muted-foreground/75 dark:text-muted-foreground/80">
                Publish some MIL bots to see them here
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
              <Card className="border-l-4 border-l-green-500 dark:border-l-green-400 shadow-sm dark:bg-card/50">
                <CardHeader className="w-full py-4">
                  <div className="flex items-center justify-between w-full">
                    <AccordionTrigger className="hover:no-underline flex-1">
                      <div className="text-left flex-1">
                        <CardTitle className="flex items-center gap-2 text-lg">
                          {category.category}
                          <Badge variant="default" className="text-xs">
                            Published
                          </Badge>
                        </CardTitle>
                        <CardDescription className="mt-1">
                          Published MIL Bot Category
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
                                <Bot className="h-5 w-5 text-green-500 dark:text-green-400" />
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
                                onClick={() => handleOpenWhitelistModal(category.category, bot.name)}
                                className="flex items-center gap-1 h-8"
                              >
                                <Users className="h-3 w-3" />
                                Users
                              </Button>

                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleUnpublishBot(category.category, bot.name)}
                                disabled={unpublishingBot === bot.name}
                                className="flex items-center gap-1 h-8"
                              >
                                {unpublishingBot === bot.name ? (
                                  <>
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                    Unpublishing...
                                  </>
                                ) : (
                                  <>
                                    <ArrowLeft className="h-3 w-3" />
                                    Unpublish
                                  </>
                                )}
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
                            </div>
                          </div>

                          {/* Pending Changes Section */}
                          {expandedPendingChanges === bot.name && (
                            <div className="border-t border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 pt-4 mt-4 rounded-b-lg p-4">
                              <h5 className="text-sm font-semibold text-amber-800 dark:text-amber-200 mb-3 flex items-center gap-2">
                                <AlertCircle className="h-4 w-4" />
                                Pending Changes (Not Yet Published)
                              </h5>

                              {loadingPendingChanges === bot.name ? (
                                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                  Loading pending changes...
                                </div>
                              ) : pendingChangesMap[bot.name] ? (
                                <div className="space-y-4">
                                  {pendingChangesMap[bot.name].pending_added_files.length === 0 &&
                                    pendingChangesMap[bot.name].pending_deleted_files.length === 0 ? (
                                    <p className="text-sm text-green-600">✓ No pending changes. All files are up to date.</p>
                                  ) : (
                                    <>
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
                                            {pendingChangesMap[bot.name].pending_added_files.map((filename, idx) => (
                                              <div key={idx} className="flex items-center gap-2 text-sm bg-green-100 dark:bg-green-900/30 p-2 rounded">
                                                <PlusCircle className="h-3 w-3 text-green-600" />
                                                <span className="truncate">{filename}</span>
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
                                            {pendingChangesMap[bot.name].pending_deleted_files.map((filename, idx) => (
                                              <div key={idx} className="flex items-center gap-2 text-sm bg-red-100 dark:bg-red-900/30 p-2 rounded">
                                                <MinusCircle className="h-3 w-3 text-red-600" />
                                                <span className="truncate">{filename}</span>
                                              </div>
                                            ))}
                                          </div>
                                        )}
                                      </div>
                                    </>
                                  )}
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

export default PublishedCategories;