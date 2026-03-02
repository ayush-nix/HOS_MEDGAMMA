import React, { useState, useEffect, useMemo } from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import { Input } from "@/Components/UI/Input";
import { Label } from "@/Components/UI/Label";
import { Textarea } from "@/Components/UI/TextArea";
import { Badge } from "@/Components/UI/Badge";
import Autocomplete from "@/Components/UI/Autocomplete";
import { useToast } from "@/Hooks/useToast";
import { Upload, FileText, X, Save, UserPlus, Search, Loader2 } from "lucide-react";
import axios, { AxiosError } from "axios";
import {
  createMILBot,
  updateMILBot,
  getMILBotDetails,
  getPublishedCategories,
  getUnpublishedCategories,
  assignSubadmin,
  getAllUsers,
  setDomainPrivacy,
} from "@/lib/constants";
import { useRouter } from "next/navigation";
import { sessionLoggedOut } from "@/lib/utils";

interface UploadedFile {
  id: string;
  name: string;
  size: number;
  uploadDate: Date;
  file: File;
}

interface User {
  id: string;
  role: string;
  is_active: boolean;
}

interface MILBotCreatorProps {
  editDomainName?: string;
  source?: "published" | "unpublished";
  onCancel?: () => void;
  onSaved?: () => void;
}

