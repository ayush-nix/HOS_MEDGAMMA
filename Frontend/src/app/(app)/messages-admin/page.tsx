"use client";

import React, { useEffect, useState } from "react";
import axios from "axios";
import { useRouter } from "next/navigation";
import { PlusCircle, RefreshCw, Save, Trash2, Edit3, Loader2 } from "lucide-react";

import DashboardLayout from "@/Components/Layout/DashboardLayout";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import { Input } from "@/Components/UI/Input";
import { useToast } from "@/Hooks/useToast";
import { sessionLoggedOut } from "@/lib/utils";
import { messagesEndpoint } from "@/lib/constants";
import { useUserStore } from "@/lib/stores/userStore";
import { clampTextInput } from "@/lib/utilityHelpers";

type Message = {
  id: string;
  text: string;
};

type FormState = {
  text: string;
};

const emptyForm: FormState = { text: "" };

const MessagesAdminPage = () => {
  const MAX_MESSAGE_CHARS = 2000;
  const router = useRouter();
  const { role } = useUserStore();
  const { toast } = useToast();

  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isCreating, setIsCreating] = useState<boolean>(false);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [createForm, setCreateForm] = useState<FormState>(emptyForm);
  const [editId, setEditId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<FormState>(emptyForm);

  const fetchMessages = async () => {
    try {
      setIsLoading(true);
      const res = await axios.get(messagesEndpoint, { withCredentials: true });
      setMessages(res.data ?? []);
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Failed to load messages",
        description: "Could not fetch messages. Please try again.",
        variant: "destructive",
      });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (role && role !== "admin") {
      router.push("/dashboard");
      return;
    }
    if (role === "admin") {
      void fetchMessages();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [role, router]);
  
  const handleCreate = async () => {
    if (!createForm.text.trim()) {
      toast({
        title: "Message text required",
        description: "Please provide message text before creating.",
        variant: "destructive",
      });
      return;
    }

    try {
      setIsCreating(true);
      const res = await axios.post(
        messagesEndpoint,
        { text: createForm.text.trim() },
        {
        withCredentials: true,
        }
      );
      setMessages((prev) => [...prev, {
        id: res.data.id,
        text: res.data.text,
      }]);
      setCreateForm(emptyForm);
      toast({ title: "Message created" });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Creation failed",
        description: "Unable to create message. Please try again.",
        variant: "destructive",
      });
    } finally {
      setIsCreating(false);
    }
  };

  const startEdit = (message: Message) => {
    setEditId(message.id);
    setEditForm({
      text: message.text,
    });
  };

  const cancelEdit = () => {
    setEditId(null);
    setEditForm(emptyForm);
  };

  const handleUpdate = async (id: string) => {
    if (!editForm.text.trim()) {
      toast({
        title: "Message text required",
        description: "Please provide message text before saving.",
        variant: "destructive",
      });
      return;
    }

    try {
      setSavingId(id);
      const res = await axios.post(
        `${messagesEndpoint}/${id}`,
        { text: editForm.text.trim() },
        {
          withCredentials: true,
        }
      );
      setMessages((prev) => prev.map((msg) => (msg.id === id ? res.data : msg)));
      toast({ title: "Message updated" });
      cancelEdit();
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Update failed",
        description: "Unable to update message. Please try again.",
        variant: "destructive",
      });
    } finally {
      setSavingId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this message? This action cannot be undone.")) return;
    try {
      setDeletingId(id);
      await axios.delete(`${messagesEndpoint}/${id}`, {
        withCredentials: true,
      });
      setMessages((prev) => prev.filter((msg) => msg.id !== id));
      toast({ title: "Message deleted" });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
      toast({
        title: "Delete failed",
        description: "Unable to delete message. Please try again.",
        variant: "destructive",
      });
    } finally {
      setDeletingId(null);
    }
  };


  if (role !== "admin") {
    return null;
  }

  return (
    <DashboardLayout
      title="MESSAGES ADMIN"
      description="Manage the messages used across the platform."
    >
      <div className="grid gap-6">
        <Card className="border-2 border-army-olive/20">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Create Message</CardTitle>
                <CardDescription>Add a new message entry with optional metadata.</CardDescription>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void fetchMessages()}
                disabled={isLoading}
              >
                <RefreshCw className={`h-4 w-4 mr-2 ${isLoading ? "animate-spin" : ""}`} />
                Refresh
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-army-olive dark:text-black">
                Message Text
              </label>
              <Input
                placeholder="Enter message text"
                value={createForm.text}
                onChange={(e) =>
                  setCreateForm((prev) => ({
                    ...prev,
                    text: clampTextInput(e.target.value, MAX_MESSAGE_CHARS),
                  }))
                }
                maxLength={MAX_MESSAGE_CHARS}
              />
              <p className="text-xs text-muted-foreground text-right">
                {createForm.text.length}/{MAX_MESSAGE_CHARS}
              </p>
            </div>
            <div className="flex justify-end">
              <Button onClick={handleCreate} disabled={isCreating}>
                {isCreating ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    Creating...
                  </>
                ) : (
                  <>
                    <PlusCircle className="h-4 w-4 mr-2" />
                    Create Message
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="border-2 border-army-olive/20">
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Messages</CardTitle>
                <CardDescription>View, edit, or delete existing messages.</CardDescription>
              </div>
              {isLoading && (
                <span className="text-sm text-army-olive flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Loading...
                </span>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {!isLoading && messages?.length === 0 && (
              <p className="text-sm text-army-olive/80 dark:text-black/80">
                No messages found. Create one above to get started.
              </p>
            )}
            <div className="space-y-3">
              {messages?.map((message: Message, index) => {
                const isEditing = editId === message.id;
                return (
                  <div
                    key={message?.id}
                    className="border border-army-olive/20 rounded-lg p-4 space-y-3 bg-white/60 dark:bg-army-olive/20"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="text-sm text-army-olive/80 dark:text-black/80">
                        ID: <span className="font-mono break-all">{index + 1}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {isEditing ? (
                          <>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => cancelEdit()}
                              disabled={savingId === message.id}
                            >
                              Cancel
                            </Button>
                            <Button
                              size="sm"
                              onClick={() => void handleUpdate(message.id)}
                              disabled={savingId === message.id}
                            >
                              {savingId === message.id ? (
                                <>
                                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                                  Saving...
                                </>
                              ) : (
                                <>
                                  <Save className="h-4 w-4 mr-2" />
                                  Save
                                </>
                              )}
                            </Button>
                          </>
                        ) : (
                          <>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => startEdit(message)}
                            >
                              <Edit3 className="h-4 w-4 mr-2" />
                              Edit
                            </Button>
                            <Button
                              variant="destructive"
                              size="sm"
                              onClick={() => void handleDelete(message.id)}
                              disabled={deletingId === message.id}
                            >
                              {deletingId === message.id ? (
                                <>
                                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                                  Deleting...
                                </>
                              ) : (
                                <>
                                  <Trash2 className="h-4 w-4 mr-2" />
                                  Delete
                                </>
                              )}
                            </Button>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <label className="text-sm font-medium text-army-olive dark:text-black">
                        Message Text
                      </label>
                      {isEditing ? (
                        <>
                          <Input
                            value={editForm.text}
                            onChange={(e) =>
                              setEditForm((prev) => ({
                                ...prev,
                                text: clampTextInput(e.target.value, MAX_MESSAGE_CHARS),
                              }))
                            }
                            maxLength={MAX_MESSAGE_CHARS}
                          />
                          <p className="text-xs text-muted-foreground text-right">
                            {editForm.text.length}/{MAX_MESSAGE_CHARS}
                          </p>
                        </>
                      ) : (
                        <p className="text-base text-army-olive dark:text-black">{message.text}</p>
                      )}
                    </div>

                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default MessagesAdminPage;

