"use client";

import { Button } from "@/Components/UI/Button";
import { Settings, Plus, List, Upload, Star } from "lucide-react";
import MILBotCreator from "@/Components/UI/MIL-Bots/MILBotCreator";
import PublishedCategories from "@/Components/UI/MIL-Bots/PublishedCategories";
import UnpublishedCategories from "@/Components/UI/MIL-Bots/unpublishedCategories";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { useUserStore } from "@/lib/stores/userStore";
import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import axios from "axios";
import { downloadFile } from "@/lib/constants";
import { sessionLoggedOut } from "@/lib/utils";
import { toast } from "@/Hooks/useToast";
import { motion } from "framer-motion";

const AdminPanel: React.FC = () => {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { role } = useUserStore();
  const [activeView, setActiveView] = useState<string>("create");

  // URL-driven routing (supports edit mode deep-link)
  const urlView = searchParams.get("view") || "create";
  const urlMode = searchParams.get("mode");
  const editDomainName =
    urlMode === "edit" ? searchParams.get("domain") || undefined : undefined;
  const source = (searchParams.get("source") as
    | "published"
    | "unpublished"
    | null) || undefined;

  useEffect(() => {
    console.log(role);
    if (role !== "admin") {
      router.push("/dashboard");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    setActiveView(urlView);
  }, [urlView]);

  const handleDownloadFile = async (botName: string, filename: string) => {
    try {
      const formData = new FormData();
      formData.append("filename", filename);
      formData.append("domain", botName);

      const response = await axios.post(downloadFile, formData, {
        withCredentials: true,
        responseType: "blob",
      });

      // Get the correct MIME type based on file extension
      const ext = filename.split('.').pop()?.toLowerCase() || '';
      const mimeTypes: Record<string, string> = {
        'pdf': 'application/pdf',
        'txt': 'text/plain',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'doc': 'application/msword',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'xls': 'application/vnd.ms-excel',
        'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        'ppt': 'application/vnd.ms-powerpoint',
        'json': 'application/json',
        'csv': 'text/csv',
      };
      const mimeType = mimeTypes[ext] || 'application/octet-stream';

      const blob = new Blob([response.data], { type: mimeType });
      const url = window.URL.createObjectURL(blob);

      // Use the original filename (don't change extension)
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      toast({
        title: "File Downloaded",
        description: `${filename} has been downloaded successfully.`,
      });
    } catch (error) {
      sessionLoggedOut(error, toast, router);
    }
  };

  const sidebarItems = [
    {
      id: "create",
      title: "Create MIL Bot",
      icon: Plus,
      description: "Create and configure new MIL bots",
    },
    {
      id: "published",
      title: "Published",
      icon: List,
      description: "Manage published MIL bot categories",
    },
    {
      id: "unpublished",
      title: "Unpublished",
      icon: Upload,
      description: "Review and publish pending MIL bots",
    },
  ];

  const renderContent = () => {
    switch (activeView) {
      case "create":
        return (
          <MILBotCreator
            editDomainName={editDomainName}
            source={source}
            onCancel={() => {
              const backView = source || "published";
              router.push(`/sop-admin?view=${backView}`);
            }}
            onSaved={() => {
              const backView = source || "published";
              router.push(`/sop-admin?view=${backView}`);
            }}
          />
        );
      case "published":
        return <PublishedCategories handleDownloadFile={handleDownloadFile} />;
      case "unpublished":
        return (
          <UnpublishedCategories handleDownloadFile={handleDownloadFile} />
        );
      default:
        return (
          <MILBotCreator
            editDomainName={editDomainName}
            source={source}
            onCancel={() => {
              const backView = source || "published";
              router.push(`/sop-admin?view=${backView}`);
            }}
            onSaved={() => {
              const backView = source || "published";
              router.push(`/sop-admin?view=${backView}`);
            }}
          />
        );
    }
  };

  return (
    <DashboardLayout
      title="मंथन ADMIN"
      description="Create and manage MIL bots, upload documents, and publish categories"
    >
      <div className="flex max-h-[85dvh] overflow-y-auto custom-scrollbar">
        {/* Left Sidebar */}
        <motion.div
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          className="w-80 min-w-80 max-w-80 flex-shrink-0 bg-card/90 backdrop-blur-sm border-r border-border/50 shadow-lg flex flex-col h-full"
        >
          {/* Header */}
          <div className="p-6 border-b border-border/50 flex-shrink-0">
            <div className="flex items-center gap-3">
              <div className="army-badge rounded-lg p-2">
                <Settings className="w-6 h-6 text-white" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-army-olive">
                  Admin Panel
                </h2>
                <div className="flex items-center gap-1 text-xs">
                  <Star size={8} />
                  <span>MIL Bot Management</span>
                  <Star size={8} />
                </div>
              </div>
            </div>
          </div>

          {/* Navigation Items */}
          <nav className="p-4 space-y-3 flex-1 overflow-y-auto">
            {sidebarItems.map((item, index) => (
              <motion.div
                key={item.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.1 }}
                whileHover={{ scale: 1.02 }}
                whileTap={{ scale: 0.98 }}
              >
                <Button
                  variant={activeView === item.id ? "default" : "ghost"}
                  className={`w-full justify-start h-auto p-4 rounded-lg transition-all duration-200 ${
                    activeView === item.id
                      ? "army-gradient-primary text-white shadow-lg border border-army-olive/30"
                      : "hover:bg-army-olive/10 border border-transparent hover:border-army-olive/20"
                  }`}
                  onClick={() => {
                    setActiveView(item.id);
                    router.push(`/sop-admin?view=${item.id}`);
                  }}
                >
                  <div className="flex items-center gap-3 w-full">
                    <div
                      className={`p-2 rounded-md ${
                        activeView === item.id
                          ? "bg-white/20"
                          : "bg-army-olive/10"
                      }`}
                    >
                      <item.icon className="w-4 h-4 flex-shrink-0" />
                    </div>
                    <div className="text-left flex-1">
                      <div className="font-medium text-sm">{item.title}</div>
                      <div
                        className={`text-xs mt-1 ${
                          activeView === item.id
                            ? "text-white/80"
                            : "text-muted-foreground"
                        }`}
                      >
                        {item.description}
                      </div>
                    </div>
                  </div>
                </Button>
              </motion.div>
            ))}
          </nav>
        </motion.div>

        {/* Right Content */}
        <motion.div
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          className="flex-1 overflow-y-auto max-h-[85dhv] custom-scrollbar"
        >
          <motion.div
            key={activeView}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            className="h-full overflow-auto p-6"
          >
            {renderContent()}
          </motion.div>
        </motion.div>
      </div>
    </DashboardLayout>
  );
};

export default AdminPanel;
