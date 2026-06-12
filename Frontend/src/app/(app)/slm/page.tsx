'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Bot, Lock, GraduationCap, FileText, ShieldCheck, Database, HeartPulse } from 'lucide-react';
import axios from 'axios';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Card, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { cn } from '@/lib/utils';
import { SLMType } from '@/lib/stores/slmChatStore';
import { HOSPITAL_CHAT_ACCESS } from '@/lib/constants';

interface SLMCard {
  type: SLMType;
  title: string;
  description: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
  enabled: boolean;
}

const SLM_CARDS: SLMCard[] = [
  {
    type: 'procurement',
    title: 'Procurement',
    description: 'Assists in navigating defence procurement workflows, policies, and documentation under DAP and related regulations.',
    icon: FileText,
    enabled: true,
  },
  {
    type: 'staffcollege',
    title: 'Staff College',
    description: 'Supports staff college studies with doctrinal insights, military planning concepts, and training material analysis.',
    icon: GraduationCap,
    enabled: true,
  },
  {
    type: 'militarylaw',
    title: 'Military Law',
    description: 'Provides guidance on military legal frameworks including Army Act, rules, procedures, and disciplinary matters.',
    icon: ShieldCheck,
    enabled: true,
  },
  {
    type: 'asaan',
    title: 'Asaan',
    description: 'Delivers answers from ASAAN knowledge base, which digitally manages and tracks Agniveer data across recruitment, training, and service lifecycle.',
    icon: Database,
    enabled: false,
  },
  {
    type: 'hospital-chat',
    title: 'Hospital Chat',
    description: 'Enables natural-language querying over hospital datasets for patient trends, clinical insights, and operational reporting.',
    icon: HeartPulse,
    enabled: true,
  },
];

const SLMIndexPage = () => {
  const [hasHospitalAccess, setHasHospitalAccess] = useState(false);

  useEffect(() => {
    const checkHospitalAccess = async () => {
      try {
        const response = await axios.get(HOSPITAL_CHAT_ACCESS, {
          withCredentials: true,
        });
        setHasHospitalAccess(response.data.has_access === true);
      } catch {
        setHasHospitalAccess(false);
      }
    };
    checkHospitalAccess();
  }, []);

  return (
    <DashboardLayout
      title="Small Language Models"
      description="Specialised, domain-tuned chat assistants"
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5 p-2">
        {SLM_CARDS
          .filter((card) => card.type !== 'hospital-chat' || hasHospitalAccess)
          .map((card) => {
          const Icon = card.icon;
          const cardBody = (
            <Card
              className={cn(
                'relative h-full transition-all duration-200 border-2 rounded-2xl overflow-hidden',
                card.enabled
                  ? 'border-border hover:shadow-lg hover:border-army-olive/60 hover:-translate-y-0.5'
                  : 'border-border/60 opacity-70'
              )}
              aria-disabled={!card.enabled}
            >
              {!card.enabled && (
                <div className="absolute top-3 right-3 flex items-center gap-1 bg-gray-800/80 text-white text-[10px] uppercase tracking-wide px-2 py-1 rounded-full shadow-sm">
                  <Lock size={10} /> Coming Soon
                </div>
              )}
              <CardHeader>
                <div className="flex items-center gap-3 mb-2">
                  <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-army-olive/15 to-army-forest/10 flex items-center justify-center shadow-sm">
                    <Icon size={22} className="text-army-olive" />
                  </div>
                  <CardTitle className="text-lg">{card.title}</CardTitle>
                </div>
                <CardDescription>{card.description}</CardDescription>
              </CardHeader>
            </Card>
          );

          return card.enabled ? (
            <Link key={card.type} href={`/slm/${card.type}`} className="block cursor-pointer rounded-2xl">
              {cardBody}
            </Link>
          ) : (
            <div
              key={card.type}
              className="block cursor-not-allowed rounded-2xl"
              role="button"
              aria-disabled="true"
            >
              {cardBody}
            </div>
          );
          })}
      </div>

      <div className="mt-4 text-xs text-muted-foreground flex items-center gap-1 px-2">
        <Bot size={12} /> More SLMs will be plugged in here as they become available.
      </div>
    </DashboardLayout>
  );
};

export default SLMIndexPage;
