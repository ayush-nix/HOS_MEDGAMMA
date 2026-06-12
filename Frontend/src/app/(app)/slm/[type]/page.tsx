"use client";

import { notFound, useRouter } from "next/navigation";
import { use, useEffect } from "react";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import SLMChat from "@/Components/UI/SLM/SLMChat";
import { SLMType } from "@/lib/stores/slmChatStore";
import HospitalChatPage from "@/app/(app)/hospital-chat/page";

const SLM_META: Record<
  SLMType,
  { label: string; description: string; enabled: boolean }
> = {
  procurement: {
    label: "Procurement SLM",
    description:
      "Assists in navigating defence procurement workflows, policies, and documentation under DAP and related regulations.",
    enabled: true,
  },
  staffcollege: {
    label: "Staff College SLM",
    description:
      "Supports staff college studies with doctrinal insights, military planning concepts, and training material analysis.",
    enabled: true,
  },
  militarylaw: {
    label: "Military Law SLM",
    description:
      "Provides guidance on military legal frameworks including Army Act, rules, procedures, and disciplinary matters.",
    enabled: true,
  },
  asaan: {
    label: "Asaan SLM",
    description:
      "Delivers answers from ASAAN knowledge base, which digitally manages and tracks Agniveer data across recruitment, training, and service lifecycle.",
    enabled: false,
  },
  "hospital-chat": {
    label: "Hospital Chat SLM",
    description:
      "Enables natural-language querying over hospital datasets for patient trends, clinical insights, and operational reporting.",
    enabled: true,
  },
};

interface PageProps {
  params: Promise<{ type: string }>;
}

const SLMChatPage = ({ params }: PageProps) => {
  const { type } = use(params);
  const router = useRouter();

  const meta = SLM_META[type as SLMType];

  useEffect(() => {
    if (meta && !meta.enabled) {
      router.replace("/slm");
    }
  }, [meta, router]);

  if (!meta) notFound();
  if (!meta.enabled) return null;
  if (type === "hospital-chat") return <HospitalChatPage />;

  return (
    <DashboardLayout title={meta.label} description={meta.description}>
      <SLMChat
        slmType={type as SLMType}
        slmLabel={meta.label}
        description={meta.description}
      />
    </DashboardLayout>
  );
};

export default SLMChatPage;