const MILBotCreator: React.FC<MILBotCreatorProps> = ({
  editDomainName,
  onCancel,
  onSaved,
}) => {
  const { toast } = useToast();
  const router = useRouter();
  const [categoryName, setCategoryName] = useState("");
  const [milBotName, setMILBotName] = useState("");
  const [originalBotName, setOriginalBotName] = useState<string>("");
  const [description, setDescription] = useState("");
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [categoryOptions, setCategoryOptions] = useState<string[]>([]);
  const [loadingCategories, setLoadingCategories] = useState(true);
  const [customPrompt, setCustomPrompt] = useState("");
  const [availableUsers, setAvailableUsers] = useState<User[]>([]);
  const [selectedSubadmins, setSelectedSubadmins] = useState<string[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [userSearchQuery, setUserSearchQuery] = useState("");
  const [welcomePrompt, setWelcomePrompt] = useState("");
  const [isEditing, setIsEditing] = useState(false);
  const [loadingBotData, setLoadingBotData] = useState(false);
  const [isPrivate, setIsPrivate] = useState(false);
  const [whitelistedUsers, setWhitelistedUsers] = useState<string[]>([]);
  const [whitelistSearchQuery, setWhitelistSearchQuery] = useState("");
  const [initialIsPrivate, setInitialIsPrivate] = useState(false);
  const [initialWhitelistedUsers, setInitialWhitelistedUsers] = useState<string[]>([]);
  const [isSaving, setIsSaving] = useState(false);

  // Filter users based on search query
  const filteredUsers = useMemo(() => {
    if (!userSearchQuery.trim()) {
      return availableUsers;
    }
    const query = userSearchQuery.toLowerCase();
    return availableUsers.filter((user) =>
      user.id.toLowerCase().includes(query)
    );
  }, [availableUsers, userSearchQuery]);

  const filteredWhitelistUsers = useMemo(() => {
    if (!whitelistSearchQuery.trim()) {
      return availableUsers;
    }
    const query = whitelistSearchQuery.toLowerCase();
    return availableUsers.filter((user) =>
      user.id.toLowerCase().includes(query)
    );
  }, [availableUsers, whitelistSearchQuery]);

  const privacySettingsChanged = useMemo(() => {
    if (isPrivate !== initialIsPrivate) return true;
    const a = [...whitelistedUsers].sort();
    const b = [...initialWhitelistedUsers].sort();
    if (a.length !== b.length) return true;
    return a.some((id, i) => id !== b[i]);
  }, [isPrivate, initialIsPrivate, whitelistedUsers, initialWhitelistedUsers]);

  useEffect(() => {
    const fetchCategories = async () => {
      try {
        setLoadingCategories(true);
        const [publishedResponse, unpublishedResponse] = await Promise.all([
          axios.get(getPublishedCategories, { withCredentials: true }),
          axios.get(getUnpublishedCategories, { withCredentials: true }),
        ]);

        const publishedCategories = publishedResponse.data.map(
          (cat: { category: string }) => cat.category
        );
        const unpublishedCategories = unpublishedResponse.data.map(
          (cat: { category: string }) => cat.category
        );

        // Combine and deduplicate categories
        const allCategories = [
          ...new Set([...publishedCategories, ...unpublishedCategories]),
        ];
        setCategoryOptions(allCategories.sort());
      } catch (error) {
        console.error("Failed to fetch categories:", error);
        toast({
          title: "Warning",
          description:
            "Could not load existing categories. You can still create new ones.",
          variant: "destructive",
        });
      } finally {
        setLoadingCategories(false);
      }
    };

    const fetchUsers = async () => {
      try {
        setLoadingUsers(true);
        const response = await axios.get(getAllUsers, {
          withCredentials: true,
        });
        // Filter out admins, only show regular users
        const users = response.data.filter(
          (user: User) => user.role === "user" && user.is_active
        );
        setAvailableUsers(users);
      } catch (error) {
        console.error("Failed to fetch users:", error);
        toast({
          title: "Warning",
          description: "Could not load users for subadmin assignment.",
          variant: "destructive",
        });
      } finally {
        setLoadingUsers(false);
      }
    };

    fetchCategories();
    fetchUsers();
  }, [toast]);

  useEffect(() => {
    const fetchBotData = async (domainName: string) => {
      try {
        setLoadingBotData(true);
        const resp = await axios.get(getMILBotDetails(domainName), {
          withCredentials: true,
        });
        const data = resp.data;

        setIsEditing(true);
        setOriginalBotName(data?.name || domainName);
        setMILBotName(data?.name || domainName);
        setDescription(data?.description || "");
        setCategoryName(data?.category?.name || "");
        setCustomPrompt(data?.custom_prompt || "");
        setWelcomePrompt(data?.welcome_prompt || "");
        const privateVal = data?.is_private ?? false;
        const whitelist = data?.whitelisted_users ?? [];
        setIsPrivate(privateVal);
        setWhitelistedUsers(whitelist);
        setInitialIsPrivate(privateVal);
        setInitialWhitelistedUsers(whitelist);
      } catch (error: unknown) {
        if (error instanceof AxiosError && error.response?.status === 401) {
          sessionLoggedOut(error, toast, router);
        } else {
          toast({
            title: "Error",
            description: "Failed to load bot data for editing.",
            variant: "destructive",
          });
        }
      } finally {
        setLoadingBotData(false);
      }
    };

    if (editDomainName) {
      fetchBotData(editDomainName);
    } else {
      setIsEditing(false);
      setOriginalBotName("");
      setIsPrivate(false);
      setWhitelistedUsers([]);
      setWhitelistSearchQuery("");
      setInitialIsPrivate(false);
      setInitialWhitelistedUsers([]);
    }
  }, [editDomainName, router, toast]);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const newFiles: UploadedFile[] = files.map((file) => ({
      id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
      name: file.name,
      size: file.size,
      uploadDate: new Date(),
      file: file,
    }));

    setUploadedFiles((prev) => [...prev, ...newFiles]);
    toast({
      title: "Files uploaded",
      description: `${files.length} file(s) added successfully`,
    });
  };

  const removeFile = (fileId: string) => {
    setUploadedFiles((prev) => prev.filter((f) => f.id !== fileId));
    toast({
      title: "File removed",
      description: "File has been removed from the list",
    });
  };

  const handleSave = async () => {
    if (!categoryName || !milBotName || !description || !welcomePrompt) {
      toast({
        title: "Validation Error",
        description: "Please fill in all required fields",
        variant: "destructive",
      });
      return;
    }
    try {
      setIsSaving(true);
      if (isEditing) {
        const payload = {
          name: originalBotName || editDomainName || milBotName,
          new_name:
            originalBotName && milBotName !== originalBotName ? milBotName : null,
          description,
          category: categoryName,
          custom_prompt: customPrompt,
          welcome_prompt: welcomePrompt,
        };

        const response = await axios.put(updateMILBot, payload, {
          withCredentials: true,
          headers: { "Content-Type": "application/json" },
        });

        const domainName = payload.new_name || payload.name;
        if (privacySettingsChanged) {
          await axios.post(
            setDomainPrivacy,
            {
              domain: domainName,
              is_private: isPrivate,
              whitelisted_users: whitelistedUsers,
            },
            { withCredentials: true }
          );
        }

        const domainUnchanged = (response.data as { unchanged?: boolean })?.unchanged;
        if (domainUnchanged) {
          toast({
            title: "No changes",
            description: "Domain details were already up to date.",
          });
        } else {
          toast({
            title: "MIL Bot Updated",
            description: `${milBotName} has been updated successfully`,
          });
        }
      } else {
        const formData = new FormData();
        formData.append("category", categoryName);
        formData.append("name", milBotName);
        formData.append("description", description);
        formData.append("custom_prompt", customPrompt);
        formData.append("welcome_prompt", welcomePrompt);
        uploadedFiles.forEach((uploadedFile) => {
          formData.append("files", uploadedFile.file);
        });
        const response = await axios.post(createMILBot, formData, {
          withCredentials: true,
        });

        if (isPrivate) {
          await axios.post(
            setDomainPrivacy,
            {
              domain: milBotName,
              is_private: true,
              whitelisted_users: whitelistedUsers,
            },
            { withCredentials: true }
          );
        }

        console.log(response.data);
      }

      // Assign subadmins if any selected (create flow only)
      if (!isEditing && selectedSubadmins.length > 0) {
        try {
          await Promise.all(
            selectedSubadmins.map((userId) =>
              axios.post(
                assignSubadmin,
                { domain: milBotName, user_id: userId },
                { withCredentials: true }
              )
            )
          );
          toast({
            title: "Subadmins Assigned",
            description: `${selectedSubadmins.length} subadmin(s) assigned to ${milBotName}`,
          });
        } catch (subadminError) {
          console.error("Failed to assign subadmins:", subadminError);
          toast({
            title: "Warning",
            description:
              "MIL Bot created but some subadmins could not be assigned",
            variant: "destructive",
          });
        }
      }

      if (!isEditing) {
        toast({
          title: "MIL Bot Created",
          description: `${milBotName} has been created and added to unpublished list`,
        });
      }

      if (isEditing) {
        onSaved?.();
      } else {
        // Reset form
        setCategoryName("");
        setMILBotName("");
        setDescription("");
        setUploadedFiles([]);
        setSelectedSubadmins([]);
        setUserSearchQuery("");
        setCustomPrompt("");
        setWelcomePrompt("");
        setIsPrivate(false);
        setWhitelistedUsers([]);
        setWhitelistSearchQuery("");
      }
    } catch (error: unknown) {
      if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        const apiDetail =
          error instanceof AxiosError
            ? (error.response?.data as { detail?: unknown } | undefined)?.detail
            : undefined;

        const apiDetailStr = typeof apiDetail === "string" ? apiDetail : undefined;
        const isDuplicateName =
          error instanceof AxiosError &&
          error.response?.status === 400 &&
          !!apiDetailStr &&
          apiDetailStr.toLowerCase().includes("already exists");

        toast({
          title: isEditing ? "Failed to update MIL Bot" : "Failed to create MIL Bot",
          description:
            (isDuplicateName
              ? "MIL Bot with this name already exists."
              : apiDetailStr) ||
            (error instanceof Error ? error.message : "An unknown error occurred"),
          variant: "destructive",
        });
      }
    } finally {
      setIsSaving(false);
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  };

  const toggleSubadmin = (userId: string) => {
    if (selectedSubadmins.includes(userId)) {
      setSelectedSubadmins(selectedSubadmins.filter((id) => id !== userId));
    } else {
      setSelectedSubadmins([...selectedSubadmins, userId]);
    }
  };

  const toggleWhitelistUser = (userId: string) => {
    if (whitelistedUsers.includes(userId)) {
      setWhitelistedUsers(whitelistedUsers.filter((id) => id !== userId));
    } else {
      setWhitelistedUsers([...whitelistedUsers, userId]);
    }
  };

  return (
    <div className="h-max flex flex-col space-y-4">
      <Card className="flex-shrink-0">
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">
            {isEditing ? "Edit MIL Bot" : "Create New MIL Bot"}
          </CardTitle>
          <CardDescription className="text-sm">
            {isEditing
              ? "Update the details of the MIL bot"
              : "Fill in the details to create a new MIL bot for a category"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="categoryName" className="text-sm">
                Category Name * (Select existing or type new)
              </Label>
              <Autocomplete
                id="categoryName"
                options={categoryOptions}
                value={categoryName}
                onChange={setCategoryName}
                placeholder={
                  loadingCategories
                    ? "Loading categories..."
                    : "e.g., Military Operations"
                }
                disabled={loadingCategories}
                className="h-9"
              />
              {categoryOptions.length > 0 && (
                <p className="text-xs text-muted-foreground">
                  {categoryOptions.length} existing categories available
                </p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="milBotName" className="text-sm">
                MIL Bot Name *
              </Label>
              <Input
                id="milBotName"
                placeholder="e.g., Operations Assistant"
                value={milBotName}
                onChange={(e) => setMILBotName(e.target.value)}
                className="h-9"
                disabled={loadingBotData}
              />
            </div>
          </div>

          <div className="space-y-3 pt-3 border-t">
            <div className="flex items-center space-x-2">
              <input
                type="checkbox"
                id="isPrivate"
                checked={isPrivate}
                onChange={(e) => {
                  setIsPrivate(e.target.checked);
                  if (!e.target.checked) {
                    setWhitelistedUsers([]);
                    setWhitelistSearchQuery("");
                  }
                }}
                className="rounded border-gray-300 text-primary focus:ring-primary h-4 w-4"
                disabled={loadingBotData}
              />
              <Label htmlFor="isPrivate" className="text-sm font-medium cursor-pointer">
                Make this bot Private
              </Label>
            </div>

            <p className="text-xs text-muted-foreground">
              Private bots are only visible to you (admin), assigned subadmins,
              and whitelisted users below.
            </p>

            {isPrivate && (
              <div className="space-y-2 pl-6 border-l-2 border-primary/20">
                <Label htmlFor="whitelist" className="text-sm flex items-center gap-2">
                  <UserPlus className="h-4 w-4" />
                  Whitelist Users
                  {whitelistedUsers.length > 0 && (
                    <Badge variant="secondary" className="text-xs">
                      {whitelistedUsers.length} selected
                    </Badge>
                  )}
                </Label>

                {loadingUsers ? (
                  <div className="flex items-center justify-center py-4 border rounded-lg">
                    <Loader2 className="h-4 w-4 animate-spin text-muted-foreground mr-2" />
                    <span className="text-sm text-muted-foreground">
                      Loading users...
                    </span>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <div className="relative">
                      <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                      <Input
                        placeholder="Search users to whitelist..."
                        value={whitelistSearchQuery}
                        onChange={(e) => setWhitelistSearchQuery(e.target.value)}
                        className="pl-9 h-9"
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

                    {whitelistedUsers.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 p-2 bg-muted/30 rounded-lg">
                        {whitelistedUsers.map((userId) => (
                          <Badge
                            key={userId}
                            variant="secondary"
                            className="flex items-center gap-1 pr-1"
                          >
                            <span className="text-xs truncate max-w-[150px]">{userId}</span>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => toggleWhitelistUser(userId)}
                              className="h-4 w-4 p-0 hover:bg-transparent"
                            >
                              <X className="h-3 w-3" />
                            </Button>
                          </Badge>
                        ))}
                      </div>
                    )}

                    <div className="border rounded-lg max-h-40 overflow-y-auto">
                      {filteredWhitelistUsers.length === 0 ? (
                        <p className="text-sm text-muted-foreground text-center py-4">
                          {availableUsers.length === 0
                            ? "No users available"
                            : "No users match your search"}
                        </p>
                      ) : (
                        filteredWhitelistUsers.map((user) => {
                          const isSelected = whitelistedUsers.includes(user.id);
                          return (
                            <div
                              key={user.id}
                              onClick={() => toggleWhitelistUser(user.id)}
                              className={`flex items-center gap-2 p-2.5 cursor-pointer transition-colors border-b last:border-b-0 ${
                                isSelected
                                  ? "bg-primary/10 hover:bg-primary/15"
                                  : "hover:bg-muted/50"
                              }`}
                            >
                              <input
                                type="checkbox"
                                checked={isSelected}
                                onChange={() => {}}
                                className="rounded border-gray-300 text-primary focus:ring-primary"
                              />
                              <span className="text-sm flex-1 truncate">{user.id}</span>
                              {isSelected && (
                                <Badge variant="default" className="text-[10px] px-1.5 py-0">
                                  Whitelisted
                                </Badge>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="description" className="text-sm">
              Description *
            </Label>
            <Textarea
              id="description"
              placeholder="Describe what this MIL bot helps with..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="resize-none"
              disabled={loadingBotData}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="prompt" className="text-sm">
              Custom Prompt for the MIL Bot *
            </Label>
            <Textarea
              id="prompt"
              placeholder="Command what this MIL bot is supposed to do..."
              value={customPrompt}
              onChange={(e) => setCustomPrompt(e.target.value)}
              rows={2}
              className="resize-none"
              disabled={loadingBotData}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="welcomePrompt" className="text-sm">
              Welcome Prompt *
            </Label>
            <Textarea
              id="welcomePrompt"
              placeholder='What should the bot say when asked "give me the synopsis"?'
              value={welcomePrompt}
              onChange={(e) => setWelcomePrompt(e.target.value)}
              rows={2}
              className="resize-none"
              required
              disabled={loadingBotData}
            />
          </div>

          {!isEditing && (
          <div className="space-y-2">
            <Label
              htmlFor="subadmins"
              className="text-sm flex items-center gap-2"
            >
              <UserPlus className="h-4 w-4" />
              Assign Subadmins (Optional)
              {selectedSubadmins.length > 0 && (
                <Badge variant="secondary" className="text-xs">
                  {selectedSubadmins.length} selected
                </Badge>
              )}
            </Label>
            <p className="text-xs text-muted-foreground">
              Subadmins can add and delete files from this bot, but cannot
              delete or publish the bot itself.
            </p>
            
            {loadingUsers ? (
              <div className="flex items-center justify-center py-4 border rounded-lg">
                <Loader2 className="h-4 w-4 animate-spin text-muted-foreground mr-2" />
                <span className="text-sm text-muted-foreground">Loading users...</span>
              </div>
            ) : (
              <div className="space-y-2">
                {/* Search Input */}
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search users by user Id..."
                    value={userSearchQuery}
                    onChange={(e) => setUserSearchQuery(e.target.value)}
                    className="pl-9 h-9"
                  />
                  {userSearchQuery && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setUserSearchQuery("")}
                      className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0"
                    >
                      <X className="h-3 w-3" />
                    </Button>
                  )}
                </div>

                {/* Selected Subadmins Pills */}
                {selectedSubadmins.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 p-2 bg-muted/30 rounded-lg">
                    {selectedSubadmins.map((userId) => (
                      <Badge
                        key={userId}
                        variant="secondary"
                        className="flex items-center gap-1 pr-1"
                      >
                        <span className="text-xs truncate max-w-[150px]">{userId}</span>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => toggleSubadmin(userId)}
                          className="h-4 w-4 p-0 hover:bg-transparent"
                        >
                          <X className="h-3 w-3" />
                        </Button>
                      </Badge>
                    ))}
                  </div>
                )}

                {/* User List */}
                <div className="border rounded-lg max-h-40 overflow-y-auto">
                  {filteredUsers.length === 0 ? (
                    <p className="text-sm text-muted-foreground text-center py-4">
                      {availableUsers.length === 0
                        ? "No users available"
                        : "No users match your search"}
                    </p>
                  ) : (
                    filteredUsers.map((user) => {
                      const isSelected = selectedSubadmins.includes(user.id);
                      return (
                        <div
                          key={user.id}
                          onClick={() => toggleSubadmin(user.id)}
                          className={`flex items-center gap-2 p-2.5 cursor-pointer transition-colors border-b last:border-b-0 ${
                            isSelected
                              ? "bg-primary/10 hover:bg-primary/15"
                              : "hover:bg-muted/50"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => {}}
                            className="rounded border-gray-300 text-primary focus:ring-primary"
                          />
                          <span className="text-sm flex-1 truncate">{user.id}</span>
                          {isSelected && (
                            <Badge variant="default" className="text-[10px] px-1.5 py-0">
                              Selected
                            </Badge>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            )}
          </div>
          )}


          {isEditing && (
            <div className="flex justify-end pt-2 border-t flex-shrink-0">
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => onCancel?.()}
                  disabled={loadingBotData || isSaving}
                >
                  Cancel
                </Button>
                <Button
                  onClick={handleSave}
                  className="flex items-center gap-2"
                  disabled={loadingBotData || isSaving}
                >
                  {isSaving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Saving...
                    </>
                  ) : (
                    <>
                      <Save className="h-4 w-4" />
                      Update MIL Bot
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {!isEditing && (
      <Card className="flex-1 flex flex-col min-h-0">
        <CardHeader className="pb-3 flex-shrink-0">
          <CardTitle className="flex items-center gap-2 text-lg">
            <Upload className="h-4 w-4" />
            Document Upload
          </CardTitle>
          <CardDescription className="text-sm">
            Upload documents that will be used for RAG processing
          </CardDescription>
        </CardHeader>
        <CardContent className="flex-1 flex flex-col space-y-3">
          <div
            className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-4 text-center hover:border-muted-foreground/40 transition-colors cursor-pointer"
            onClick={() => document.getElementById("file-upload")?.click()}
          >
            <Upload className="h-6 w-6 mx-auto mb-2 text-muted-foreground" />
            <p className="text-sm text-muted-foreground mb-1">
              Drop files here or click to browse
            </p>
            <p className="text-xs text-muted-foreground mb-3">
              PDF, DOC, DOCX, TXT, PPTX, PPT 
            </p>
            <input
              type="file"
              multiple
              accept=".pdf,.doc,.docx,.txt,.pptx,.ppt"
              onChange={handleFileUpload}
              className="hidden"
              id="file-upload"
            />
            <Button
              variant="outline"
              size="sm"
              onClick={(e) => {
                e.stopPropagation();
                document.getElementById("file-upload")?.click();
              }}
            >
              Select Files
            </Button>
          </div>

          {uploadedFiles.length > 0 && (
            <div className="space-y-2">
              <Label className="text-sm">
                Uploaded Files ({uploadedFiles.length})
              </Label>
              <div className="space-y-1.5 max-h-[120px] overflow-y-auto">
                {uploadedFiles.map((file) => (
                  <div
                    key={file.id}
                    className="flex items-center justify-between p-2.5 bg-muted/50 rounded-lg"
                  >
                    <div className="flex items-center gap-2.5">
                      <FileText className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate">
                          {file.name}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {formatFileSize(file.size)} •{" "}
                          {file.uploadDate.toLocaleDateString()}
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
            </div>
          )}

          <div className="flex justify-end pt-2 border-t flex-shrink-0">
            <Button
              onClick={handleSave}
              className="flex items-center gap-2"
              disabled={isSaving}
            >
              {isSaving ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : (
                <>
                  <Save className="h-4 w-4" />
                  Save MIL Bot
                </>
              )}
            </Button>
          </div>
        </CardContent>
      </Card>
      )}
    </div>
  );
};

export default MILBotCreator;