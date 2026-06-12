"use client";

import React, {
  useEffect,
  useMemo,
  useRef,
  useState,
  useCallback,
  memo,
} from "react";
import {
  Card,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/Components/UI/Card";
import {
  MessageSquare,
  FileText,
  Presentation,
  Headphones,
  Mic,
  Languages,
  Search,
  TrendingDown,
  Shield,
  FileSearch,
  ScanText,
  Wrench,
  LayoutGrid,
  List,
  Settings,
  LucideIcon,
  Users,
  BarChart3,
  MessageCircle,
  Bot,
  Cpu,
} from "lucide-react";
import { Button } from "@/Components/UI/Button";
import { Input } from "@/Components/UI/Input";
import Link from "next/link";
import { useRouter } from "next/navigation";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import { useUserStore } from "@/lib/stores/userStore";
import { useDashboardStore } from "@/lib/stores/dashboardStore";
import { getMyDomains, HOSPITAL_CHAT_ACCESS } from "@/lib/constants";
import axios from "axios";
import FeedbackModal from "@/Components/UI/FeedbackModal";


// Icon mapping for tools
const iconMap: Record<string, LucideIcon> = {
  MessageSquare,
  FileText,
  Presentation,
  Headphones,
  Mic,
  Languages,
  TrendingDown,
  Shield,
  FileSearch,
  ScanText,
  Wrench,
  Settings,
  MessageCircle,
  Bot,
  BarChart3,
  Cpu,
};

// Video load timeout (seconds) before reporting failure
const VIDEO_LOAD_TIMEOUT_MS = 4000;

// Memoized Video Background Component
const VideoBackground = memo(function VideoBackground({
  isVisible,
  videoSrc,
  onLoadTimeout,
  cardIndex,
}: {
  isVisible: boolean;
  videoSrc: string;
  onLoadTimeout?: (cardIndex: number) => void;
  cardIndex?: number;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const playPromiseRef = useRef<Promise<void> | null>(null);
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);
  // CHANGED: replaced shouldLoad state with a ref so that first-load does not
  // trigger a React re-render cycle between intersection and play(), which was
  // causing the video to flash/stutter on first appearance.
  const hasLoadedRef = useRef(false);
  const [timedOut, setTimedOut] = useState(false);

  // CHANGED: set video.src imperatively on first visibility instead of via
  // React state + <source> child. This removes the re-render that previously
  // happened between "card becomes visible" and "video starts playing",
  // eliminating the seek-to-0 flash on first intersection.
  useEffect(() => {
    if (!isVisible || hasLoadedRef.current) return;
    const video = videoRef.current;
    if (!video) return;
    hasLoadedRef.current = true;
    if (!video.src || video.src !== videoSrc) {
      video.src = videoSrc;
      video.load();
    }
  }, [isVisible, videoSrc]);

  useEffect(() => {
    if (!hasLoadedRef.current) return;
    const video = videoRef.current;
    if (!video) return;

    const clearTimer = () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
        timeoutRef.current = null;
      }
    };

    const markTimedOut = () => {
      setTimedOut(true);
      clearTimer();
      if (onLoadTimeout && typeof cardIndex === 'number') {
        onLoadTimeout(cardIndex);
      }
    };

    const handleLoadStart = () => {
      clearTimer();
      timeoutRef.current = setTimeout(() => {
        if (video.readyState < 3) markTimedOut();
      }, VIDEO_LOAD_TIMEOUT_MS);
    };

    const handleCanPlay = () => clearTimer();
    const handleError = () => markTimedOut();

    const handleVideoPlayback = async () => {
      if (isVisible && !timedOut) {
        if (playPromiseRef.current) {
          try { await playPromiseRef.current; } catch { /* ignore */ }
        }
        try {
          playPromiseRef.current = video.play();
          await playPromiseRef.current;
          playPromiseRef.current = null;
        } catch {
          playPromiseRef.current = null;
        }
      } else {
        if (playPromiseRef.current) {
          try {
            await playPromiseRef.current;
            // CHANGED: removed video.currentTime = 0 on pause.
            // Resetting to 0 forced the browser to re-decode from the nearest
            // keyframe every time the card re-entered the viewport, causing a
            // visible stutter/flash. Now we just pause and resume in place.
            video.pause();
          } catch { /* ignore */ }
          playPromiseRef.current = null;
        } else {
          video.pause();
          // CHANGED: removed video.currentTime = 0 here too, same reason.
        }
      }
    };

    video.addEventListener('loadstart', handleLoadStart);
    video.addEventListener('canplay', handleCanPlay);
    video.addEventListener('error', handleError);
    void handleVideoPlayback();

    return () => {
      video.removeEventListener('loadstart', handleLoadStart);
      video.removeEventListener('canplay', handleCanPlay);
      video.removeEventListener('error', handleError);
      clearTimer();
    };
  }, [isVisible, videoSrc, timedOut, onLoadTimeout, cardIndex]);

  // Don't mount <video> if it has never been visible — keeps off-screen cards
  // out of the render tree entirely, saving memory and GPU compositing layers.
  if (!hasLoadedRef.current && !isVisible) {
    return (
      <div className="absolute inset-0 overflow-hidden rounded-lg pointer-events-none z-0">
        <div className="w-full h-full bg-gradient-to-br from-army-olive/20 to-army-forest/30" />
      </div>
    );
  }

  if (timedOut) {
    return (
      <div className="absolute inset-0 overflow-hidden rounded-lg pointer-events-none z-0">
        <div className="w-full h-full bg-gradient-to-br from-army-olive/20 to-army-forest/30" />
        <div className="absolute inset-0 bg-black/30" />
      </div>
    );
  }

  return (
    <div className="absolute inset-0 overflow-hidden rounded-lg pointer-events-none z-0">
      <video
        ref={videoRef}
        className="w-full h-full object-cover object-center brightness-100"
        muted
        loop
        playsInline
        preload="none"
        disablePictureInPicture
      />
      <div className="absolute inset-0 bg-black/10" />
    </div>
  );
});

