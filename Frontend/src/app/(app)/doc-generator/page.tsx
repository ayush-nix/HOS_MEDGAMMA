'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { FileText, MessageSquare, Plus, Download, Upload, ZoomIn, ZoomOut } from 'lucide-react';
import { useToast } from '@/Hooks/useToast';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import QuestionInterface from '@/Components/UI/QuestionInterface';
import DocGeneratorChatHistory from '@/Components/UI/DocGeneratorChatHistory';
import { Input } from '@/Components/UI/Input';
import { Label } from '@/Components/UI/Label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/Components/UI/Selects';
import axios from 'axios';
import {
  getGeneratedDOC,
  startSocSession,
  startServiceLetterSession,
  serviceLetterChat,
  generateServiceLetter,
  startSocSimpleSession,
  socSimpleChat,
  generateSocSimple,
  saveSenderInfo,
  getLatestSenderInfo,
  uploadReplyLetter,
  uploadAdditionalReplyLetter,
  replyLetterChat,
  generateReplyLetter,
  wordToPdf,
} from '@/lib/constants';
import { useRouter } from 'next/navigation';
import { sessionLoggedOut } from '@/lib/utils';
import type { ChatMessage, UploadedFile } from '@/lib/stores/docGeneratorStore';
import { useDocGeneratorStore } from '@/lib/stores/docGeneratorStore';
import ChatDownload from '@/Components/UI/ChatDownload';
import { clampTextInput, validateUploadLimit } from '@/lib/utilityHelpers';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

