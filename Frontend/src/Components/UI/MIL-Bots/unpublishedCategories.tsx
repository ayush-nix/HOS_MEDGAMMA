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
import { Bot, FileText, Plus, Trash2, Download, Send, Loader2, Users, Pencil } from 'lucide-react';
import axios, { AxiosError } from 'axios';
import {
  getUnpublishedCategories,
  deleteDomain,
  deleteMILBotFile,
  publishMILBot,
  deleteCategory,
  addFileToMILBot,
  assignSubadmin,
  removeSubadmin,
  getAllUsers,
} from '@/lib/constants';
import { useRouter } from 'next/navigation';
import { sessionLoggedOut } from '@/lib/utils';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import SubadminManager, { User } from './SubadminManager';

interface FileInfo {
  filename: string;
}

interface MILBot {
  name: string;
  description: string;
  files: FileInfo[];
  subadmins?: string[];
}

interface UnpublishedCategory {
  category: string;
  domains: MILBot[];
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
    onConfirm: () => {},
  });

  // Subadmin management state
  const [subadminModalOpen, setSubadminModalOpen] = useState(false);
  const [selectedBotForSubadmin, setSelectedBotForSubadmin] = useState<{ categoryName: string; botName: string; currentSubadmins: string[] } | null>(null);
  const [availableUsers, setAvailableUsers] = useState<User[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);

  const handlePublishBot = async (categoryName: string, botName: string) => {
    try {
      setPublishingBot(botName);
      const formData = new FormData();
      formData.append('domain', botName);
      await axios.post(publishMILBot, formData, { withCredentials: true });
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
      sessionLoggedOut(error, toast, router);
    } finally {
      setPublishingBot(null);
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
    } catch (error) {
      sessionLoggedOut(error, toast, router);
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
    } catch (error) {
      sessionLoggedOut(error, toast, router);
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
      sessionLoggedOut(error, toast, router);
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
        description={`Publishing ${publishingBot || 'MIL Bot'}...`}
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
        accept=".pdf,.txt"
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
          {unpublishedCategories.length} Categories
        </Badge>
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
      ) : (
        <Accordion type="single" collapsible className="space-y-6">
          {unpublishedCategories.map((category, categoryIndex) => (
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
                            <div className="grid gap-2 max-h-40 overflow-y-auto">
                              {bot.files.map((file, fileIndex) => (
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
                              ))}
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