// Tools configuration
const createTools = (userRole: string | null, isSubadmin: boolean = false, hasHospitalAccess: boolean = false, isHospitalAdmin: boolean = false) => [
  {
    iconName: "MessageSquare",
    title: "जिज्ञासा- AI Chat",
    description:
      "Instant secure conversational assistant for troops and staff.",
    features: [
      "AI Chat",
      "Select multiple models",
      "Ask anything",
      "Get relevant information",
    ],
    path: "/chat",
    color: "army-card border-army-olive/30",
    tags: ["chat", "assistant", "ai", "conversation", "help"],
    videoSrc: "/videos/tools-cards/LLM-chat.mp4",
  },
  {
    iconName: "FileText",
    title: "दर्पण- Doc Query",
    description:
      "Ask natural language questions and retrieve exact information from files.",
    features: [
      "Upload documents",
      "Query your documents",
      "Check history",
      "Preview your document",
    ],
    path: "/doc-query",
    color: "army-card border-army-forest/30",
    tags: ["document", "analysis", "text", "insights", "extract"],
    videoSrc: "/videos/tools-cards/doc-query.mp4",
  },
  {
    iconName: "Shield",
    title: "मंथन- MIL Bot",
    description:
      "Specialized AI agents that automate routine army workflows and decision support.",
    features: [
      "Mil bot",
      "Choose category to query",
      "Check history",
      "Law, Finance, Strategy, etc...",
    ],
    path: "/sop-compendium",
    color: "army-card border-army-copper/30",
    tags: ["pdf", "summary", "extract", "document"],
    videoSrc: "/videos/tools-cards/milbot-admin.mp4",
  },
  {
    iconName: "Presentation",
    title: "रचना- PPT Generator",
    description:
      "Create better ready slides decks from brief notes in seconds.",
    features: [
      "Generate presentation",
      "Regenerate a slide or the whole presentation",
      "Prompt-based generation",
      "Tailor-made templates",
    ],
    path: "/presentation-generator",
    color: "army-card border-army-gold/30",
    tags: ["presentation", "slides", "create", "powerpoint"],
    videoSrc: "/videos/tools-cards/ppt-generator.mp4",
  },
  {
    iconName: "Cpu",
    title: "विशेषज्ञ- SLMs",
    description:
      "Domain-tuned Small Language Models for procurement, staff college, military law and more.",
    features: [
      "Domain-specific AI assistance",
      "Fast and accurate responses",
      "Secure and policy-compliant",
      "Context-aware responses from curated military knowledge bases",
    ],
    path: "/slm",
    color: "army-card border-army-forest/30",
    tags: ["slm", "small language model", "procurement", "specialised", "domain"],
    videoSrc: "/videos/tools-cards/ocr-system.mp4",
  },
  {
    iconName: "FileText",
    title: "लिपिक- Doc Generator",
    description:
      "Auto-populate standard orders, reports, and SOPs with contextual data.",
    features: [
      "Generate AI-based documents",
      "Create SOC, Letter",
      "Download the document as PDF or DOCX",
      "Prompt-based generation",
    ],
    path: "/doc-generator",
    color: "army-card border-army-burgundy/30",
    tags: ["report", "document", "generate", "create"],
    videoSrc: "/videos/tools-cards/doc-generator.mp4",
  },
  {
    iconName: "FileSearch",
    title: "सार- Summariser",
    description:
      "Condense lengthy briefs, intel reports, or manuals into byte-sized summaries.",
    features: [
      "Upload and summarize documents",
      "AI-powered content extraction",
      "Key points identification",
      "Multiple format support",
    ],
    path: "/document-summarizer",
    color: "army-card border-army-teal/30",
    tags: ["summarize", "document", "analysis", "extract", "ai"],
    videoSrc: "/videos/tools-cards/doc-summarizer.mp4",
  },
  {
    iconName: "Languages",
    title: "अनुवादक- Translation",
    description: "Real-time multilingual translation from text/files.",
    features: [
      "Translate text to multiple languages",
      "Translate uploaded document",
      "Supports Hindi, English, Urdu, Chinese, Indian native languages",
      "Download translated text",
    ],
    path: "/translation",
    color: "army-card border-army-khaki/40",
    tags: ["translation", "language", "translate", "multilingual"],
    videoSrc: "/videos/tools-cards/translation-unit.mp4",
  },
  // {
  //   iconName: "FileSearch",
  //   title: "Jigyasa Knowledge App",
  //   description: "A shortcut to the Jigyasa Knowledge App.",
  //   features: [
  //     "Jigyasa app shortcut",
  //     "AI-powered chat bot",
  //     "Direct access to the Jigyasa app via IAM",
  //     "Powered by AI intelligence",
  //   ],
  //   path: "https://jigyasa.army.mil",
  //   color: "army-card border-army-teal/30",
  //   tags: ["summarize", "document", "analysis", "extract", "ai"],
  //   videoSrc: "/videos/tools-cards/LLM-chat.mp4",
  // },
  {
    iconName: "ScanText",
    title: "OCR System",
    description:
      "Convert scanned maps, handwritten field notes, and PDFs into searchable text.",
    features: [
      "Extract text from images",
      "Multiple language support",
      "High-accuracy recognition",
      "Batch processing capability",
    ],
    path: "/ocr-system",
    color: "army-card border-army-sage/30",
    tags: ["ocr", "text", "recognition", "image", "extract"],
    videoSrc: "/videos/tools-cards/ocr-system.mp4",
  },
  {
    iconName: "Headphones",
    title: "वाचक- Text to Voice",
    description:
      "Read out orders, alerts, or briefings aloud for hands-free operations.",
    features: [
      "Convert text to voice",
      "Select voice",
      "AI-powered",
      "Runs offline",
    ],
    path: "/text-to-voice",
    color: "army-card border-army-tan/30",
    tags: ["text", "voice", "speech", "audio", "convert"],
    videoSrc: "/videos/tools-cards/text2voice.mp4",
  },
  {
    iconName: "Mic",
    title: "लेखक- Voice to Text",
    description:
      "Transcribe spoken commands or field reports into accurate editable text.",
    features: [
      "Convert voice to text",
      "Select language",
      "AI-powered",
      "Runs offline",
    ],
    path: "/voice-to-text",
    color: "army-card border-army-steel/30",
    tags: ["voice", "text", "transcribe", "speech", "audio"],
    videoSrc: "/videos/tools-cards/voice2text.mp4",
  },
  // (moved) SLMs card now placed where Translation was, to match requested order
  {
    iconName: "TrendingDown",
    title: "Native Applications",
    description:
      "Platform-specific (Desktop) tools delivering AI capabilities directly to soldiers' devices.",
    features: [
      "Download desktop applications",
      "Leverage AI-powered apps without internet",
      "Multiple AI apps",
      "Runs offline",
    ],
    path: "/native-apps",
    color: "army-card border-army-tan/30",
    tags: ["native", "desktop", "mobile", "download", "apps"],
    videoSrc: "/videos/tools-cards/native-application.mp4",
  },
  {
    iconName: "Wrench",
    title: "Utilities",
    description:
      "Assorted helper tools that assist in day-to-day PDF-related operations.",
    features: [
      "Compress PDF",
      "PDF Converter",
      "Merge & Split PDFs",
      "Edit & Redact PDFs",
    ],
    path: "/utilities",
    color: "army-card border-army-olive/30",
    tags: ["pdf", "tools", "utilities", "document", "convert", "merge", "edit"],
    videoSrc: "/videos/utilities.mp4",
  },
  {
    iconName: "BarChart3",
    title: "Analysis Reports",
    description:
      "Upload data and view AI-powered analysis reports for your portals.",
    features: [
      "Upload data for AI analysis",
      "View analysis reports",
      "Track report status",
      "Download reports",
    ],
    path: "/aiaas-reports",
    color: "army-card border-army-copper/30",
    tags: ["analysis", "reports", "data", "ai", "insights"],
    videoSrc: "/videos/tools-cards/LLM-chat.mp4",
  },
  ...(userRole !== "admin"
    ? [
      ...(userRole == 'admin' ? [] :
        [{
          iconName: "MessageCircle",
          title: "My Feedback",
          description:
            "View your submitted feedback and continue conversations with admins.",
          features: [
            "View your feedback",
            "Track status updates",
            "Continue conversations",
            "Download attachments",
          ],
          path: "/my-feedback",
          color: "army-card border-army-olive/30",
          tags: ["feedback", "messages", "conversation", "support", "help"],
          videoSrc: "/videos/tools-cards/LLM-chat.mp4",
        },]
      ),
      {
        iconName: "Bot",
        title: "Request AIaaS",
        description:
          "Request AI as a Service for external portals — chatbot & analysis.",
        features: [
          "Submit AIaaS requests",
          "Embed chatbot on websites",
          "Upload data for AI analysis",
          "Manage widget integration",
        ],
        path: "/request-aiaas",
        color: "army-card border-army-olive/30",
        tags: ["aiaas", "ai", "service", "chatbot", "embed", "analysis"],
        videoSrc: "/videos/tools-cards/LLM-chat.mp4",
      },
    ]
    : []),
  // ...(hasHospitalAccess
  //   ? [{
  //       iconName: "MessageCircle",
  //       title: "Hospital AI Chat",
  //       description:
  //         "Chat with hospital medical records using natural language queries.",
  //       features: [
  //         "Natural language to SQL",
  //         "Chat with patient data",
  //         "Query hospital records",
  //         "AI-powered insights",
  //       ],
  //       path: "/slm/hospital-chat",
  //       color: "army-card border-army-olive/30",
  //       tags: ["nl2sql", "hospital", "medical", "chatbot", "ai"],
  //       videoSrc: "/videos/tools-cards/LLM-chat.mp4",
  //     }]
  //   : []),
  ...(isHospitalAdmin
    ? [{
        iconName: "Settings",
        title: "Hospital Admin",
        description:
          "Manage hospital application users, data uploads, and system settings.",
        features: [
          "User Management",
          "Grant/Revoke Chat Access",
          "Data Upload & Ingestion",
          "Hospital System Settings",
        ],
        path: "/hospital-admin",
        color: "army-card border-army-olive/30",
        tags: ["hospital", "admin", "medical", "users", "data"],
        videoSrc: "/videos/tools-cards/LLM-chat.mp4",
      }]
    : []),
  ...(userRole === "admin"
    ? [
      {
        iconName: "Settings",
        title: "Admin Panel",
        description:
          "Administrative tools for system management, monitoring and configuration.",
        features: [
          "Manage Military Bots",
          "Chat Administration",
          "System Logs & Monitoring",
          "User Activity Tracking",
        ],
        path: "/admin",
        color: "army-card border-army-copper/30",
        tags: ["admin", "settings", "management", "logs", "configuration"],
        videoSrc: "/videos/tools-cards/native-application.mp4",
      },
    ]
    : []),
  ...(userRole === "user" && isSubadmin
    ? [
      {
        iconName: "Shield",
        title: "Subadmin Panel",
        description:
          "Manage files for your assigned MIL bots. Add or remove documents.",
        features: [
          "View assigned MIL bots",
          "Upload files to bots",
          "Delete files from bots",
          "Real-time file management",
        ],
        path: "/subadmin-panel",
        color: "army-card border-army-olive/30",
        tags: ["subadmin", "files", "manage", "upload", "delete"],
        videoSrc: "/videos/tools-cards/native-application.mp4",
      },
    ]
    : []),
];

