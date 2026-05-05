"use client";

import React, { useState, useEffect, useRef } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/Components/UI/Card";
import { Button } from "@/Components/UI/Button";
import {
  FileText,
  MessageSquare,
  History,
  Eye,
  Plus,
  Expand,
  Minimize2,
  Edit2,
  Check,
  X,
} from "lucide-react";
import { useToast } from "@/Hooks/useToast";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import DocumentUploadZone from "@/Components/UI/Doc-query/DocumentUploadZone";
import QuestionInterface from "@/Components/UI/QuestionInterface";
import ChatHistory from "@/Components/UI/ChatHistory";
import UploadedFilesList from "@/Components/UI/Doc-query/UploadedFilesList";
import QueryHistory from "@/Components/UI/QueryHistory";
import UploadOverlay from "@/Components/UI/UploadOverlay";
import axios from "axios";
import { createChat, URL } from "@/lib/constants";
import { useRouter } from "next/navigation";
import { sessionLoggedOut } from "@/lib/utils";
import { isSynopsisQuery } from "@/lib/chatUtils";
import {
  useDocQueryStore,
  ChatMessage,
  UploadedFile,
} from "@/lib/stores/docQueryStore";
import dynamic from "next/dynamic";
import ChatDownload from "@/Components/UI/ChatDownload";

const DocumentPreview = dynamic(
  () => import("@/Components/UI/Doc-query/DocumentPreview"),
  {
    ssr: false,
  },
);

const generateSimulatedAnswer = (
  answer: string,
  files: UploadedFile[],
): string[] => {
  const fileNames = files.map((f) => f.file.name).join(", ");
  const preamble = `Based on the analysis of ${fileNames}, here are the findings:\n`;
  return [preamble, answer];
};