const DocumentGenerator = () => {
  const { toast } = useToast();
  const router = useRouter();
  const [currentQuestion, setCurrentQuestion] = useState('');
  const isInitialLoad = useRef(true);

  const MAX_QUERY_CHARS = 2000;
  const MAX_DOC_BYTES = 20 * 1024 * 1024;
  const REPLY_LETTER_EXTENSIONS = ['.pdf', '.docx'];
  const SENDER_LIMITS = {
    name: 64,
    rank: 64,
    appointment: 128,
    phone: 20,
    address: 200,
  };

  const [pdfPreviewUrl, setPdfPreviewUrl] = useState<string | null>(null);
  const [numPages, setNumPages] = useState<number>(0);
  const [isConvertingPdf, setIsConvertingPdf] = useState(false);
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const pdfContainerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState<number>(0);

  const [documentType, setDocumentType] = useState<'soc' | 'service-letter' | 'soc-simple' | 'reply-letter'>('service-letter');
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [generatedFileUrl, setGeneratedFileUrl] = useState<string | null>(null);
  const [generatedFileName, setGeneratedFileName] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Reply letter state
  const [isUploadingReplyLetter, setIsUploadingReplyLetter] = useState(false);
  const replyLetterFileRef = useRef<HTMLInputElement>(null);

  // Use Zustand store for chat history and sessions
  const {
    chatHistories,
    sessions,
    setChatHistory,
    addChatMessage,
    removeChatMessage,
    clearChatHistory,
    setSession,
  } = useDocGeneratorStore();

  // Get current document type's chat history and session
  const chatHistory = chatHistories[documentType];

  // Sender info form state
  const [senderInfo, setSenderInfo] = useState({
    name: '',
    rank: '',
    appointment: '',
    phone_number: '',
    address: '',
  });
  const [isSavingSenderInfo, setIsSavingSenderInfo] = useState(false);
  const [isSenderInfoComplete, setIsSenderInfoComplete] = useState(false);
  const [isSenderInfoSavedInDB, setIsSenderInfoSavedInDB] = useState(false);

  // Check if sender info is complete (all fields filled)
  const checkSenderInfoComplete = () => {
    const complete =
      senderInfo.name.trim() !== '' &&
      senderInfo.rank.trim() !== '' &&
      senderInfo.appointment.trim() !== '' &&
      senderInfo.phone_number.trim() !== '' &&
      senderInfo.address.trim() !== '';
    setIsSenderInfoComplete(complete);
    return complete;
  };

  useEffect(() => {
    if (documentType === 'service-letter') {
      checkSenderInfoComplete();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [senderInfo, documentType]);

  useEffect(() => {
    if (isInitialLoad.current) {
      toast({
        title: 'Welcome to Document Generator',
        description: 'Start typing to generate your document',
      });

      isInitialLoad.current = false;
    }
  }, [toast]);

  useEffect(() => {
    // Chat history is automatically available from store via chatHistory variable
    // No need to manually load it

    // Only initialize if we don't have a session and we're not in the middle of resetting
    if (
      documentType === 'service-letter' &&
      !sessions['service-letter'] &&
      chatHistory.length === 0
    ) {
      initializeServiceLetterSession();
      loadSenderInfo();
    } else if (documentType === 'service-letter') {
      // Always reload sender info when switching to service-letter to check DB status
      loadSenderInfo();
    } else if (documentType === 'reply-letter') {
      // Reply letter: load sender info and wait for file upload
      loadSenderInfo();
    } else if (
      documentType === 'soc-simple' &&
      !sessions['soc-simple'] &&
      chatHistory.length === 0
    ) {
      initializeSocSimpleSession();
    } else if (
      documentType === 'soc' &&
      !sessions['soc'] &&
      chatHistory.length === 0
    ) {
      initializeSocSession();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [documentType]);

  const loadSenderInfo = async () => {
    try {
      const response = await axios.get(getLatestSenderInfo, { withCredentials: true });
      if (response.data && !response.data.error) {
        const loadedInfo = {
          name: response.data.name || '',
          rank: response.data.rank || '',
          appointment: response.data.appointment || '',
          phone_number: response.data.phone_number || '',
          address: Array.isArray(response.data.address)
            ? response.data.address.join('\n')
            : response.data.address || '',
        };
        setSenderInfo(loadedInfo);
        // Check if complete after loading
        const complete =
          loadedInfo.name.trim() !== '' &&
          loadedInfo.rank.trim() !== '' &&
          loadedInfo.appointment.trim() !== '' &&
          loadedInfo.phone_number.trim() !== '' &&
          loadedInfo.address.trim() !== '';
        setIsSenderInfoComplete(complete);
        setIsSenderInfoSavedInDB(complete); // If loaded from DB, it's saved
      } else {
        setIsSenderInfoComplete(false);
        setIsSenderInfoSavedInDB(false);
      }
    } catch {
      // No existing sender info, that's okay
      // console.log('No existing sender info found');
      setIsSenderInfoComplete(false);
      setIsSenderInfoSavedInDB(false);
    }
  };

  const handleSaveSenderInfo = async (e: React.FormEvent) => {
    e.preventDefault();

    // Only allow save if all fields are filled
    if (!checkSenderInfoComplete()) {
      toast({
        title: 'Incomplete Information',
        description: 'Please fill in all fields before saving.',
        variant: 'destructive',
      });
      return;
    }

    setIsSavingSenderInfo(true);

    try {
      const formData = new FormData();
      formData.append('name', senderInfo.name);
      formData.append('rank', senderInfo.rank);
      formData.append('appointment', senderInfo.appointment);
      formData.append('phone_number', senderInfo.phone_number);
      formData.append('address', senderInfo.address);

      await axios.post(saveSenderInfo, formData, {
        withCredentials: true,
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      toast({
        title: 'Success',
        description: 'Sender information saved successfully!',
      });
      // Mark as saved in DB after successful save
      setIsSenderInfoSavedInDB(true);
      // Re-check completeness after saving
      checkSenderInfoComplete();
    } catch (error: unknown) {
      const err = error as { response?: { data?: { error?: string } } };
      console.error('Error saving sender info:', error);
      toast({
        title: 'Error',
        description: err.response?.data?.error || 'Failed to save sender information',
        variant: 'destructive',
      });
      setIsSenderInfoSavedInDB(false);
    } finally {
      setIsSavingSenderInfo(false);
    }
  };

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const _handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    const newFile: UploadedFile = {
      id: Date.now().toString() + Math.random().toString(36).substring(2, 11),
      file,
      uploadedAt: new Date(),
      isProcessing: false,
    };
    setUploadedFile(newFile);

    toast({
      title: 'Document uploaded',
      description: `${file.name} is ready for processing`,
    });
  };

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const _handleRemoveFile = () => {
    setUploadedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
    toast({
      title: 'Document removed',
      description: 'File has been removed from the session',
    });
  };

  const initializeServiceLetterSession = async () => {
    try {
      const response = await axios.post(startServiceLetterSession, {}, { withCredentials: true });
      const data = response.data;

      // Update session in store
      setSession('service-letter', data.session_id);

      // Add initial message and first question together
      const initialMessage: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: data.message,
        timestamp: new Date(),
      };

      // Get the first question from the response
      const firstQuestion: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: 'answer',
        content:
          data.next_questions && data.next_questions.length > 0
            ? data.next_questions[0]
            : 'Please provide the details for your service letter.',
        timestamp: new Date(),
      };

      setChatHistory('service-letter', [initialMessage, firstQuestion]);

      toast({
        title: 'Service Letter Session Started',
        description: 'Please answer the questions to generate your service letter',
      });
    } catch (error) {
      console.error('Error starting service letter session:', error);
      toast({
        title: 'Error',
        description: 'Failed to start service letter session',
        variant: 'destructive',
      });
    }
  };

  const initializeSocSimpleSession = async () => {
    try {
      const response = await axios.post(startSocSimpleSession, {}, { withCredentials: true });
      const data = response.data;

      // Update session in store
      setSession('soc-simple', data.session_id);

      // Add initial message and first question together
      const initialMessage: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: data.message,
        timestamp: new Date(),
      };

      // Get the first question from the response
      const firstQuestion: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: 'answer',
        content:
          data.next_questions && data.next_questions.length > 0
            ? data.next_questions[0]
            : 'What is the title/subject of this SOC document?',
        timestamp: new Date(),
      };

      setChatHistory('soc-simple', [initialMessage, firstQuestion]);

      toast({
        title: 'SOC Session Started',
        description: 'Please answer the questions to generate your SOC document',
      });
    } catch (error) {
      console.error('Error starting SOC Simple session:', error);
      toast({
        title: 'Error',
        description: 'Failed to start SOC session',
        variant: 'destructive',
      });
    }
  };

  const initializeSocSession = async () => {
    try {
      const response = await axios.post(startSocSession, {}, { withCredentials: true });
      const data = response.data;

      // Update session in store
      setSession('soc', data.session_id);

      // Add initial message and first question together
      const initialMessage: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: data.message,
        timestamp: new Date(),
      };

      // Get the first question from the response
      const firstQuestion: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: 'answer',
        content:
          data.next_questions && data.next_questions.length > 0
            ? data.next_questions[0]
            : 'Please provide the initial information or details for your Statement of Case.',
        timestamp: new Date(),
      };

      setChatHistory('soc', [initialMessage, firstQuestion]);

      toast({
        title: 'SOC for Procurement Session Started',
        description: 'Please provide the details to generate your SOC document',
      });
    } catch (error) {
      console.error('Error starting SOC session:', error);
      toast({
        title: 'Error',
        description: 'Failed to start SOC session',
        variant: 'destructive',
      });
    }
  };

  const handleServiceLetterChat = async (message: string) => {
    const currentSessionId = sessions['service-letter'];
    if (!currentSessionId || !message.trim()) return;

    // Block chat if sender info is not saved in DB
    if (!isSenderInfoSavedInDB) {
      toast({
        title: 'Sender Information Required',
        description: 'Please save your sender information in the sidebar before chatting.',
        variant: 'destructive',
      });
      return;
    }

    const questionMessage: ChatMessage = {
      id: Date.now().toString(),
      type: 'question',
      content: message,
      timestamp: new Date(),
    };
    addChatMessage('service-letter', questionMessage);

    const loadingMessage: ChatMessage = {
      id: (Date.now() + 0.5).toString(),
      type: 'answer',
      content: '',
      timestamp: new Date(),
      loading: true,
    };
    addChatMessage('service-letter', loadingMessage);

    try {
      const response = await axios.post(
        serviceLetterChat,
        {
          message: message,
          session_id: currentSessionId,
        },
        { withCredentials: true }
      );

      const data = response.data;

      removeChatMessage('service-letter', loadingMessage.id);

      // Check if the response indicates sender info is missing
      if (data.message && data.message.includes('Please fill in your sender information')) {
        const errorMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.message,
          timestamp: new Date(),
        };
        addChatMessage('service-letter', errorMessage);
        toast({
          title: 'Sender Information Required',
          description: 'Please fill in your sender information in the sidebar before chatting.',
          variant: 'destructive',
        });
        setCurrentQuestion('');
        return;
      }

      if (data.is_complete) {
        // Check if this is a regeneration (letter was already generated)
        const isRegeneration = !!generatedFileUrl;

        const completeMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: isRegeneration ? 'Got it! Regenerating your service letter with the updates...' : 'All information collected! Generating your service letter...',
          timestamp: new Date(),
          loading: isRegeneration,
        };
        addChatMessage('service-letter', completeMessage);

        await generateServiceLetterDocument();

        // Remove the loading message if it was a regeneration
        if (isRegeneration) {
          removeChatMessage('service-letter', completeMessage.id);
        }
      } else if (data.next_questions && data.next_questions.length > 0) {
        const nextQuestionMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.next_questions[0],
          timestamp: new Date(),
        };
        addChatMessage('service-letter', nextQuestionMessage);
      } else if (data.message) {
        const responseMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.message,
          timestamp: new Date(),
        };
        addChatMessage('service-letter', responseMessage);
      }

      setCurrentQuestion('');
    } catch (error) {
      removeChatMessage('service-letter', loadingMessage.id);
      console.error('Error in service letter chat:', error);
      toast({
        title: 'Error',
        description: 'Failed to process your message',
        variant: 'destructive',
      });
    }
  };

  const handleSocSimpleChat = async (message: string) => {
    const currentSessionId = sessions['soc-simple'];
    if (!currentSessionId || !message.trim()) return;

    const questionMessage: ChatMessage = {
      id: Date.now().toString(),
      type: 'question',
      content: message,
      timestamp: new Date(),
    };
    addChatMessage('soc-simple', questionMessage);

    const loadingMessage: ChatMessage = {
      id: (Date.now() + 0.5).toString(),
      type: 'answer',
      content: '',
      timestamp: new Date(),
      loading: true,
    };
    addChatMessage('soc-simple', loadingMessage);

    try {
      const response = await axios.post(
        socSimpleChat,
        {
          message: message,
          session_id: currentSessionId,
        },
        { withCredentials: true }
      );

      const data = response.data;

      removeChatMessage('soc-simple', loadingMessage.id);

      if (data.is_complete) {
        const completeMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: 'All information collected! Generating your SOC document...',
          timestamp: new Date(),
        };
        addChatMessage('soc-simple', completeMessage);

        await generateSocSimpleDocument();
      } else if (data.next_questions && data.next_questions.length > 0) {
        const nextQuestionMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.next_questions[0],
          timestamp: new Date(),
        };
        addChatMessage('soc-simple', nextQuestionMessage);
      }

      setCurrentQuestion('');
    } catch (error) {
      removeChatMessage('soc-simple', loadingMessage.id);
      console.error('Error in SOC Simple chat:', error);
      toast({
        title: 'Error',
        description: 'Failed to process your message',
        variant: 'destructive',
      });
    }
  };

  const generateServiceLetterDocument = async () => {
    const currentSessionId = sessions['service-letter'];
    if (!currentSessionId) return;

    try {
      setIsGenerating(true);

      const response = await axios.post(
        generateServiceLetter,
        { session_id: currentSessionId },
        {
          withCredentials: true,
          responseType: 'blob',
        }
      );

      const contentType = response.headers['content-type'] || '';
      const contentDisposition = response.headers['content-disposition'];

      let fileName = 'service_letter.docx';
      if (contentDisposition) {
        const fileNameMatch = contentDisposition.match(/filename=([^;]+)/);
        if (fileNameMatch) {
          fileName = fileNameMatch[1].replace(/['"]/g, '');
        }
      }

      const blob = new Blob([response.data], { type: contentType });
      const fileUrl = URL.createObjectURL(blob);

      setGeneratedFileUrl(fileUrl);
      setGeneratedFileName(fileName);

      const successMessage: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: 'Service letter generated successfully! You can preview and download it now.',
        timestamp: new Date(),
        fileUrl: fileUrl,
        fileName: fileName,
        fileType: 'docx',
      };
      addChatMessage('service-letter', successMessage);

      // Add follow-up prompt asking if user wants changes
      const followUpMessage: ChatMessage = {
        id: (Date.now() + 2).toString(),
        type: 'answer',
        content: 'Would you like to make any changes or updates to the letter? You can describe the modifications and I\'ll regenerate it.',
        timestamp: new Date(),
      };
      addChatMessage('service-letter', followUpMessage);

      toast({
        title: 'Document Generated',
        description: 'Your service letter is ready for preview and download',
      });
    } catch (error) {
      console.error('Error generating service letter:', error);
      toast({
        title: 'Generation Error',
        description: 'Failed to generate service letter',
        variant: 'destructive',
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const generateSocSimpleDocument = async () => {
    const currentSessionId = sessions['soc-simple'];
    if (!currentSessionId) return;

    try {
      setIsGenerating(true);

      const response = await axios.post(
        generateSocSimple,
        { session_id: currentSessionId },
        { withCredentials: true, responseType: 'blob' }
      );

      const blob = new Blob([response.data], {
        type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      });
      const fileUrl = URL.createObjectURL(blob);
      const fileName = `SOC_${new Date().toISOString().split('T')[0]}_${Date.now()}.docx`;

      setGeneratedFileUrl(fileUrl);
      setGeneratedFileName(fileName);

      const successMessage: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: 'SOC document generated successfully! You can preview and download it now.',
        timestamp: new Date(),
        fileUrl: fileUrl,
        fileName: fileName,
        fileType: 'docx',
      };
      addChatMessage('soc-simple', successMessage);

      toast({
        title: 'Document Generated',
        description: 'Your SOC document is ready for preview and download',
      });
    } catch (error) {
      console.error('Error generating SOC Simple document:', error);
      toast({
        title: 'Generation Error',
        description: 'Failed to generate SOC document',
        variant: 'destructive',
      });
    } finally {
      setIsGenerating(false);
    }
  };

  // Reply Letter handlers
  const handleReplyLetterUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (!files || files.length === 0) return;

    // Validate all files first
    for (let i = 0; i < files.length; i++) {
      const validation = validateUploadLimit(files[i], MAX_DOC_BYTES, REPLY_LETTER_EXTENSIONS);
      if (!validation.valid) {
        toast({
          title: 'File upload not allowed',
          description: validation.error || 'File upload not allowed.',
          variant: 'destructive',
        });
        if (event.target) {
          event.target.value = '';
        }
        return;
      }
    }

    setIsUploadingReplyLetter(true);

    const existingSessionId = sessions['reply-letter'];
    const isFirstUpload = !existingSessionId;

    if (isFirstUpload) {
      // Switch to reply-letter mode for first upload
      setDocumentType('reply-letter');
      clearChatHistory('reply-letter');
      setSession('reply-letter', null);
      setGeneratedFileUrl(null);
      setGeneratedFileName(null);
    }

    // Add uploading message
    const uploadingMsg: ChatMessage = {
      id: Date.now().toString(),
      type: 'answer',
      content: `Uploading and analyzing ${files.length > 1 ? `${files.length} letters` : `"${files[0].name}"`}...`,
      timestamp: new Date(),
      loading: true,
    };

    if (isFirstUpload) {
      setChatHistory('reply-letter', [uploadingMsg]);
    } else {
      addChatMessage('reply-letter', uploadingMsg);
    }

    try {
      const formData = new FormData();
      if (isFirstUpload) {
        Array.from(files).forEach((file) => formData.append('files', file));
        const response = await axios.post(uploadReplyLetter, formData, {
          withCredentials: true,
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        const data = response.data;
        setSession('reply-letter', data.session_id);
        removeChatMessage('reply-letter', uploadingMsg.id);
        addChatMessage('reply-letter', {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.message,
          timestamp: new Date(),
        });
      } else {
        formData.append('session_id', existingSessionId!);
        Array.from(files).forEach((file) => formData.append('files', file));
        const response = await axios.post(uploadAdditionalReplyLetter, formData, {
          withCredentials: true,
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        const data = response.data;
        removeChatMessage('reply-letter', uploadingMsg.id);
        addChatMessage('reply-letter', {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.message,
          timestamp: new Date(),
        });
      }

      // Remove uploading message if still present
      removeChatMessage('reply-letter', uploadingMsg.id);

      // Add the next question
      const questionMsg: ChatMessage = {
        id: (Date.now() + 100).toString(),
        type: 'answer',
        content: 'What is the file reference number for this reply letter?',
        timestamp: new Date(),
      };
      addChatMessage('reply-letter', questionMsg);

      toast({
        title: files.length > 1 ? 'Letters Analyzed' : 'Letter Analyzed',
        description: `${files.length} letter(s) extracted successfully. Please provide the reply letter details.`,
      });
    } catch (error: unknown) {
      const err = error as { response?: { status?: number; data?: { error?: string } } };
      console.error('Error uploading reply letter:', error);

      removeChatMessage('reply-letter', uploadingMsg.id);

      // If session was lost (404), retry as first upload so user can continue
      if (err.response?.status === 404 && existingSessionId) {
        setSession('reply-letter', null);
        try {
          const formData = new FormData();
          Array.from(files).forEach((file) => formData.append('files', file));
          const response = await axios.post(uploadReplyLetter, formData, {
            withCredentials: true,
            headers: { 'Content-Type': 'multipart/form-data' },
          });
          const data = response.data;
          setSession('reply-letter', data.session_id);
          addChatMessage('reply-letter', {
            id: (Date.now() + 1).toString(),
            type: 'answer',
            content: data.message,
            timestamp: new Date(),
          });
          addChatMessage('reply-letter', {
            id: (Date.now() + 100).toString(),
            type: 'answer',
            content: 'What is the file reference number for this reply letter?',
            timestamp: new Date(),
          });
          toast({
            title: 'Session recovered',
            description: 'Previous session was lost; these letters started a new reply. You can add more or continue.',
          });
        } catch (retryErr) {
          const retryE = retryErr as { response?: { data?: { error?: string } } };
          addChatMessage('reply-letter', {
            id: (Date.now() + 1).toString(),
            type: 'answer',
            content: retryE.response?.data?.error || 'Failed to analyze the uploaded letter. Please try again.',
            timestamp: new Date(),
          });
          toast({
            title: 'Upload Error',
            description: retryE.response?.data?.error || 'Failed to upload and analyze the letter.',
            variant: 'destructive',
          });
        }
        return;
      }

      const errorMsg: ChatMessage = {
        id: (Date.now() + 1).toString(),
        type: 'answer',
        content: err.response?.data?.error || 'Failed to analyze the uploaded letter. Please try again.',
        timestamp: new Date(),
      };
      addChatMessage('reply-letter', errorMsg);

      toast({
        title: 'Upload Error',
        description: err.response?.data?.error || 'Failed to upload and analyze the letter.',
        variant: 'destructive',
      });
    } finally {
      setIsUploadingReplyLetter(false);
      if (replyLetterFileRef.current) {
        replyLetterFileRef.current.value = '';
      }
    }
  };

  const handleReplyLetterChat = async (message: string) => {
    const currentSessionId = sessions['reply-letter'];
    if (!currentSessionId || !message.trim()) return;

    const questionMessage: ChatMessage = {
      id: Date.now().toString(),
      type: 'question',
      content: message,
      timestamp: new Date(),
    };
    addChatMessage('reply-letter', questionMessage);

    const loadingMessage: ChatMessage = {
      id: (Date.now() + 0.5).toString(),
      type: 'answer',
      content: '',
      timestamp: new Date(),
      loading: true,
    };
    addChatMessage('reply-letter', loadingMessage);

    try {
      const response = await axios.post(
        replyLetterChat,
        { message: message, session_id: currentSessionId },
        { withCredentials: true }
      );

      const data = response.data;
      removeChatMessage('reply-letter', loadingMessage.id);

      if (data.is_complete) {
        // Check if this is a regeneration (letter was already generated)
        const isRegeneration = !!generatedFileUrl;

        const completeMsg: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: isRegeneration ? 'Got it! Regenerating your reply letter with the updates...' : 'All information collected! Generating your reply letter...',
          timestamp: new Date(),
          loading: isRegeneration,
        };
        addChatMessage('reply-letter', completeMsg);

        await generateReplyLetterDocument();

        // Remove the loading message if it was a regeneration
        if (isRegeneration) {
          removeChatMessage('reply-letter', completeMsg.id);
        }
      } else if (data.next_questions && data.next_questions.length > 0) {
        const nextQ: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.next_questions[0],
          timestamp: new Date(),
        };
        addChatMessage('reply-letter', nextQ);
      } else if (data.message) {
        const responseMsg: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.message,
          timestamp: new Date(),
        };
        addChatMessage('reply-letter', responseMsg);
      }

      setCurrentQuestion('');
    } catch (error) {
      removeChatMessage('reply-letter', loadingMessage.id);
      console.error('Error in reply letter chat:', error);
      toast({
        title: 'Error',
        description: 'Failed to process your message',
        variant: 'destructive',
      });
    }
  };

  const generateReplyLetterDocument = async () => {
    const currentSessionId = sessions['reply-letter'];
    if (!currentSessionId) return;

    try {
      setIsGenerating(true);

      const response = await axios.post(
        generateReplyLetter,
        { session_id: currentSessionId },
        { withCredentials: true, responseType: 'blob' }
      );

      const contentType = response.headers['content-type'] || '';
      const contentDisposition = response.headers['content-disposition'];

      let fileName = 'reply_letter.docx';
      if (contentDisposition) {
        const fileNameMatch = contentDisposition.match(/filename=([^;]+)/);
        if (fileNameMatch) {
          fileName = fileNameMatch[1].replace(/['"]/g, '');
        }
      }

      const blob = new Blob([response.data], { type: contentType });
      const fileUrl = URL.createObjectURL(blob);

      setGeneratedFileUrl(fileUrl);
      setGeneratedFileName(fileName);

      const successMsg: ChatMessage = {
        id: Date.now().toString(),
        type: 'answer',
        content: 'Reply letter generated successfully! You can preview and download it now.',
        timestamp: new Date(),
        fileUrl: fileUrl,
        fileName: fileName,
        fileType: 'docx',
      };
      addChatMessage('reply-letter', successMsg);

      // Add follow-up prompt asking if user wants changes
      const followUpMsg: ChatMessage = {
        id: (Date.now() + 2).toString(),
        type: 'answer',
        content: 'Would you like to make any changes or updates to the letter? You can describe the modifications and I\'ll regenerate it.',
        timestamp: new Date(),
      };
      addChatMessage('reply-letter', followUpMsg);

      toast({
        title: 'Reply Letter Generated',
        description: 'Your reply letter is ready for preview and download',
      });
    } catch (error) {
      console.error('Error generating reply letter:', error);
      toast({
        title: 'Generation Error',
        description: 'Failed to generate reply letter',
        variant: 'destructive',
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleQuestionSubmit = async (question: string) => {
    if (!question.trim()) return;

    if (documentType === 'service-letter') {
      return handleServiceLetterChat(question);
    } else if (documentType === 'reply-letter') {
      return handleReplyLetterChat(question);
    } else if (documentType === 'soc-simple') {
      return handleSocSimpleChat(question);
    }

    // Initialize SOC session if not exists
    let currentSessionId = sessions['soc'];
    if (!currentSessionId) {
      currentSessionId = Date.now().toString() + Math.random().toString(36).substring(2, 11);
      setSession('soc', currentSessionId);
    }

    // console.log('SOC Session ID:', currentSessionId);
    // console.log('User Question:', question);

    const questionMessage: ChatMessage = {
      id: Date.now().toString(),
      type: 'question',
      content: question,
      timestamp: new Date(),
    };
    addChatMessage('soc', questionMessage);

    const loadingMessage: ChatMessage = {
      id: (Date.now() + 0.5).toString(),
      type: 'answer',
      content: '',
      timestamp: new Date(),
      loading: true,
    };
    addChatMessage('soc', loadingMessage);

    try {
      setIsGenerating(true);
      const formData = new FormData();

      formData.append('session_id', currentSessionId);
      formData.append('user_prompt', question);
      formData.append('file_type', 'docx');

      if (uploadedFile) {
        formData.append('doc_file', uploadedFile.file);
      }

      const response = await axios.post(getGeneratedDOC, formData, {
        withCredentials: true,
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        responseType: 'blob',
        transformResponse: [
          function (data, headers) {
            const contentType = headers?.['content-type'] || '';
            const xStatus = headers?.['x-status'] || '';

            if (
              xStatus === 'complete' ||
              contentType.includes('application/pdf') ||
              contentType.includes('application/vnd.openxmlformats-officedocument')
            ) {
              return data;
            } else {
              try {
                return JSON.parse(data);
              } catch {
                return data;
              }
            }
          },
        ],
      });

      // console.log('SOC Response received:', response);
      // console.log('Response headers:', response.headers);
      // console.log('Response data type:', typeof response.data);

      removeChatMessage('soc', loadingMessage.id);

      const contentType = response.headers['content-type'] || '';
      const xStatus = response.headers['x-status'] || '';

      if (
        xStatus === 'complete' ||
        contentType.includes('application/pdf') ||
        contentType.includes('application/vnd.openxmlformats-officedocument')
      ) {
        const contentDisposition = response.headers['content-disposition'];

        let fileName = 'generated_document';
        if (contentDisposition) {
          const fileNameMatch = contentDisposition.match(/filename=([^;]+)/);
          if (fileNameMatch) {
            fileName = fileNameMatch[1].replace(/['"]/g, '');
          }
        }

        const blob = new Blob([response.data], { type: contentType });
        const fileUrl = URL.createObjectURL(blob);

        setGeneratedFileUrl(fileUrl);
        setGeneratedFileName(fileName);

        const answerMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content:
            'Document generated successfully! Click the buttons below to preview or download.',
          timestamp: new Date(),
          fileUrl: fileUrl,
          fileName: fileName,
          fileType: 'docx',
        };
        addChatMessage('soc', answerMessage);

        toast({
          title: 'Document Generated',
          description: 'Your document is ready for preview and download',
        });
      } else if (
        response.data &&
        typeof response.data === 'object' &&
        response.data.status === 'needs_input'
      ) {
        const jsonData = response.data;

        if (jsonData.questions_for_user && jsonData.questions_for_user.length > 0) {
          const nextQuestion = jsonData.questions_for_user[0];

          const answerMessage: ChatMessage = {
            id: (Date.now() + 1).toString(),
            type: 'answer',
            content: nextQuestion,
            timestamp: new Date(),
          };
          addChatMessage('soc', answerMessage);
        }
      } else {
        try {
          const text = await (response.data as Blob).text();
          const jsonData = JSON.parse(text);

          if (jsonData.status === 'needs_input') {
            if (jsonData.questions_for_user && jsonData.questions_for_user.length > 0) {
              const nextQuestion = jsonData.questions_for_user[0];

              const answerMessage: ChatMessage = {
                id: (Date.now() + 1).toString(),
                type: 'answer',
                content: nextQuestion,
                timestamp: new Date(),
              };
              addChatMessage('soc', answerMessage);
            }
          }
        } catch {
          throw new Error('Unexpected response format');
        }
      }

      setCurrentQuestion('');
    } catch (error: unknown) {
      removeChatMessage('soc', loadingMessage.id);

      if ((error as { response?: { status?: number } })?.response?.status === 500) {
        const errorMessage: ChatMessage = {
          id: (Date.now() + 2).toString(),
          type: 'answer',
          content:
            'I apologize, but our document generation service is currently experiencing technical difficulties. Please try again in a few moments.',
          timestamp: new Date(),
        };
        addChatMessage('soc', errorMessage);
        toast({
          title: 'Generation Error',
          description: 'Document generation service temporarily unavailable. Please try again.',
          variant: 'destructive',
        });
      } else {
        sessionLoggedOut(error, toast, router);
      }
    } finally {
      setIsGenerating(false);
    }
  };

  const resetChat = () => {
    clearChatHistory(documentType);
    setCurrentQuestion('');
    setGeneratedFileUrl(null);
    setGeneratedFileName(null);
    setPdfPreviewUrl((prev: string | null) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setNumPages(0);
    setZoomLevel(1);

    // Clear session for current document type
    setSession(documentType, null);

    // When resetting from reply-letter, switch to service-letter and start a normal letter session
    // so the user can chat to generate a service letter without uploading again
    if (documentType === 'reply-letter') {
      setDocumentType('service-letter');
      clearChatHistory('service-letter');
      setSession('service-letter', null);
      setTimeout(() => initializeServiceLetterSession(), 100);
      toast({
        title: 'New Session',
        description: 'Switched to Service Letter. You can now generate a new service letter via chat.',
      });
      return;
    }

    // Initialize new session for current document type immediately
    if (documentType === 'service-letter') {
      setTimeout(() => initializeServiceLetterSession(), 100);
    } else if (documentType === 'soc-simple') {
      setTimeout(() => initializeSocSimpleSession(), 100);
    } else if (documentType === 'soc') {
      setTimeout(() => initializeSocSession(), 100);
    }

    toast({
      title: 'Chat reset',
      description: 'You can now start a new document generation',
    });
  };

  const handleDocumentTypeChange = (type: 'soc' | 'service-letter' | 'soc-simple' | 'reply-letter') => {
    setDocumentType(type);
    setCurrentQuestion('');
    setGeneratedFileUrl(null);
    setGeneratedFileName(null);
    setPdfPreviewUrl((prev: string | null) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setNumPages(0);
    setZoomLevel(1);

    // Chat history is automatically loaded from store when documentType changes
    // Sessions are preserved per document type

    const typeLabels = {
      soc: 'SOC for Procurement',
      'soc-simple': 'SOC',
      'service-letter': 'Service Letter',
      'reply-letter': 'Reply Letter',
    };

    toast({
      title: `Switched to ${typeLabels[type]} mode`,
      description: `Ready to generate ${type === 'soc' ? 'SOC for Procurements documents' : type === 'soc-simple' ? 'SOC documents with 6-question workflow' : type === 'reply-letter' ? 'reply to an uploaded service letter' : 'service letters'}`,
    });
  };

  const downloadDocument = () => {
    if (generatedFileUrl) {
      const link = document.createElement('a');
      link.href = generatedFileUrl;
      link.download = generatedFileName || `generated_document.docx`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);

      toast({
        title: 'Download started',
        description: 'Your document is being downloaded',
      });
    }
  };

  const convertToPdfForPreview = useCallback(async (docxBlobUrl: string) => {
    try {
      setIsConvertingPdf(true);
      setNumPages(0);
      setZoomLevel(1);

      const response = await fetch(docxBlobUrl);
      if (!response.ok) throw new Error(`Failed to fetch DOCX: ${response.status}`);
      const docxBlob = await response.blob();

      const formData = new FormData();
      const fileName = generatedFileName || 'document.docx';
      formData.append('file', new File([docxBlob], fileName.endsWith('.docx') ? fileName : `${fileName}.docx`, {
        type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      }));

      const pdfResponse = await axios.post(wordToPdf, formData, {
        withCredentials: true,
        responseType: 'blob',
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const pdfBlob = new Blob([pdfResponse.data], { type: 'application/pdf' });
      const pdfUrl = URL.createObjectURL(pdfBlob);

      setPdfPreviewUrl((prev: string | null) => {
        if (prev) URL.revokeObjectURL(prev);
        return pdfUrl;
      });
    } catch (error) {
      console.error('Error converting DOCX to PDF for preview:', error);
      toast({
        title: 'Preview Error',
        description: 'Failed to generate PDF preview. You can still download the document.',
        variant: 'destructive',
      });
    } finally {
      setIsConvertingPdf(false);
    }
  }, [generatedFileName, toast]);

  useEffect(() => {
    if (generatedFileUrl) {
      convertToPdfForPreview(generatedFileUrl);
    } else {
      setPdfPreviewUrl((prev: string | null) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setNumPages(0);
    }
  }, [generatedFileUrl, convertToPdfForPreview]);

  useEffect(() => {
    const container = pdfContainerRef.current;
    if (!container) return;
    setContainerWidth(container.clientWidth);
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContainerWidth(entry.contentRect.width);
      }
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, [generatedFileUrl]);

  useEffect(() => {
    return () => {
      if (pdfPreviewUrl) URL.revokeObjectURL(pdfPreviewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <DashboardLayout
      title="DOCUMENT GENERATOR"
      description="Upload documents and generate intelligent documents through AI-powered conversation."
    >
      <div className="grid grid-cols-1 lg:grid-cols-6 gap-4 h-[83dvh]">
        <div className="lg:col-span-1">
          <Card className="h-full flex flex-col">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <FileText className="size-4 text-army-olive" />
                {documentType === 'soc' ? 'Document Upload' : documentType === 'reply-letter' ? 'Reply Letter' : 'Configuration'}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col pt-0 space-y-4">
              <div>
                <Label className="text-sm font-medium">Document Type</Label>
                <p className="text-xs text-muted-foreground mb-2">
                  Choose the type of document to generate
                </p>
                <Select
                  value={documentType === 'reply-letter' ? 'service-letter' : documentType}
                  onValueChange={(value: 'soc' | 'soc-simple' | 'service-letter') =>
                    handleDocumentTypeChange(value)
                  }
                >
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Select document type" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="service-letter">Service Letter</SelectItem>
                    <SelectItem value="soc-simple">SOC</SelectItem>
                    <SelectItem value="soc">SOC for Procurement</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {(documentType === 'service-letter' || documentType === 'reply-letter') && (
                <div className="border-t pt-4">
                  <div className="space-y-3">
                    <Label className="text-sm font-medium">Sender Information</Label>
                    {/* <p className="text-xs text-muted-foreground mb-3">
                      Configure your sender details (used in service letters)
                    </p> */}
                    <form onSubmit={handleSaveSenderInfo} className="space-y-3">
                      <div>
                        <Label htmlFor="sender-name" className="text-xs">
                          Name
                        </Label>
                        <Input
                          id="sender-name"
                          type="text"
                          value={senderInfo.name}
                          onChange={(e) =>
                            setSenderInfo({
                              ...senderInfo,
                              name: clampTextInput(e.target.value, SENDER_LIMITS.name),
                            })
                          }
                          placeholder="John Doe"
                          className="h-8 text-xs"
                          maxLength={SENDER_LIMITS.name}
                        />
                        <p className="mt-1 text-right text-[11px] text-muted-foreground">
                          {senderInfo.name.length}/{SENDER_LIMITS.name}
                        </p>
                      </div>
                      <div>
                        <Label htmlFor="sender-rank" className="text-xs">
                          Rank
                        </Label>
                        <Input
                          id="sender-rank"
                          type="text"
                          value={senderInfo.rank}
                          onChange={(e) =>
                            setSenderInfo({
                              ...senderInfo,
                              rank: clampTextInput(e.target.value, SENDER_LIMITS.rank),
                            })
                          }
                          placeholder="Colonel"
                          className="h-8 text-xs"
                          maxLength={SENDER_LIMITS.rank}
                        />
                        <p className="mt-1 text-right text-[11px] text-muted-foreground">
                          {senderInfo.rank.length}/{SENDER_LIMITS.rank}
                        </p>
                      </div>
                      <div>
                        <Label htmlFor="sender-appointment" className="text-xs">
                          Appointment
                        </Label>
                        <Input
                          id="sender-appointment"
                          type="text"
                          value={senderInfo.appointment}
                          onChange={(e) =>
                            setSenderInfo({
                              ...senderInfo,
                              appointment: clampTextInput(e.target.value, SENDER_LIMITS.appointment),
                            })
                          }
                          placeholder="Commanding Officer"
                          className="h-8 text-xs"
                          maxLength={SENDER_LIMITS.appointment}
                        />
                        <p className="mt-1 text-right text-[11px] text-muted-foreground">
                          {senderInfo.appointment.length}/{SENDER_LIMITS.appointment}
                        </p>
                      </div>
                      <div>
                        <Label htmlFor="sender-phone" className="text-xs">
                          Phone Number
                        </Label>
                        <Input
                          id="sender-phone"
                          type="text"
                          value={senderInfo.phone_number}
                          onChange={(e) =>
                            setSenderInfo({
                              ...senderInfo,
                              phone_number: clampTextInput(e.target.value, SENDER_LIMITS.phone),
                            })
                          }
                          placeholder="1234567890"
                          className="h-8 text-xs"
                          maxLength={SENDER_LIMITS.phone}
                        />
                        <p className="mt-1 text-right text-[11px] text-muted-foreground">
                          {senderInfo.phone_number.length}/{SENDER_LIMITS.phone}
                        </p>
                      </div>
                      <div>
                        <Label htmlFor="sender-address" className="text-xs">
                          Address
                        </Label>
                        <textarea
                          id="sender-address"
                          value={senderInfo.address}
                          onChange={(e) =>
                            setSenderInfo({
                              ...senderInfo,
                              address: clampTextInput(e.target.value, SENDER_LIMITS.address),
                            })
                          }
                          placeholder="Unit Name&#10;Location"
                          rows={3}
                          maxLength={SENDER_LIMITS.address}
                          className="w-full rounded-md border border-input bg-background px-3 py-2 text-xs ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                        />
                        <p className="mt-1 text-right text-[11px] text-muted-foreground">
                          {senderInfo.address.length}/{SENDER_LIMITS.address}
                        </p>
                      </div>
                      <Button
                        type="submit"
                        size="sm"
                        className="w-full h-8 text-xs"
                        disabled={isSavingSenderInfo || !isSenderInfoComplete}
                      >
                        {isSavingSenderInfo ? 'Saving...' : 'Save Sender Info'}
                      </Button>
                      {!isSenderInfoComplete && (
                        <p className="text-xs text-amber-600 dark:text-amber-400 text-center mt-1">
                          Please fill in all fields to save
                        </p>
                      )}
                    </form>
                  </div>
                </div>
              )}

              {(documentType === 'service-letter' || documentType === 'reply-letter') && (
                <div className="border-t pt-4">
                  <Label className="text-sm font-medium">Reply to Letter</Label>
                  <p className="text-xs text-muted-foreground mb-2">
                    Upload a service letter to generate a reply. Max file size: 20MB per file.
                  </p>
                  <input
                    ref={replyLetterFileRef}
                    type="file"
                    accept=".pdf,.docx"
                    multiple
                    onChange={handleReplyLetterUpload}
                    className="hidden"
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full h-8 text-xs border-army-olive text-army-olive hover:bg-army-olive/10"
                    onClick={() => replyLetterFileRef.current?.click()}
                    disabled={isUploadingReplyLetter || !isSenderInfoSavedInDB}
                  >
                    {isUploadingReplyLetter ? (
                      <><div className="animate-spin rounded-full h-3 w-3 border-b-2 border-current mr-2" /> Analyzing...</>
                    ) : sessions['reply-letter'] ? (
                      <><Upload className="h-3 w-3 mr-2" /> Upload More Letters</>
                    ) : (
                      <><Upload className="h-3 w-3 mr-2" /> Reply to Letter</>
                    )}
                  </Button>
                  {!isSenderInfoSavedInDB && (
                    <p className="text-xs text-amber-600 dark:text-amber-400 text-center mt-1">
                      Save sender info first
                    </p>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-3 flex flex-col">
          <Card className="flex-1 flex flex-col">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <MessageSquare className="h-5 w-5 text-army-olive" />
                    Document Generation Chat
                  </CardTitle>
                  <CardDescription>Chat with AI to generate your document</CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <ChatDownload
                    messages={chatHistory.map((msg) => ({
                      ...msg,
                      content: msg.content,
                    }))}
                    sessionTitle="Document Generation Chat"
                    disabled={chatHistory.length === 0}
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={resetChat}
                    className="border-army-olive text-army-olive hover:bg-army-olive/10"
                  >
                    <Plus className="h-4 w-4 mr-1" />
                    New Session
                  </Button>
                </div>
              </div>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col pt-0">
              <div className="flex-1 mb-4 overflow-hidden">
                {chatHistory.length > 0 ? (
                  <div className="border rounded-lg bg-muted/20 flex flex-col h-full">
                    <div className="flex-1 max-h-[55dvh] p-4">
                      <DocGeneratorChatHistory
                        messages={chatHistory}
                        onFollowUpClick={(question) => {
                          setCurrentQuestion(question);
                          handleQuestionSubmit(question);
                        }}
                        onPreviewClick={(fileUrl) => {
                          setGeneratedFileUrl(fileUrl);
                          setGeneratedFileName(generatedFileName || 'preview_document');
                        }}
                      />
                    </div>
                  </div>
                ) : (
                  <div className="h-full flex items-center justify-center text-muted-foreground border rounded-lg bg-muted/20">
                    <div className="text-center max-w-md mx-auto">
                      <MessageSquare className="h-12 w-12 mx-auto mb-4 opacity-50" />
                      <p className="mb-4 font-medium">
                        {documentType === 'soc'
                          ? 'Ready to Generate SOC for Procurement'
                          : documentType === 'soc-simple'
                            ? 'Ready to Generate SOC'
                            : documentType === 'reply-letter'
                              ? 'Upload a Service Letter to Reply'
                              : 'Ready to Generate Service Letter'}
                      </p>
                      <p className="text-sm mb-6">
                        {documentType === 'soc' ? (
                          <>
                            1. Upload a document (optional)
                            <br />
                            2. Select your preferred output format
                            <br />
                            3. Chat to describe what you want to generate
                          </>
                        ) : documentType === 'soc-simple' ? (
                          <>
                            1. Answer the 6 questions in the chat
                            <br />
                            2. Provide comprehensive details for each section
                            <br />
                            3. The SOC document will be generated automatically
                          </>
                        ) : documentType === 'reply-letter' ? (
                          <>
                            1. Click &quot;Reply to Letter&quot; in the sidebar
                            <br />
                            2. Upload one or more service letters (PDF/DOCX)
                            <br />
                            3. Provide the reply letter&apos;s file reference and details
                          </>
                        ) : (
                          <>
                            1. Answer the questions in the chat
                            <br />
                            2. Provide details about the service letter
                            <br />
                            3. The document will be generated automatically
                          </>
                        )}
                      </p>
                    </div>
                  </div>
                )}
              </div>

              <div className="mt-auto">
                <QuestionInterface
                  onSubmit={handleQuestionSubmit}
                  disabled={
                    isGenerating ||
                    ((documentType === 'service-letter' || documentType === 'reply-letter') && !isSenderInfoSavedInDB) ||
                    (documentType === 'reply-letter' && !sessions['reply-letter'])
                  }
                  currentQuestion={currentQuestion}
                  setCurrentQuestion={setCurrentQuestion}
                  maxChars={MAX_QUERY_CHARS}
                />
                {(documentType === 'service-letter' || documentType === 'reply-letter') && !isSenderInfoSavedInDB && (
                  <p className="text-xs text-amber-600 dark:text-amber-400 mt-2 text-center">
                    {!isSenderInfoComplete
                      ? 'Please fill in all sender information fields in the sidebar to start chatting.'
                      : 'Please save your sender information in the sidebar to start chatting.'}
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-2 overflow-hidden min-h-0">
          <Card className="h-full overflow-hidden">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <FileText className="h-5 w-5 text-army-olive" />
                  Document Preview
                </CardTitle>
                {generatedFileUrl && (
                  <Button variant="outline" size="sm" onClick={downloadDocument}>
                    <Download className="h-4 w-4 mr-1" />
                    Download
                  </Button>
                )}
              </div>
            </CardHeader>
            <CardContent className="pt-0 h-[calc(100%-60px)] flex flex-col overflow-hidden">
              {generatedFileUrl ? (
                <div className="relative flex flex-col h-full overflow-hidden">
                  {isGenerating && (
                    <div className="absolute inset-0 bg-white/80 dark:bg-gray-900/80 z-10 flex flex-col items-center justify-center rounded">
                      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary mb-4"></div>
                      <p className="text-lg font-medium">Regenerating document...</p>
                      <p className="text-sm text-muted-foreground">Applying your changes</p>
                    </div>
                  )}
                  {pdfPreviewUrl && numPages > 0 && (
                    <div className="flex items-center justify-center gap-2 py-2 border-b bg-muted/30 rounded-t flex-shrink-0">
                      <Button
                        variant="outline"
                        size="icon"
                        className="h-7 w-7"
                        onClick={() => setZoomLevel((prev: number) => Math.max(prev - 0.1, 0.3))}
                        disabled={zoomLevel <= 0.3}
                      >
                        <ZoomOut className="h-3.5 w-3.5" />
                      </Button>
                      <span className="text-xs font-medium w-14 text-center tabular-nums">
                        {Math.round(zoomLevel * 100)}%
                      </span>
                      <Button
                        variant="outline"
                        size="icon"
                        className="h-7 w-7"
                        onClick={() => setZoomLevel((prev: number) => Math.min(prev + 0.1, 3))}
                        disabled={zoomLevel >= 3}
                      >
                        <ZoomIn className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-7 text-xs px-2"
                        onClick={() => setZoomLevel(1)}
                        disabled={zoomLevel === 1}
                      >
                        Fit
                      </Button>
                      <span className="text-xs text-muted-foreground ml-1">
                        {numPages} {numPages === 1 ? 'page' : 'pages'}
                      </span>
                    </div>
                  )}
                  <div
                    ref={pdfContainerRef}
                    className="w-full rounded-b border flex-1 min-h-0 overflow-auto"
                    style={{ backgroundColor: '#f5f5f5' }}
                  >
                    {isConvertingPdf ? (
                      <div className="flex flex-col items-center justify-center h-32">
                        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-400 mb-2"></div>
                        <span className="text-sm text-gray-600">Converting to PDF for preview...</span>
                      </div>
                    ) : pdfPreviewUrl ? (
                      <div className="py-4 px-2">
                        <Document
                          file={pdfPreviewUrl}
                          onLoadSuccess={({ numPages: n }: { numPages: number }) => setNumPages(n)}
                          loading={
                            <div className="flex items-center justify-center h-32">
                              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-400"></div>
                              <span className="ml-2 text-gray-600">Loading PDF...</span>
                            </div>
                          }
                          error={
                            <div className="flex flex-col items-center justify-center h-32 text-gray-600 p-8">
                              <p className="text-lg font-medium mb-2">Failed to load PDF preview</p>
                              <p className="text-sm text-center">Please download the document to view it.</p>
                            </div>
                          }
                        >
                          {Array.from(new Array(numPages), (_, i) => (
                            <div key={`page_wrap_${i + 1}`} className="mb-4 flex justify-center">
                              <div className="shadow-md border rounded bg-white">
                                <Page
                                  pageNumber={i + 1}
                                  width={containerWidth > 0 ? (containerWidth - 20) * zoomLevel : undefined}
                                  renderTextLayer={false}
                                  renderAnnotationLayer={false}
                                />
                              </div>
                            </div>
                          ))}
                        </Document>
                      </div>
                    ) : (
                      <div className="flex flex-col items-center justify-center h-32 text-gray-600 p-8">
                        <p className="text-lg font-medium mb-2">Failed to generate PDF preview</p>
                        <p className="text-sm text-center">Please download the document to view it.</p>
                      </div>
                    )}
                  </div>
                </div>
              ) : isGenerating ? (
                <div className="flex flex-col items-center justify-center h-[60vh] text-muted-foreground">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary mb-4"></div>
                  <p className="text-lg font-medium">Generating document...</p>
                  <p className="text-sm">Please wait while we process your request</p>
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center h-[60vh] text-muted-foreground">
                  <FileText className="h-16 w-16 mb-4 opacity-50" />
                  <p className="text-lg font-medium">No document generated yet</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default DocumentGenerator;