const Dashboard = () => {
  const {
    searchQuery,
    currentPage,
    viewMode,
    setSearchQuery,
    setCurrentPage,
    setViewMode,
  } = useDashboardStore();

  // Keep these as local state since they don't need persistence
  const [showDisclaimer, setShowDisclaimer] = useState(false);
  const [showFeedbackModal, setShowFeedbackModal] = useState(false);
  const [hoveredCard, setHoveredCard] = useState<number | null>(null);
  const [totalHits, setTotalHits] = useState<number | null>(null);
  const [todayHits, setTodayHits] = useState<number | null>(null);
  const [visibleVideos, setVisibleVideos] = useState<Record<number, boolean>>(
    {}
  );
  const [isSubadmin, setIsSubadmin] = useState<boolean>(false);
  const [hasHospitalAccess, setHasHospitalAccess] = useState<boolean>(false);
  const [isHospitalAdmin, setIsHospitalAdmin] = useState<boolean>(false);
  const [messages, setMessages] = useState<{ id: string; text: string }[]>([]);
  const [showMessagesModal, setShowMessagesModal] = useState(false);
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [_videoFailCount, setVideoFailCount] = useState(0);
  const [showFallbackBanner, setShowFallbackBanner] = useState(false);
  const [isAutoScrollPaused, setIsAutoScrollPaused] = useState(false);
  const toolsPerPage = 6;
  const videoFailThreshold = 2; // switch after this many videos fail
  const maxAutoScrollPages = 3; // Only autoscroll through first 3 pages

  const handleVideoLoadTimeout = useCallback(() => {
    setVideoFailCount(prev => {
      const next = prev + 1;
      if (next >= videoFailThreshold) {
        setViewMode("list");
        setShowFallbackBanner(true);
        setTimeout(() => setShowFallbackBanner(false), 6000);
      }
      return next;
    });
  }, [videoFailThreshold, setViewMode]);

  const cardRefs = useRef<(HTMLDivElement | null)[]>([]);
  const bannerRef = useRef<HTMLDivElement>(null);
  const listContainerRef = useRef<HTMLDivElement>(null);
  const autoScrollIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const { role, id: userId } = useUserStore();
  const router = useRouter();

  // Handle Jigyasa Knowledge App click
  const handleJigyasaClick = async () => {
    try {
      // Get SAML response for the user
      const samlRes = await fetch(`/api/v1/auth/iam/saml-response/${userId}`, {
        credentials: 'include',
      });
      const samlData = await samlRes.json();
      const samlResponse = samlData.saml_response;

      // Send to Jigyasa
      await fetch('https://jigyasa.army.mil/sso-redirect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          saml_response: samlResponse,
          role: role,
          user_id: userId,
          from: "Ekam AI"
        }),
      });

      // Redirect to Jigyasa
      // window.open('https://jigyasa.army.mil', '_blank');
    } catch {
      // Still try to open Jigyasa even if API fails
      window.open('https://jigyasa.army.mil', '_blank');
    }
  };

  // Reset to page 1 on every fresh login (sessionStorage cleared on tab/browser close).
  useEffect(() => {
    if (!sessionStorage.getItem("dashboard_session_init")) {
      sessionStorage.setItem("dashboard_session_init", "1");
      setCurrentPage(0);
    }
  }, [setCurrentPage]);

  // Check disclaimer
  useEffect(() => {
    const disclaimerAccepted = localStorage.getItem("disclaimerAccepted");
    if (!disclaimerAccepted) setShowDisclaimer(true);
  }, []);

  // Fetch in-memory messages for dashboard ticker
  useEffect(() => {
    const fetchMessages = async () => {
      try {
        const response = await axios.get("/api/v1/messages/", {
          withCredentials: true,
        });
        if (Array.isArray(response.data)) {
          setMessages(
            response.data
              .filter((m: any) => typeof m.text === "string") // eslint-disable-line @typescript-eslint/no-explicit-any
              .map((m: any) => ({ id: String(m.id), text: m.text })) // eslint-disable-line @typescript-eslint/no-explicit-any
          );
        }
      } catch (err: unknown) {
        console.error('Failed to fetch messages', err);
      }
    };

    fetchMessages();
  }, []);


  const handleAcceptDisclaimer = () => {
    localStorage.setItem("disclaimerAccepted", "true");
    setShowDisclaimer(false);

    // Check if user has already submitted or skipped feedback
    const feedbackSubmitted = localStorage.getItem('feedbackSubmitted');
    const feedbackSkipped = localStorage.getItem('feedbackSkipped');

    // Show feedback modal only if not submitted and not skipped in this session
    if (!feedbackSubmitted && !feedbackSkipped) {
      setShowFeedbackModal(true);
    }
  };

  const handleFeedbackClose = (submitted: boolean) => {
    setShowFeedbackModal(false);
    // If user closes without submitting, we can track it
    if (!submitted) {
      localStorage.setItem('feedbackSkipped', 'true');
    }
  };

  useEffect(() => {
    // Fetch login hits summary (total hits and today's hits)
    const fetchLoginHits = async () => {
      try {
        const response = await fetch('/api/v1/auth/login_hits_summary', {
          credentials: 'include',
        });
        if (response.ok) {
          const data = await response.json();
          setTotalHits(data.total_hits ?? null);
          setTodayHits(data.today_hits ?? null);
        }
      } catch (err: unknown) {
        console.error('Failed to fetch login hits', err);
      }
    };
    fetchLoginHits();
    // Refresh every 5 minutes
    const interval = setInterval(fetchLoginHits, 5 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const checkSubadminStatus = async () => {
      if (role === 'user') {
        try {
          const response = await axios.get(getMyDomains, {
            withCredentials: true
          })
          const domains = response.data.domains || []
          setIsSubadmin(domains.length > 0)
        }
        catch (error) {
          // console.log(error)
          setIsSubadmin(false)
        }
      } else {
        setIsSubadmin(false)
      }
    }
    checkSubadminStatus()
  }, [role])

  // const tools = useMemo(() => createTools(role, isSubadmin), [role, isSubadmin]);
    const tools = useMemo(() => createTools(role, isSubadmin, hasHospitalAccess, isHospitalAdmin), [role, isSubadmin, hasHospitalAccess, isHospitalAdmin]);

    useEffect(() => {
    const checkHospitalAccess = async () => {
      try {
        const response = await axios.get(HOSPITAL_CHAT_ACCESS, {
          withCredentials: true
        });
        setHasHospitalAccess(response.data.has_access === true);
        setIsHospitalAdmin(response.data.is_admin === true);
      } catch (error) {
        setHasHospitalAccess(false);
        setIsHospitalAdmin(false);
      }
    };
    checkHospitalAccess();
  }, []);


  // Filter tools based on search
  const filteredTools = useMemo(() => {
    if (!searchQuery) return tools;
    const query = searchQuery.toLowerCase();
    return tools.filter(
      (tool) =>
        tool.title.toLowerCase().includes(query) ||
        tool.description.toLowerCase().includes(query) ||
        tool.tags.some((tag) => tag.includes(query))
    );
  }, [tools, searchQuery]);

  // Page reset is handled by the store's setSearchQuery method

  // Hover-based prefetch
  const handleCardHover = useCallback(
    (index: number, path: string) => {
      setHoveredCard(index);
      setIsAutoScrollPaused(true);
      router.prefetch(path);
    },
    [router]
  );

  const handleCardLeave = useCallback(() => {
    setHoveredCard(null);
    setIsAutoScrollPaused(false);
  }, []);

  const totalPages = Math.ceil(filteredTools.length / toolsPerPage);
  const paginatedTools =
    viewMode === "grid"
      ? filteredTools.slice(
        currentPage * toolsPerPage,
        (currentPage + 1) * toolsPerPage
      )
      : filteredTools;

  // Prefetch visible cards and next page cards for faster navigation
  useEffect(() => {
    if (viewMode === "grid") {
      // Prefetch current page cards immediately
      paginatedTools.forEach((tool) => {
        router.prefetch(tool.path);
      });

      // Prefetch next page cards proactively
      if (currentPage < totalPages - 1) {
        const nextPageStart = (currentPage + 1) * toolsPerPage;
        const nextPageTools = filteredTools.slice(
          nextPageStart,
          nextPageStart + toolsPerPage
        );
        nextPageTools.forEach((tool) => {
          router.prefetch(tool.path);
        });
      }
    } else {
      // Prefetch all tools in list view (they're all visible)
      filteredTools.forEach((tool) => {
        router.prefetch(tool.path);
      });
    }
  }, [paginatedTools, currentPage, totalPages, toolsPerPage, filteredTools, router, viewMode]);

  useEffect(() => {
    if (viewMode !== "grid") {
      setVisibleVideos({});
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        setVisibleVideos((prev) => {
          const updated: Record<number, boolean> = {};
          let changed = false;

          entries.forEach((entry) => {
            const indexAttr = entry.target.getAttribute("data-index");
            if (!indexAttr) return;

            const index = parseInt(indexAttr, 10);
            if (Number.isNaN(index)) return;

            const isIntersecting = entry.isIntersecting;
            if (prev[index] !== isIntersecting) {
              updated[index] = isIntersecting;
              changed = true;
            }
          });

          if (!changed) return prev;
          return { ...prev, ...updated };
        });
      },
      { threshold: 0.15 }
    );

    cardRefs.current.forEach((el) => el && observer.observe(el));

    return () => observer.disconnect();
  }, [paginatedTools, viewMode, currentPage]);

  // Auto-scroll functionality
  useEffect(() => {
    // Clear any existing interval
    if (autoScrollIntervalRef.current) {
      clearInterval(autoScrollIntervalRef.current);
      autoScrollIntervalRef.current = null;
    }

    // Don't auto-scroll if paused or if search is active
    if (isAutoScrollPaused || searchQuery) {
      return;
    }

    if (viewMode === "grid") {
      // Auto-pagination for grid view - change page every 5 seconds
      // Only cycle through first 3 pages (0, 1, 2)
      autoScrollIntervalRef.current = setInterval(() => {
        const nextPage = currentPage + 1;
        // Loop back to first page when reaching page 3 (or if we're beyond the max pages)
        if (nextPage >= Math.min(maxAutoScrollPages, totalPages)) {
          setCurrentPage(0);
        } else {
          setCurrentPage(nextPage);
        }
      }, 4000); // 5 seconds per page
    } else if (viewMode === "list" && listContainerRef.current) {
      // Auto-scroll for list view - smooth continuous scroll
      const container = listContainerRef.current;
      let scrollPosition = 0;
      const scrollSpeed = 1; // pixels per interval
      const scrollInterval = 50; // milliseconds

      autoScrollIntervalRef.current = setInterval(() => {
        if (!listContainerRef.current) return;
        
        scrollPosition += scrollSpeed;
        
        // Check if we've reached the bottom
        const maxScroll = container.scrollHeight - container.clientHeight;
        if (scrollPosition >= maxScroll) {
          scrollPosition = 0; // Loop back to top
        }
        
        container.scrollTop = scrollPosition;
      }, scrollInterval);
    }

    return () => {
      if (autoScrollIntervalRef.current) {
        clearInterval(autoScrollIntervalRef.current);
        autoScrollIntervalRef.current = null;
      }
    };
  }, [viewMode, isAutoScrollPaused, searchQuery, totalPages, maxAutoScrollPages, currentPage, setCurrentPage]);

  return (
    <>
      <DashboardLayout
        title="COMMAND CENTER"
        description="Access classified AI operations and intelligence tools for strategic missions."
      >
        {/* Disclaimer Modal */}
        {showDisclaimer && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
            <div className="bg-white dark:bg-army-forest/95 rounded-lg shadow-2xl max-w-md w-full mx-4 p-6 border-2 border-army-olive dash-zoom-in">
              <h2 className="text-2xl font-bold text-army-olive dark:text-army-arcade-yellow mb-4">
                Disclaimer
              </h2>
              <div className="text-gray-700 dark:text-gray-200 mb-6 space-y-2">
                <p>
                  This system is provided for authorized military personnel
                  only. By proceeding, you acknowledge that:
                </p>
                <ul className="list-disc list-inside space-y-1 ml-2">
                  <li>
                    This platform is powered by an AI chatbot. The responses
                    generated are for informational purposes only and may not
                    always be accurate, complete, or up-to-date.
                  </li>
                  <li>
                    Please exercise your own judgment and due diligence before
                    acting on any information provided by the AI.
                  </li>
                  <li>
                    By clicking I Understand, you acknowledge and accept these
                    terms.
                  </li>
                </ul>
              </div>
              <div className="flex justify-end">
                <Button
                  onClick={handleAcceptDisclaimer}
                  className="bg-army-olive hover:bg-army-olive/90 text-white px-6 py-2"
                >
                  Yes, I Understand
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Feedback Modal */}
        <FeedbackModal
          isOpen={showFeedbackModal}
          onClose={handleFeedbackClose}
          trigger="disclaimer"
        />

        <div className="space-y-4">
          {/* Fallback notification when videos took too long */}
          {showFallbackBanner && (
            <div className="flex items-center justify-center gap-3 px-4 py-2.5 rounded-lg bg-amber-500/15 dark:bg-amber-400/20 border border-amber-500/30 text-sm text-amber-800 dark:text-amber-200 dash-fade-in">
              <span>Switched to list view — videos were taking too long to load.</span>
              <Button
                size="sm"
                variant="outline"
                onClick={() => { setViewMode("grid"); setVideoFailCount(0); setShowFallbackBanner(false); }}
                className="text-xs h-7 px-3 border-amber-500/40 text-amber-800 dark:text-amber-200"
              >
                Retry Grid View
              </Button>
              <button onClick={() => setShowFallbackBanner(false)} className="text-amber-600 dark:text-amber-400 hover:opacity-70 text-lg leading-none">&times;</button>
            </div>
          )}

          {/* Flash Updates Banner */}
          {messages.length > 0 && (
            <div className="w-full flex justify-center relative" ref={bannerRef}>
              <div
                className="max-w-3xl w-full overflow-hidden relative border-2 border-army-olive dark:border-army-arcade-yellow bg-gradient-to-r from-army-olive/20 via-army-olive/15 to-army-olive/20 dark:from-army-arcade-yellow/30 dark:via-army-gold/20 dark:to-army-arcade-yellow/30 rounded-lg px-4 py-3 dash-fade-in shadow-lg dark:shadow-army-arcade-yellow/20 cursor-pointer"

              >
                <div className="flex items-center gap-4 overflow-hidden">
                  <div className="flex items-center gap-4 animate-scroll-continuous whitespace-nowrap">
                    {messages.map((message, index) => (
                      <span
                        key={message.id}
                        className="text-sm md:text-base text-army-olive dark:text-army-arcade-yellow font-bold tracking-wide inline-block"
                      >
                        {message.text}
                        {index < messages.length - 1 && (
                          <span className="mx-4 text-army-olive/50 dark:text-army-arcade-yellow/50">•</span>
                        )}
                      </span>
                    ))}
                    {/* Duplicate for seamless loop */}
                    {messages.map((message, index) => (
                      <span
                        key={`${message.id}-dup`}
                        className="text-sm md:text-base text-army-olive dark:text-army-arcade-yellow font-bold tracking-wide inline-block"
                      >
                        {message.text}
                        {index < messages.length - 1 && (
                          <span className="mx-4 text-army-olive/50 dark:text-army-arcade-yellow/50">•</span>
                        )}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              {/* Messages Modal */}
              {showMessagesModal && (
                <div
                  className="absolute top-full left-1/2 transform -translate-x-1/2 mt-2 z-50 w-full max-w-3xl"
                  onMouseEnter={() => setShowMessagesModal(true)}
                  onMouseLeave={() => setShowMessagesModal(false)}
                >
                  <div className="bg-white dark:bg-army-forest/95 border-2 border-army-olive dark:border-army-arcade-yellow rounded-lg shadow-2xl overflow-hidden dash-zoom-in">
                    <div className="bg-gradient-to-r from-army-olive/20 via-army-olive/15 to-army-olive/20 dark:from-army-arcade-yellow/30 dark:via-army-gold/20 dark:to-army-arcade-yellow/30 px-4 py-3 border-b-2 border-army-olive/30 dark:border-army-arcade-yellow/30">
                      <h3 className="text-lg font-bold text-army-olive dark:text-army-arcade-yellow">
                        Flash Updates ({messages.length})
                      </h3>
                    </div>
                    <div className="max-h-96 overflow-y-auto custom-scrollbar p-4 space-y-3">
                      {messages.map((message) => (
                        <div
                          key={message.id}
                          className="p-3 rounded-lg border bg-army-olive/5 dark:bg-army-olive/10 border-army-olive/30 dark:border-army-olive/30 transition-all duration-200"
                        >
                          <p className="text-sm md:text-base text-army-olive dark:text-army-arcade-yellow font-medium leading-relaxed">
                            {message.text}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* No Results */}
          {searchQuery && filteredTools.length === 0 && (
            <div className="flex flex-col items-center justify-center py-12 army-card rounded-lg dash-fade-in">
              <Search className="h-12 w-12 text-army-olive dark:text-black mb-4" />
              <h3 className="text-lg font-medium mb-1 text-army-olive dark:text-black">
                Mission Not Found
              </h3>
              <p className="text-army-olive dark:text-black">
                Try different search parameters for your operation
              </p>
              <button onClick={() => { router.push("/dashboard"); setSearchQuery("") }} className="bg-army-olive hover:bg-army-olive/90 text-white px-6 py-2 rounded-lg">Go Back</button>
            </div>
          )}

          {/* Tools Grid */}
          {filteredTools.length > 0 && (
            <div className="space-y-6">
              {/* Header */}
              <div className="flex items-center justify-between">
                {(totalHits !== null || todayHits !== null) && (
                  <div className="flex items-center gap-3">
                    {totalHits !== null && (
                      <div className="flex items-center gap-2 bg-gradient-to-r from-army-olive/20 to-army-forest/20 dark:from-army-olive/30 dark:to-army-forest/30 px-4 py-2 rounded-lg border-2 border-army-olive/30 dark:border-army-olive/50 shadow-md whitespace-nowrap">
                        <Users className="size-3 text-army-olive dark:text-black" />
                        <div className="flex gap-2 items-center">
                          <span className="text-sm text-army-olive/70 dark:text-black/70 font-medium tracking-wide">
                            Total Hits -
                          </span>
                          <span className="text-sm font-bold text-army-olive dark:text-black tabular-nums">
                            {totalHits}
                          </span>
                        </div>
                      </div>
                    )}
                    {todayHits !== null && (
                      <div className="flex items-center gap-2 bg-gradient-to-r from-army-olive/20 to-army-forest/20 dark:from-army-olive/30 dark:to-army-forest/30 px-4 py-2 rounded-lg border-2 border-army-olive/30 dark:border-army-olive/50 shadow-md whitespace-nowrap">
                        <Users className="size-3 text-army-olive dark:text-black" />
                        <div className="flex gap-2 items-center">
                          <span className="text-sm text-army-olive/70 dark:text-black/70 font-medium tracking-wide">
                            Today&apos;s Hits -
                          </span>
                          <span className="text-sm font-bold text-army-olive dark:text-black tabular-nums">
                            {todayHits}
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Pagination */}
                {viewMode === "grid" && totalPages > 1 && (
                  <div className="flex items-center gap-3">
                    <Button
                      variant="default"
                      onClick={() => setCurrentPage(Math.max(0, currentPage - 1))}
                      disabled={currentPage === 0}
                      className="
        bg-army-olive hover:bg-army-olive/90 text-white
        shadow-lg hover:shadow-xl transition-all duration-200
        disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:bg-army-olive
        h-10 px-4 flex items-center justify-center
        text-xs font-semibold whitespace-nowrap
      "
                    >
                      Prev
                    </Button>
                    <div className="flex items-center gap-2 px-4 py-2 bg-white/90 dark:bg-army-forest/30 rounded-lg shadow-md border border-army-olive/20">
                      {Array.from({ length: Math.min(maxAutoScrollPages, totalPages) }).map((_, index) => (
                        <button
                          key={index}
                          onClick={() => setCurrentPage(index)}
                          className={`min-w-8 h-8 px-2 flex items-center justify-center rounded-full text-xs font-semibold transition-all duration-200 ${index === currentPage
                            ? "bg-army-olive text-white dark:bg-army-arcade-yellow dark:text-black shadow-lg"
                            : "bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-100 hover:bg-army-olive/60 hover:text-white"

                            }`}
                        > {index + 1}</button>
                      ))}
                    </div>
                    <Button
                      variant="default"
                      onClick={() =>
                        setCurrentPage(Math.min(Math.min(maxAutoScrollPages, totalPages) - 1, currentPage + 1))
                      }
                      disabled={currentPage >= Math.min(maxAutoScrollPages, totalPages) - 1}
                      className="
        bg-army-olive hover:bg-army-olive/90 text-white
        shadow-lg hover:shadow-xl transition-all duration-200
        disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:bg-army-olive
        h-10 px-4 flex items-center justify-center
        text-xs font-semibold whitespace-nowrap
      "
                    >
                      Next
                    </Button>
                  </div>
                )}

                <div className="flex items-center gap-3">

                  <div className="flex items-center gap-1 bg-muted/50 dark:bg-army-olive/20 p-1 rounded-lg">
                    {/* Search bar is here now */}
                    <div className="flex justify-center dash-fade-up">
                      <div className="relative w-full max-w-2xl">
                        <Search className="absolute left-4 top-1/2 transform -translate-y-1/2 text-army-olive dark:text-black h-5 w-5 z-50" />
                        <Input
                          className="pl-12 pr-4 py-4 text-lg w-full border-2 border-army-olive/50 dark:border-army-olive/70 focus:border-army-olive dark:focus:border-army-olive bg-background/95 dark:bg-army-olive/30 backdrop-blur-sm rounded-xl shadow-lg font-medium dark:text-black placeholder:dark:text-black/70 text-center"
                          placeholder="Search intelligence tools..."
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                        />
                        <div className="absolute inset-x-0 bottom-0 h-1 bg-gradient-to-r from-transparent via-army-olive/50 to-transparent rounded-b-xl" />
                      </div>
                    </div>

                    <Button
                      variant={viewMode === "grid" ? "default" : "ghost"}
                      size="sm"
                      onClick={() => { setViewMode("grid"); setVideoFailCount(0); setShowFallbackBanner(false); }}
                      className={`h-8 w-8 p-0 ${viewMode === "grid" ? "dark:text-black" : ""}`}
                      title="Grid View"
                    >
                      <LayoutGrid className="h-4 w-4" />
                    </Button>
                    <Button
                      variant={viewMode === "list" ? "default" : "ghost"}
                      size="sm"
                      onClick={() => setViewMode("list")}
                      className={`h-8 w-8 p-0 ${viewMode === "list" ? "dark:text-black" : ""}`}
                      title="List View"
                    >
                      <List className="h-4 w-4" />
                    </Button>
                  </div>
                </div>

              </div>

              {/* List View */}
              {viewMode === "list" ? (
                <div 
                  ref={listContainerRef}
                  className="max-h-[calc(100vh-280px)] overflow-y-auto custom-scrollbar space-y-2 pr-2"
                >
                  {filteredTools.map((tool, index) => {
                    const Icon = iconMap[tool.iconName] || MessageSquare;
                    return (
                      <div
                        key={index}
                        className="bg-army-olive/10 dark:bg-army-olive/30 hover:bg-army-olive/20 dark:hover:bg-army-olive/40 rounded-lg p-4 flex items-center justify-between border border-army-olive/20 transition-all duration-200 dash-fade-in"
                        style={{ animationDelay: `${index * 50}ms` }}
                        onMouseEnter={() => setIsAutoScrollPaused(true)}
                        onMouseLeave={() => setIsAutoScrollPaused(false)}
                      >
                        <div className="flex items-center gap-3">
                          <div className="w-10 h-10 rounded-lg bg-army-olive/20 dark:bg-army-olive/40 flex items-center justify-center">
                            <Icon className="h-5 w-5 text-army-olive dark:text-black" />
                          </div>
                          <h3 className="text-base font-semibold text-army-olive dark:text-black pt-2">
                            {tool.title}
                          </h3>
                          <p className="text-sm text-muted-foreground hidden md:block">
                            {tool.description}
                          </p>
                        </div>
                        {tool.path.includes('jigyasa.army.mil') ? (
                          <Button
                            onClick={handleJigyasaClick}
                            size="sm"
                            className="bg-army-olive hover:bg-army-olive/90 text-white dark:text-black"
                          >
                            Launch
                          </Button>
                        ) : (
                          <Button
                            asChild
                            size="sm"
                            className="bg-army-olive hover:bg-army-olive/90 text-white dark:text-black"
                          >
                            <Link href={tool.path}>Launch</Link>
                          </Button>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : (
                /* Grid View */
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6 page-transition">
                  {paginatedTools.map((tool, index) => {
                    const Icon = iconMap[tool.iconName] || MessageSquare;
                    const globalIndex = currentPage * toolsPerPage + index;
                    const isHovered = hoveredCard === globalIndex;

                    return (
                      <div
                        key={globalIndex}
                        data-index={globalIndex}
                        ref={(el) => {
                          cardRefs.current[globalIndex] = el;
                        }}
                        className="h-full transform transition-transform duration-300 hover:-translate-y-1 hover:scale-[1.02] dash-slide-in"
                        style={{ animationDelay: `${index * 80}ms` }}
                        onMouseEnter={() =>
                          handleCardHover(globalIndex, tool.path)
                        }
                        onMouseLeave={handleCardLeave}
                      >
                        <Card
                          className={`group ${tool.color} border-2 hover:shadow-xl transition-shadow duration-300 overflow-hidden h-full relative min-h-[300px] md:min-h-[320px] flex flex-col`}
                        >
                          <VideoBackground
                            isVisible={visibleVideos[globalIndex] ?? false}
                            videoSrc={tool.videoSrc}
                            onLoadTimeout={handleVideoLoadTimeout}
                            cardIndex={globalIndex}
                          />
                          <div className="absolute top-0 left-0 w-full h-1 rank-stripes opacity-60 z-10" />

                          <CardHeader className="relative z-20 p-4 space-y-3">
                            <div className="absolute inset-0 bg-gradient-to-br from-black/45 via-black/25 to-black/10 h-[120%]" />
                            <div className="absolute inset-0 rounded-t-lg" />

                            <div className="relative flex items-start gap-3">
                              <div className="relative flex-shrink-0 w-10 h-10 army-badge rounded-lg flex items-center justify-center shadow-lg border border-white/20">
                                <Icon className="h-5 w-5 text-white drop-shadow-lg" />
                                <div className="absolute inset-0 bg-gradient-to-br from-white/15 to-transparent rounded-lg" />
                              </div>

                              <div className="flex-1 min-w-0 space-y-1">
                                <CardTitle className="text-2xl font-bold text-white font-serif drop-shadow-[0_2px_4px_rgba(0,0,0,0.8)] leading-tight truncate text-shadow-lg">
                                  {tool.title}
                                </CardTitle>
                                <div
                                  className="h-0.5 bg-gradient-to-r from-army-arcade-yellow to-army-gold rounded-full shadow-sm transition-all duration-500"
                                  style={{
                                    width: isHovered ? 48 : 0,
                                    opacity: isHovered ? 1 : 0,
                                  }}
                                />
                              </div>
                            </div>

                            <CardDescription className="relative text-sm text-gray-100 leading-snug drop-shadow-[0_1px_3px_rgba(0,0,0,0.8)] font-medium line-clamp-2">
                              {tool.description}
                            </CardDescription>

                            {tool.features && (
                              <div className="relative space-y-2 bg-white/20 text-white font-medium text-sm shadow-sm hover:shadow-md transition-shadow duration-200 border border-white/30 hover:border-white/50 rounded-lg w-max px-3 py-2">
                                <h4 className="text-xs font-bold text-white/90 uppercase tracking-wider drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]">
                                  Key Features
                                </h4>
                                <div className="grid grid-cols-1 gap-y-1.5">
                                  {tool.features
                                    .slice(0, 4)
                                    .map((feature, idx) => (
                                      <div
                                        key={idx}
                                        className="flex items-center gap-2 group"
                                      >
                                        <div className="w-1 h-1 bg-gradient-to-r from-army-arcade-yellow to-army-gold rounded-full flex-shrink-0 group-hover:scale-150 transition-transform" />
                                        <span className="text-xs text-gray-200 drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)] font-medium truncate whitespace-nowrap group-hover:text-white transition-colors">
                                          {feature}
                                        </span>
                                      </div>
                                    ))}
                                </div>
                              </div>
                            )}
                          </CardHeader>

                          <CardFooter className="relative z-20 p-4 pt-0 mt-auto">
                            <div className="absolute inset-0 bg-gradient-to-t from-black/55 via-black/15 to-transparent rounded-b-lg" />
                            <div className="absolute inset-0 bg-white/5 rounded-b-lg" />

                            <div className="w-full relative">
                              {tool.path.includes('jigyasa.army.mil') ? (
                                <Button
                                  onClick={handleJigyasaClick}
                                  className="w-full h-10 bg-white/5 hover:bg-white/10 text-white font-medium text-sm shadow-sm hover:shadow-md transition-all duration-200 border border-white/30 hover:border-white/50 rounded-lg flex items-center justify-center gap-2 group"
                                >
                                  <span className="drop-shadow-lg">Launch</span>
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    width="16"
                                    height="16"
                                    viewBox="0 0 24 24"
                                    fill="none"
                                    stroke="currentColor"
                                    strokeWidth="2.5"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    className="drop-shadow-lg transition-transform group-hover:translate-x-1"
                                  >
                                    <path d="M5 12h14" />
                                    <path d="m12 5 7 7-7 7" />
                                  </svg>
                                </Button>
                              ) : (
                                <Button
                                  asChild
                                  className="w-full h-10 bg-white/5 hover:bg-white/10 text-white font-medium text-sm shadow-sm hover:shadow-md transition-all duration-200 border border-white/30 hover:border-white/50 rounded-lg"
                                >
                                  <Link
                                    href={tool.path}
                                    prefetch={true}
                                    className="flex items-center justify-center gap-2 group"
                                  >
                                    <span className="drop-shadow-lg">Launch</span>
                                    <svg
                                      xmlns="http://www.w3.org/2000/svg"
                                      width="16"
                                      height="16"
                                      viewBox="0 0 24 24"
                                      fill="none"
                                      stroke="currentColor"
                                      strokeWidth="2.5"
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      className="drop-shadow-lg transition-transform group-hover:translate-x-1"
                                    >
                                      <path d="M5 12h14" />
                                      <path d="m12 5 7 7-7 7" />
                                    </svg>
                                  </Link>
                                </Button>
                              )}
                            </div>
                          </CardFooter>
                        </Card>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </DashboardLayout>
      <style jsx global>{`
        .dash-fade-up {
          animation: dashFadeUp 0.45s ease-out both;
        }

        .dash-slide-in {
          animation: dashSlideIn 0.6s cubic-bezier(0.22, 1, 0.36, 1) both;
        }

        .dash-fade-in {
          animation: dashFadeIn 0.35s ease-out both;
        }

        .dash-zoom-in {
          animation: dashZoomIn 0.35s ease-out both;
        }

        .page-transition {
          animation: pageSlide 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
        }

        @keyframes dashFadeUp {
          from {
            opacity: 0;
            transform: translateY(12px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
          }
        }

        @keyframes dashSlideIn {
          from {
            opacity: 0;
            transform: translateX(-30px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }

        @keyframes pageSlide {
          from {
            opacity: 0;
            transform: translateX(40px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }

        @keyframes dashFadeIn {
          from {
            opacity: 0;
          }
          to {
            opacity: 1;
          }
        }

        @keyframes dashZoomIn {
          from {
            opacity: 0;
            transform: scale(0.97);
          }
          to {
            opacity: 1;
            transform: scale(1);
          }
        }

        .animate-scroll-continuous {
          animation: scrollContinuous 30s linear infinite;
        }

        @keyframes scrollContinuous {
          0% {
            transform: translateX(0);
          }
          100% {
            transform: translateX(-50%);
          }
        }
      `}</style>
    </>
  );
};

export default Dashboard;