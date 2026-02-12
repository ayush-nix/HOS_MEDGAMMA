'use client';

import React, { useState, useEffect, useRef } from 'react';
import { renderAsync } from 'docx-preview';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { FileText, MessageSquare, Plus, Download, Upload, X } from 'lucide-react';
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
} from '@/lib/constants';
import { useRouter } from 'next/navigation';
import { sessionLoggedOut } from '@/lib/utils';
import type { ChatMessage, UploadedFile } from '@/lib/stores/docGeneratorStore';
import { useDocGeneratorStore } from '@/lib/stores/docGeneratorStore';
import ChatDownload from '@/Components/UI/ChatDownload';

const DocumentGenerator = () => {
  const { toast } = useToast();
  const router = useRouter();
  const [currentQuestion, setCurrentQuestion] = useState('');
  const isInitialLoad = useRef(true);
  const docxPreviewRef = useRef<HTMLDivElement>(null);

  const [documentType, setDocumentType] = useState<'soc' | 'service-letter' | 'soc-simple'>('soc');
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [generatedFileUrl, setGeneratedFileUrl] = useState<string | null>(null);
  const [generatedFileName, setGeneratedFileName] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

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
      console.log('No existing sender info found');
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

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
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

  const handleRemoveFile = () => {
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
        const completeMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: 'All information collected! Generating your service letter...',
          timestamp: new Date(),
        };
        addChatMessage('service-letter', completeMessage);

        await generateServiceLetterDocument();
      } else if (data.next_questions && data.next_questions.length > 0) {
        const nextQuestionMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          type: 'answer',
          content: data.next_questions[0],
          timestamp: new Date(),
        };
        addChatMessage('service-letter', nextQuestionMessage);
      } else if (data.message) {
        // Handle case where there's a message but no next question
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

  const handleQuestionSubmit = async (question: string) => {
    if (!question.trim()) return;

    if (documentType === 'service-letter') {
      return handleServiceLetterChat(question);
    } else if (documentType === 'soc-simple') {
      return handleSocSimpleChat(question);
    }

    // Initialize SOC session if not exists
    let currentSessionId = sessions['soc'];
    if (!currentSessionId) {
      currentSessionId = Date.now().toString() + Math.random().toString(36).substring(2, 11);
      setSession('soc', currentSessionId);
    }

    console.log('SOC Session ID:', currentSessionId);
    console.log('User Question:', question);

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

      console.log('SOC Response received:', response);
      console.log('Response headers:', response.headers);
      console.log('Response data type:', typeof response.data);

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

    // Clear session for current document type
    setSession(documentType, null);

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

  const handleDocumentTypeChange = (type: 'soc' | 'service-letter' | 'soc-simple') => {
    setDocumentType(type);
    setCurrentQuestion('');
    setGeneratedFileUrl(null);
    setGeneratedFileName(null);

    // Chat history is automatically loaded from store when documentType changes
    // Sessions are preserved per document type

    const typeLabels = {
      soc: 'SOC for Procurement',
      'soc-simple': 'SOC',
      'service-letter': 'Service Letter',
    };

    toast({
      title: `Switched to ${typeLabels[type]} mode`,
      description: `Ready to generate ${type === 'soc' ? 'SOC for Procurements documents' : type === 'soc-simple' ? 'SOC documents with 6-question workflow' : 'service letters'}`,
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

  const renderDocxPreview = async (fileUrl: string) => {
    if (docxPreviewRef.current) {
      try {
        docxPreviewRef.current.innerHTML = `
          <div class="flex items-center justify-center h-32">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-400"></div>
            <span class="ml-2 text-gray-600">Loading document preview...</span>
          </div>
        `;

        const response = await fetch(fileUrl);
        if (!response.ok) {
          throw new Error(`Failed to fetch file: ${response.status}`);
        }

        const blob = await response.blob();

        docxPreviewRef.current.innerHTML = '';

        await renderAsync(blob, docxPreviewRef.current, undefined, {
          className: 'docx-preview',
          inWrapper: false,
          ignoreWidth: false,
          ignoreHeight: false,
          ignoreFonts: false,
          breakPages: true,
          ignoreLastRenderedPageBreak: true,
          experimental: false,
          trimXmlDeclaration: true,
          useBase64URL: false,
          renderChanges: false,
          renderComments: false,
          renderEndnotes: false,
          renderFootnotes: false,
          renderFooters: false,
          renderHeaders: false,
        });
      } catch (error) {
        console.error('Error rendering DOCX preview:', error);
        if (docxPreviewRef.current) {
          docxPreviewRef.current.innerHTML = `
            <div class="flex flex-col items-center justify-center h-full text-gray-600 p-8">
              <p class="text-lg font-medium mb-2">Failed to preview DOCX file</p>
              <p class="text-sm text-center mb-4">The document preview couldn't be loaded. Please download to view the document.</p>
            </div>
          `;
        }
      }
    }
  };

  useEffect(() => {
    if (generatedFileUrl) {
      renderDocxPreview(generatedFileUrl);
    }
  }, [generatedFileUrl]);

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
                {documentType === 'soc' ? 'Document Upload' : 'Configuration'}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col pt-0 space-y-4">
              <div>
                <Label className="text-sm font-medium">Document Type</Label>
                <p className="text-xs text-muted-foreground mb-2">
                  Choose the type of document to generate
                </p>
                <Select
                  value={documentType}
                  onValueChange={(value: 'soc' | 'soc-simple' | 'service-letter') =>
                    handleDocumentTypeChange(value)
                  }
                >
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Select document type" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="soc">SOC for Procurement</SelectItem>
                    <SelectItem value="soc-simple">SOC</SelectItem>
                    <SelectItem value="service-letter">Service Letter</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {documentType === 'soc' && (
                <div>
                  <Label htmlFor="file-upload">Upload Document (Optional)</Label>
                  <p className="text-xs text-muted-foreground mb-2">
                    Upload a document to enhance the generation process (optional)
                  </p>
                  <div className="mt-2 border-2 border-dashed border-muted-foreground/25 rounded-lg p-4 bg-muted/30 dark:bg-army-olive/10">
                    <Input
                      id="file-upload"
                      type="file"
                      accept=".txt,.doc,.docx,.pdf"
                      onChange={handleFileUpload}
                      className="hidden"
                      ref={fileInputRef}
                    />
                    <div className="space-y-2">
                      <Button
                        variant="outline"
                        size="sm"
                        className="text-[10px] w-full h-7"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        <Upload size={12} className="mr-1" /> Upload Document
                      </Button>
                      {uploadedFile && (
                        <div className="bg-army-olive/20 dark:bg-army-olive/30 p-1.5 rounded text-[10px] flex items-center gap-2">
                          <span
                            className="flex-1 truncate font-medium text-foreground"
                            title={uploadedFile.file.name}
                          >
                            {uploadedFile.file.name}
                          </span>
                          <X
                            onClick={handleRemoveFile}
                            className="cursor-pointer text-red-600 dark:text-black flex-shrink-0"
                            size={14}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}


              {documentType === 'service-letter' && (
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
                            setSenderInfo({ ...senderInfo, name: e.target.value })
                          }
                          placeholder="John Doe"
                          className="h-8 text-xs"
                        />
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
                            setSenderInfo({ ...senderInfo, rank: e.target.value })
                          }
                          placeholder="Colonel"
                          className="h-8 text-xs"
                        />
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
                            setSenderInfo({ ...senderInfo, appointment: e.target.value })
                          }
                          placeholder="Commanding Officer"
                          className="h-8 text-xs"
                        />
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
                            setSenderInfo({ ...senderInfo, phone_number: e.target.value })
                          }
                          placeholder="1234567890"
                          className="h-8 text-xs"
                        />
                      </div>
                      <div>
                        <Label htmlFor="sender-address" className="text-xs">
                          Address
                        </Label>
                        <textarea
                          id="sender-address"
                          value={senderInfo.address}
                          onChange={(e) =>
                            setSenderInfo({ ...senderInfo, address: e.target.value })
                          }
                          placeholder="Unit Name&#10;Location"
                          rows={3}
                          className="w-full rounded-md border border-input bg-background px-3 py-2 text-xs ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                        />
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
                    (documentType === 'service-letter' && !isSenderInfoSavedInDB)
                  }
                  currentQuestion={currentQuestion}
                  setCurrentQuestion={setCurrentQuestion}
                />
                {documentType === 'service-letter' && !isSenderInfoSavedInDB && (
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

        <div className="lg:col-span-2">
          <Card className="h-full">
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
            <CardContent className="pt-0">
              {generatedFileUrl ? (
                <div>
                  <div
                    ref={docxPreviewRef}
                    className="w-full rounded border bg-white overflow-auto h-[calc(100vh-250px)]"
                    style={{
                      backgroundColor: 'white',
                      fontFamily: 'system-ui, -apple-system, sans-serif',
                      lineHeight: '1.6',
                      padding: '20px',
                    }}
                  >
                    <div className="flex items-center justify-center h-32">
                      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-400"></div>
                      <span className="ml-2 text-gray-600">Loading DOCX preview...</span>
                    </div>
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