const DocumentQuery = () => {
  const { toast } = useToast();
  const [currentQuestion, setCurrentQuestion] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isDocumentPanelCollapsed, setIsDocumentPanelCollapsed] = useState<boolean>(false);
  const [isEditingChatName, setIsEditingChatName] = useState(false);
  const [tempChatName, setTempChatName] = useState("");
  const [uploadProgress, setUploadProgress] = useState({
    isUploading: false,
    currentStep: 1,
    fileName: "",
  });
  const isInitialLoad = useRef(true);

  const {
    chatId,
    chatName,
    chatHistory,
    uploadedFiles,
    selectedFile,
    rightPanelView,
    hasStartedNewChat,
    setChatId,
    setChatName,
    addChatMessage,
    removeChatMessage,
    addUploadedFile,
    removeUploadedFile,
    updateUploadedFile,
    setSelectedFile,
    setRightPanelView,
    clearSession,
    startNewChat: startNewChatStore,
    setHasStartedNewChat,
    loadChatSession,
  } = useDocQueryStore();

  const router = useRouter();

  const handleLoadChatSession = (chatSession: any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
    loadChatSession(chatSession);
    toast({
      title: "Conversation loaded",
      description:
        "You can now continue your conversation from where you left off",
    });
  };

  useEffect(() => {
    if (isInitialLoad.current) {
      // Auto-start a new chat if arriving after login or session timeout
      try {
        const entrySource = sessionStorage.getItem("entrySource");
        const isNewLogin = sessionStorage.getItem("newLogin_docQuery") === "true";
        if (entrySource === "login" || entrySource === "sessionLoggedOut" || isNewLogin) {
          sessionStorage.removeItem("entrySource");
          sessionStorage.removeItem("newLogin_docQuery");
          // Clear persisted state so the UI shows fresh immediately
          useDocQueryStore.getState().clearSession();
          isInitialLoad.current = false;
          // Create fresh session — always send empty chat_id to avoid stale-ID rejections
          (async () => {
            try {
              const formData = new FormData();
              formData.append("chat_id", "");
              const res = await axios.post(`${createChat}`, formData, { withCredentials: true });
              const newChatId = res.data.chat_id;
              setChatId(newChatId);
              startNewChatStore();
            } catch (error) {
              sessionLoggedOut(error, toast, router);
            }
          })();
          return; // Skip the normal onboarding logic
        }
      } catch {}

      const store = useDocQueryStore.getState();

      // If there are existing files/chat, allow user to continue
      const hasExistingData =
        store.chatHistory.length > 0 || store.uploadedFiles.length > 0;
      const hasRunningSession = Boolean(store.chatId);

      if (hasExistingData && store.hasStartedNewChat && hasRunningSession) {
        // User has existing content and was in a session, welcome them back
        toast({
          title: "Welcome back!",
          description:
            "You can continue with your existing session or start a new one",
        });
      } else if (hasExistingData && !store.hasStartedNewChat && hasRunningSession) {
        // User has saved content but wasn't in an active session
        setHasStartedNewChat(true);
        toast({
          title: "Previous session found",
          description: "You can continue with your documents or start fresh",
        });
      } else {
        // No running session (even if history exists) — auto-create one
        (async () => {
          try {
            const formData = new FormData();
            formData.append("chat_id", "");
            const res = await axios.post(`${createChat}`, formData, { withCredentials: true });
            const newChatId = res.data.chat_id;
            setChatId(newChatId);
            startNewChatStore();
          } catch (error) {
            sessionLoggedOut(error, toast, router);
          }
        })();
      }

      isInitialLoad.current = false;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toast, setHasStartedNewChat]);

  const handleFileUpload = async (files: File[]) => {
    if (!hasStartedNewChat) {
      toast({
        title: "Start a new chat first",
        description: 'Please click "New Chat" button before uploading files',
        variant: "destructive",
      });
      return;
    }

    if (!chatId) {
      toast({
        title: "No active chat",
        description: "Please start a new chat before uploading files",
      });
      return;
    }

    const currentChatId = chatId;
    for (const file of files) {
      const newFile: UploadedFile = {
        id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
        file,
        uploadedAt: new Date(),
        isProcessing: true,
      };
      addUploadedFile(newFile);

      // Show upload overlay
      setUploadProgress({
        isUploading: true,
        currentStep: 1,
        fileName: file.name,
      });

      const formData = new FormData();
      formData.append("files", file);

      try {
        // Step 1: Uploading
        setUploadProgress({
          isUploading: true,
          currentStep: 1,
          fileName: file.name,
        });

        await axios.post(
          `${URL}/api/backend/${currentChatId}/upload-and-add-file`,
          formData,
          {
            withCredentials: true,
          },
        );

        // Step 2: Processing
        setUploadProgress({
          isUploading: true,
          currentStep: 2,
          fileName: file.name,
        });

        // Simulate processing time
        await new Promise((resolve) => setTimeout(resolve, 1500));

        // Step 3: Generating Synopsis
        setUploadProgress({
          isUploading: true,
          currentStep: 3,
          fileName: file.name,
        });

        // Get synopsis immediately after upload
        try {
          const synopsisResponse = await axios.post(
            `${URL}/api/backend/${currentChatId}/query-and-add`,
            {
              query: "give me the synopsis",
            },
            { withCredentials: true },
          );

          const answer = synopsisResponse.data?.result?.answer;
          if (answer) {
            // Extract source chunks from context
            interface ContextItem {
              metadata?: {
                source?: string;
                page?: number;
              };
            }

            const sourceChunks =
              synopsisResponse.data?.result?.context
                ?.map((item: ContextItem) => {
                  const source = item.metadata?.source || "";
                  const pageNum = item.metadata?.page;
                  const page =
                    typeof pageNum === "number"
                      ? ` (page ${pageNum + 1})`
                      : "";
                  return source.split("/").pop() + page;
                })
                .filter((source: string) => Boolean(source)) || [];

            // Add synopsis as the first message in chat history
            const synopsisMessage: ChatMessage = {
              id: Date.now().toString(),
              type: "answer",
              content: generateSimulatedAnswer(answer, [newFile]),
              timestamp: new Date(),
              sourceChunks: sourceChunks,
            };
            addChatMessage(synopsisMessage);
          }
        } catch (err: unknown) {
          // If synopsis fails, log but don't break the upload flow
          console.error("Failed to generate synopsis", err);
        }

        // Complete the process
        updateUploadedFile(newFile.id, { isProcessing: false });
        setUploadProgress({ isUploading: false, currentStep: 1, fileName: "" });

        // Show success message
        toast({
          title: "Document ready",
          description: `${file.name} uploaded and synopsis generated!`,
        });
      } catch (error) {
        // Hide overlay on error
        setUploadProgress({ isUploading: false, currentStep: 1, fileName: "" });

        // Show error toast
        toast({
          title: "Upload failed",
          description: `Could not process ${file.name}. Please try again.`,
          variant: "destructive",
        });

        removeUploadedFile(newFile.id);
        sessionLoggedOut(error, toast, router);
      }
    }
  };

  const handleRemoveFile = (fileId: string) => {
    removeUploadedFile(fileId);
    if (selectedFile?.id === fileId) {
      setSelectedFile(null);
    }
    toast({
      title: "Document removed",
      description: "File has been removed from the session",
    });
  };

  const handleQuestionSubmit = async (question: string) => {
    if (!question.trim() || uploadedFiles.length === 0 || isLoading) return;
    setIsLoading(true);

    // Auto-rename chat on first non-synopsis user question if name is still default
    const currentName = useDocQueryStore.getState().chatName;
    if (
      currentName === "New Chat" &&
      question.trim().toLowerCase() !== "give me the synopsis"
    ) {
      const autoName = question.trim().slice(0, 50);
      setChatName(autoName);
      // Persist to backend
      if (chatId) {
        axios
          .patch(
            `${URL}/api/backend/${chatId}/rename`,
            { name: autoName },
            { withCredentials: true },
          )
          .catch(() => {});
      }
    }

    const questionMessage: ChatMessage = {
      id: Date.now().toString(),
      type: "question",
      content: question,
      timestamp: new Date(),
    };
    // Don't show "give me the synopsis" - go straight to the response
    if (!isSynopsisQuery(question)) {
      addChatMessage(questionMessage);
    }

    const loadingMessage: ChatMessage = {
      id: (Date.now() + 0.5).toString(),
      type: "answer",
      content: "",
      timestamp: new Date(),
      loading: true,
    };
    addChatMessage(loadingMessage);

    try {
      const response = await axios.post(
        `${URL}/api/backend/${chatId}/query-and-add`,
        {
          query: questionMessage.content,
        },
        { withCredentials: true },
      );

      const answer = response.data?.result?.answer;
      setCurrentQuestion("");

      // Remove the loading message before adding the real answer
      removeChatMessage(loadingMessage.id);

      // Extract source chunks from context
      interface ContextItem {
        metadata?: {
          source?: string;
          page?: number;
        };
      }

      const sourceChunks =
        response.data?.result?.context
          ?.map((item: ContextItem) => {
            const source = item.metadata?.source || "";
            const pageNum = item.metadata?.page;
            const page =
              typeof pageNum === "number" ? ` (page ${pageNum + 1})` : "";
            return source.split("/").pop() + page;
          })
          .filter((source: string) => Boolean(source)) || [];

      const answerMessage: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: "answer",
        content: generateSimulatedAnswer(answer, uploadedFiles),
        timestamp: new Date(),
        sourceChunks: sourceChunks,
      };
      addChatMessage(answerMessage);
    } catch (error: unknown) {
      // Remove loading message on error
      removeChatMessage(loadingMessage.id);

      // Handle 500 internal server error specifically
      if (axios.isAxiosError(error) && error.response?.status === 500) {
        const errorMessage: ChatMessage = {
          id: (Date.now() + 2).toString(),
          type: "answer",
          content:
            "I apologize, but our AI model is currently experiencing technical difficulties. Please try again in a few moments.",
          timestamp: new Date(),
        };
        addChatMessage(errorMessage);
        toast({
          title: "Model Error",
          description: "AI service temporarily unavailable. Please try again.",
          variant: "destructive",
        });
      } else {
        clearSession();
        sessionLoggedOut(error, toast, router);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const clearAllDocuments = async () => {
    // Remove each uploaded document from the vector DB on the backend, but keep
    // the chat history and chat session intact so the user can still review
    // previous Q&A and upload fresh documents afterwards.
    if (!chatId) return;
    const filesToClear = [...uploadedFiles];
    for (const f of filesToClear) {
      try {
        const formData = new FormData();
        formData.append("filename", f.file.name);
        await axios.post(
          `${URL}/api/backend/${chatId}/delete-file`,
          formData,
          { withCredentials: true },
        );
      } catch (err) {
        console.error(`Failed to delete ${f.file.name} from vector DB`, err);
      }
      removeUploadedFile(f.id);
    }
    setSelectedFile(null);
    toast({
      title: "All documents cleared",
      description: "Documents removed. Chat history preserved.",
    });
  };

  const startNewChat = async () => {
    try {
      const formData = new FormData();
      if (chatId) {
        formData.append("chat_id", chatId.toString());
      } else {
        formData.append("chat_id", "");
      }
      const res = await axios.post(`${createChat}`, formData, {
        withCredentials: true,
      });
      const newChatId = res.data.chat_id;
      setChatId(newChatId);

      startNewChatStore(); // This sets hasStartedNewChat to true
      setCurrentQuestion("");
      toast({
        title: "New chat started",
        description: "You can now upload documents and start asking questions!",
      });
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 400) {
        setRightPanelView("history");
        toast({
          title: "Cannot create new chat",
          description:
            error.response?.data?.detail ||
            "Chat limit reached. Please delete one old session before creating a new chat.",
          variant: "destructive",
          duration: Infinity,
        });
        return;
      }
      sessionLoggedOut(error, toast, router);
    }
  };

  const handleFileSelect = (file: UploadedFile) => {
    setSelectedFile(file);
    setRightPanelView("preview");
  };

  const handleSourceClick = (chunk: string) => {
    // chunk format: "filename.pdf (page X)" or just filename
    const match = chunk.match(/^(.*)\s*\(page\s*(\d+)\)/i);
    const fileNameFromChunk = match ? match[1].trim() : chunk.trim();
    const pageFromChunk = match ? parseInt(match[2], 10) : undefined;
    const file = uploadedFiles.find((f) => f.file.name === fileNameFromChunk);
    if (file) {
      setSelectedFile(file);
      setRightPanelView("preview");
      // Broadcast desired page via a custom event so DocumentPreview can react
      if (pageFromChunk) {
        window.dispatchEvent(
          new CustomEvent("doc-preview:navigate", {
            detail: { fileId: file.id, page: pageFromChunk },
          }),
        );
      }
    }
  };

  const handleEditChatName = () => {
    setTempChatName(chatName === "New Chat" ? "" : chatName);
    setIsEditingChatName(true);
  };

  const handleSaveChatName = async () => {
    const trimmed = tempChatName.trim();
    if (trimmed) {
      setChatName(trimmed);
      setIsEditingChatName(false);
      // Persist to backend
      if (chatId) {
        try {
          await axios.patch(
            `${URL}/api/backend/${chatId}/rename`,
            { name: trimmed },
            { withCredentials: true },
          );
        } catch (err: unknown) {
          console.error("Failed to rename chat", err);
        }
      }
      toast({
        title: "Chat name updated",
        description: `Chat renamed to "${trimmed}"`,
      });
    }
  };

  const handleCancelEditChatName = () => {
    setTempChatName("");
    setIsEditingChatName(false);
  };

  const handleChatNameKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      handleSaveChatName();
    } else if (e.key === "Escape") {
      handleCancelEditChatName();
    }
  };

  return (
    <DashboardLayout
      title="दर्पण"
      description="Upload documents and ask intelligent questions powered by AI analysis."
    >
      {/* Upload Progress Overlay */}
      <UploadOverlay
        isVisible={uploadProgress.isUploading}
        currentStep={uploadProgress.currentStep}
        fileName={uploadProgress.fileName}
      />

      <div className="grid grid-cols-1 lg:grid-cols-6 gap-4 max-h-[95vh] mt-8">
        {!isDocumentPanelCollapsed && (
          <div className="lg:col-span-1">
            <Card className="h-full flex flex-col">
              <CardHeader className="pb-3">
                <div className="space-y-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <FileText className="size-4 text-army-olive" />
                    Documents
                    <span>({uploadedFiles.length})</span>
                  </CardTitle>
                  {uploadedFiles.length > 0 && (
                    <div className="flex justify-center">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={clearAllDocuments}
                      >
                        Clear All
                      </Button>
                    </div>
                  )}
                </div>
              </CardHeader>
              <CardContent className="flex-1 flex flex-col pt-0 space-y-3">
                <DocumentUploadZone
                  onFileUpload={handleFileUpload}
                  disabled={!hasStartedNewChat}
                />

                {uploadedFiles.length > 0 && (
                  <div className="flex-1 overflow-hidden">
                    <div className="h-full max-h-[75dvh] overflow-y-auto">
                      <UploadedFilesList
                        files={uploadedFiles}
                        chatId={chatId || 0}
                        onRemoveFile={handleRemoveFile}
                        onFileSelect={handleFileSelect}
                        selectedFileId={selectedFile?.id}
                      />
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}

        <div
          className={`flex flex-col ${isDocumentPanelCollapsed ? "lg:col-span-4" : "lg:col-span-3"}`}
        >
          <Card className="flex-1 flex flex-col max-h-[95vh]">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setIsDocumentPanelCollapsed(!isDocumentPanelCollapsed)
                    }
                    className="p-2"
                  >
                    {isDocumentPanelCollapsed ? (
                      <Minimize2 className="h-4 w-4" />
                    ) : (
                      <Expand className="h-4 w-4" />
                    )}
                  </Button>
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <MessageSquare className="h-5 w-5 text-army-olive" />
                      {isEditingChatName ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={tempChatName}
                            onChange={(e) => setTempChatName(e.target.value)}
                            onKeyDown={handleChatNameKeyPress}
                            className="px-2 py-1 text-base font-semibold bg-transparent border border-muted-foreground rounded focus:outline-none focus:border-army-olive"
                            placeholder="Enter Chat Name"
                            autoFocus
                          />
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={handleSaveChatName}
                            className="h-6 w-6 p-0"
                          >
                            <Check className="h-3 w-3 text-green-600" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={handleCancelEditChatName}
                            className="h-6 w-6 p-0"
                          >
                            <X className="h-3 w-3 text-red-600" />
                          </Button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2">
                          <span
                            className={
                              chatName === "New Chat"
                                ? "text-muted-foreground italic"
                                : ""
                            }
                          >
                            {chatName === "New Chat"
                              ? "Enter Chat Name"
                              : chatName}
                          </span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={handleEditChatName}
                            className="h-6 w-6 p-0 opacity-50 hover:opacity-100"
                          >
                            <Edit2 className="h-3 w-3" />
                          </Button>
                        </div>
                      )}
                    </CardTitle>
                    {/* <CardDescription>
                      {!hasStartedNewChat
                        ? 'Click "New Chat" to start, then upload documents to begin questioning'
                        : uploadedFiles.length > 0
                          ? `Ask questions about your ${uploadedFiles.length} uploaded document${uploadedFiles.length > 1 ? 's' : ''}`
                          : 'Upload documents to enable questioning'}
                    </CardDescription> */}
                  </div>
                </div>
                {!hasStartedNewChat ? (
                  <Button
                    variant="gradient"
                    size="sm"
                    onClick={startNewChat}
                    className="ml-2 shadow-lg"
                  >
                    <Plus className="h-4 w-4 mr-1" />
                    New Chat
                  </Button>
                ) : (
                  <div className="flex items-center gap-2">
                    <ChatDownload
                      messages={chatHistory.map((msg) => ({
                        ...msg,
                        content: msg.content,
                      }))}
                      sessionTitle="Document Query Chat"
                      disabled={chatHistory.length === 0}
                    />
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={startNewChat}
                      className="border-army-olive text-army-olive hover:bg-army-olive/10"
                    >
                      <Plus className="h-4 w-4 mr-1" />
                      New Chat
                    </Button>
                  </div>
                )}
              </div>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col pt-0">
              <div className="flex-1 mb-4 overflow-hidden">
                {chatHistory.length > 0 ? (
                  <div className="border rounded-lg bg-muted/20 flex flex-col h-full">
                    <div className="flex-1 max-h-[75dvh] p-4">
                      <ChatHistory
                        messages={chatHistory}
                        onFollowUpClick={(question) => {
                          setCurrentQuestion(question);
                        }}
                        onSourceClick={handleSourceClick}
                      />
                    </div>
                  </div>
                ) : (
                  <div className="h-full flex items-center justify-center text-muted-foreground border rounded-lg bg-muted/20">
                    <div className="text-center max-w-md mx-auto">
                      <MessageSquare className="h-12 w-12 mx-auto mb-4 opacity-50" />
                      <p className="mb-6">
                        No conversation yet. Upload documents and start asking
                        questions!
                      </p>
                    </div>
                  </div>
                )}
              </div>

              <div className="mt-auto">
                <QuestionInterface
                  onSubmit={handleQuestionSubmit}
                  disabled={
                    !hasStartedNewChat ||
                    uploadedFiles.length === 0 ||
                    uploadedFiles.some((f) => f.isProcessing) ||
                    isLoading
                  }
                  currentQuestion={currentQuestion}
                  setCurrentQuestion={setCurrentQuestion}
                />
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-2 max-h-[95vh]">
          <div className="flex gap-2 mb-3">
            <Button
              variant={rightPanelView === "preview" ? "default" : "outline"}
              size="sm"
              onClick={() => setRightPanelView("preview")}
              className="flex-1"
              disabled={!hasStartedNewChat}
            >
              <Eye className="h-4 w-4 mr-2" />
              Preview
            </Button>
            <Button
              variant={rightPanelView === "history" ? "default" : "outline"}
              size="sm"
              onClick={() => setRightPanelView("history")}
              className="flex-1"
            >
              <History className="h-4 w-4 mr-2" />
              History
            </Button>
          </div>

          <div className="max-h-[90vh] overflow-hidden">
            {rightPanelView === "preview" ? (
              <DocumentPreview
                selectedFile={selectedFile}
                onClose={() => setSelectedFile(null)}
                chatId={chatId?.toString() || ""}
              />
            ) : (
              <QueryHistory
                onClose={() => setRightPanelView("preview")}
                onLoadSession={handleLoadChatSession}
              />
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default DocumentQuery;