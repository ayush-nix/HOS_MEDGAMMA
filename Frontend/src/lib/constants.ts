// Base URL - dynamically resolved from browser location
export const URL = typeof window !== "undefined" ? window.location.origin : "";

// auth
export const login = "/api/v1/auth/login";
export const me = "/api/v1/auth/me";

// voice-to-text (routed via Nginx)
export const voiceToText = "/api/speech-to-text/api/speech-to-text/";

// text-to-speech (routed via Nginx)
export const textToVoice = "/api/text-to-speech/synthesize/text";
export const textToVoiceFile = "/api/text-to-speech/synthesize/file";

// translation (routed via Nginx)
export const mltText = '/api/backend/translate-text';
export const mltFile = '/api/backend/translate-file';

// doc-query (via backend app)
export const uploadDocument = "/upload";
export const previewDoc = "/api/backend/preview";
export const createChat = "/api/backend/create";
export const deleteFile = "/api/backend/delete-file";

// presentation generator (pptx service via Nginx)
export const presentationGenerator = "/api/pptx/generate-content";
export const regenerateSlide = "/api/pptx/regenerate-slide";
export const createPPT = "/api/pptx/create-pptx";
export const clearSessionEndpoint = "/api/backend/clear-session";

// doc-generator (routed via Nginx)
export const generateDocumentPrompt = "/api/doc-generator/generate";
export const convertPdfToDoc = "/api/doc-generator/convert";

// sop-compendium (via backend app)
export const createSOPChat = "/api/backend/sop/chats/create";
export const updateSOPFeedback = "/api/backend/sop/feedback/update";

// LLM-chat (via backend app)
export const getModels = "/api/backend/models/";
export const createChatSession = "/api/backend/new_chat";
export const getChatResponse = "/api/backend/query";
export const getChatResponseStream = "/api/backend/query/stream";
export const chatHistory = "/api/backend/history/";
export const deleteChat = "/api/backend/delete";
export const renameChat = "/api/backend/rename/";

// mil bots admin (sop-compendium via backend app)
export const createMILBot = "/api/backend/sop/domains";
export const updateMILBot = "/api/backend/sop/domains";
export const getMILBotDetails = (domainName: string) =>
  `/api/backend/sop/domains/details/${encodeURIComponent(domainName)}`;
export const getPublishedCategories = "/api/backend/sop/domains/published";
export const getUnpublishedCategories = "/api/backend/sop/domains/unpublished";
export const deleteDomain = "/api/backend/sop/domains/delete";
export const deleteMILBotFile = "/api/backend/sop/domains/files/remove";
export const publishMILBot = "/api/backend/sop/domains/publish";
export const publishMILBotStatus = (jobId: string) =>
  `/api/backend/sop/domains/publish/status/${jobId}`;
export const deleteCategory = "/api/backend/sop/categories/delete";
export const addFileToMILBot = "/api/backend/sop/domains/files/upload";
export const addFileToPublishedMILBot =
  "/api/backend/sop/domains/files/upload-published";
export const downloadFile = "/api/backend/sop/domains/files/download";
export const downloadAllFiles = "/api/backend/sop/domains/files/download-all";
export const deleteFileFromPublishedMILBot =
  "/api/backend/sop/domains/files/delete";
export const deleteFileFromUnpublishedMILBot =
  "/api/backend/sop/domains/files/remove";
export const addFileToUnpublishedMILBot =
  "/api/backend/sop/domains/files/upload-published";
export const getSummaryMILBot = "/api/backend/sop/domains/summary";
export const getSummaryOfMILBot = "/api/backend/sop/domains/summary";
export const assignSubadmin = "/api/backend/sop/domains/subadmins/assign";
export const removeSubadmin = "/api/backend/sop/domains/subadmins/remove";
export const getMyDomains = "/api/backend/sop/domains/my-domains";
export const getAllUsers = "/api/v1/auth/all_users";
export const unpublishMILBot = "/api/backend/sop/domains/unpublish";
export const getPendingChanges = (domainName: string) =>
  `/api/backend/sop/domains/${encodeURIComponent(domainName)}/pending-changes`;

export const setDomainPrivacy = "/api/backend/sop/domains/privacy";
export const addWhitelistedUser = "/api/backend/sop/domains/whitelist/add";
export const removeWhitelistedUser = "/api/backend/sop/domains/whitelist/remove";
export const getWhitelistedUsers = (domainName: string) =>
  `/api/backend/sop/domains/${encodeURIComponent(domainName)}/whitelist`;

// doc-generator session (routed via Nginx)
export const getGeneratedDOC = "/api/doc_generator/soc/session";
export const startSocSession = "/api/doc_generator/soc/start-session"

// service-letter (routed via Nginx)
export const startServiceLetterSession = "/api/service-letter/start-session";
export const serviceLetterChat = "/api/service-letter/chat";
export const generateServiceLetter = "/api/service-letter/generate-letter";
export const saveSenderInfo = "/api/service-letter/sender-info"
export const getLatestSenderInfo = "/api/service-letter/sender-info/latest"

// reply-letter (routed via Nginx → service_letter)
export const uploadReplyLetter = "/api/service-letter/reply-letter/upload";
export const uploadAdditionalReplyLetter = "/api/service-letter/reply-letter/upload-additional";
export const replyLetterChat = "/api/service-letter/reply-letter/chat";
export const generateReplyLetter = "/api/service-letter/reply-letter/generate";

// soc-simple (routed via Nginx)
export const startSocSimpleSession = "/api/soc-simple/start-session";
export const socSimpleChat = "/api/soc-simple/chat";
export const generateSocSimple = "/api/soc-simple/generate-soc";

// ocr (routed via Nginx)
export const getOcrResponse = "/api/ocr/ocr";

// summariser (routed via Nginx)
export const getDocSummary = '/api/backend/summarise';
export const exportMarkdownDocument = "/api/backend/export/markdown";

// utilities (routed via Nginx)
export const pdfToWord = "/api/utilities/convert/pdf-to-docx";
export const wordToPdf = "/api/utilities/convert/docx-to-pdf";
export const protectPdf = "/api/utilities/pdf/add-password";
export const compressPdf = "/api/utilities/pdf/compress";
export const mergePdf = "/api/utilities/pdf/merge";
export const watermarkPdf = "/api/utilities/pdf/watermark";
export const organizePdf = "/api/utilities/pdf/organize";
export const pdfToJpeg = "/api/utilities/convert/pdf-to-jpeg";
export const jpegToPdf = "/api/utilities/convert/jpeg-to-pdf";
export const pptToPdf = "/api/utilities/convert/ppt-to-pdf";

//Download app
export const downloadApplication = "/api/backend/download";


//logger
export const getAllLogs = '/api/logger/get-all-logs'
export const getLogs = '/api/logger/filtered-logs'
export const getAllUsersLogger = '/api/logger/get-all-users'
export const getActiveUsers = '/api/v1/auth/daily_active_users'
export const getTotalActiveUsers = '/api/v1/auth/total_active_users'
//Chat Admin
export const chatAdminUpload = "/api/backend/chat-admin/upload"
export const chatAdminDocuments = "/api/backend/chat-admin/documents"
export const chatAdminDeleteDocument = "api/backend/chat-admin/documents"
export const chatAdminDownloadDocument = "api/backend/chat-admin/documents"


export const messagesEndpoint = "/api/v1/messages/"

//feedback
export const submitFeedback = '/api/backend/feedback/submit'
export const getFeedback = '/api/backend/feedback/get'
export const updateFeedback = (id: number) => `/api/backend/feedback/${id}`
export const updateFeedbackStatus = (id: number) => `/api/backend/feedback/${id}/status`
export const replyToFeedback = (id: number) => `/api/backend/feedback/${id}/reply`
export const getMyFeedback = '/api/backend/feedback/my-feedback'
export const downloadAttachment = (feedbackId: number, storedFilename: string) => `/api/backend/feedback/${feedbackId}/attachments/${storedFilename}`

// Helpbook
export const downloadHelpbook = "/api/backend/helpbook/download";

// AIaaS (AI as a Service)
export const aiaasSubmitRequest = "/api/backend/aiaas/request";
export const aiaasGetAllRequests = "/api/backend/aiaas/requests";
export const aiaasGetMyRequests = "/api/backend/aiaas/my-requests";
export const aiaasApproveRequest = (id: number) => `/api/backend/aiaas/requests/${id}/approve`;
export const aiaasRejectRequest = (id: number) => `/api/backend/aiaas/requests/${id}/reject`;
export const aiaasGetWidgetCode = (id: number) => `/api/backend/aiaas/chatbot/${id}/widget-code`;
export const aiaasAdminGetWidgetCode = (id: number) => `/api/backend/aiaas/requests/${id}/widget-code`;
export const aiaasGetWidgetCodeByDomain = (domainName: string) => `/api/backend/aiaas/domain/${encodeURIComponent(domainName)}/widget-code`;
export const aiaasPublishChatbotByDomain = (domainName: string) => `/api/backend/aiaas/domain/${encodeURIComponent(domainName)}/publish`;
export const aiaasPublishChatbot = (id: number) => `/api/backend/aiaas/chatbot/${id}/publish`;
export const aiaasUploadReport = "/api/backend/aiaas/reports/upload";
export const aiaasGetReports = "/api/backend/aiaas/reports";
export const aiaasGetReportStatus = (id: number) => `/api/backend/aiaas/reports/${id}/status`;
export const aiaasDownloadReport = (id: number) => `/api/backend/aiaas/reports/${id}/download`;
export const aiaasGetUsersAccess = "/api/backend/aiaas/users-access";
export const aiaasRevokeAccess = (id: number) => `/api/backend/aiaas/requests/${id}/revoke`;
export const aiaasAddComment = (id: number) => `/api/backend/aiaas/requests/${id}/comment`;
export const aiaasAdminReply = (id: number) => `/api/backend/aiaas/requests/${id}/admin-reply`;

// Maintenance mode
export const maintenanceStatus = "/api/v1/auth/maintenance/status";
export const maintenanceConfigure = "/api/v1/auth/maintenance/configure";

// Notifications
export const getNotifications = "/api/v1/notifications/all";
export const markNotificationRead = (id: number) => `/api/v1/notifications/${id}/read`;
export const markAllNotificationRead = "/api/v1/notifications/read-all";
export const unreadNotificationCount = "/api/v1/notifications/unread-count";
export const deleteNotification = (id: number) => `/api/v1/notifications/${id}`;

// SLM Service (multi-tenant Small Language Model chatbots, via Nginx -> slm_service)
export const slmNewChat = (type: string) => `/api/slm/${type}/new_chat`;
export const slmQuery = (type: string) => `/api/slm/${type}/query`;
export const slmQueryStream = (type: string) => `/api/slm/${type}/query/stream`;
export const slmHistory = (type: string) => `/api/slm/${type}/history`;
export const slmRename = (type: string) => `/api/slm/${type}/rename`;
export const slmDelete = (type: string, chatId: string) =>
  `/api/slm/${type}/delete?chat_id=${encodeURIComponent(chatId)}`;

// Analytics Dashboard
export const getAnalyticsDashboard = "/api/v1/analytics/";
export const getTopActiveUsers = "/api/v1/analytics/top-active-users";
export const getUserGrowthTrend = "/api/v1/analytics/user-growth";
export const getAnalyticsHits = "/api/v1/analytics/hits";
export const getAnalyticsRegistrations = "/api/v1/analytics/registrations";
export const getAnalyticsServices = "/api/v1/analytics/services";
export const getPersonalAnalytics = "/api/v1/analytics/personal";
export const getCurrentlyActiveUsers = "/api/v1/analytics/currently-active-users";


//hospital 
export const HOSPITAL_CHAT_ACCESS = '/api/hospital/chat/access'
export const HOSPITAL_NEW_CHAT = '/api/hospital/chat/new'
export const HOSPITAL_CHAT_SESSION = '/api/hospital/chat/new';
export const HOSPITAL_CHAT_MESSAGE = '/api/hospital/chat/message';
export const HOSPITAL_CHAT_HISTORY = '/api/hospital/chat/history';
export const HOSPITAL_CHAT_DELETE = '/api/hospital/chat/delete'
export const HOSPITAL_CHAT_RENAME = '/api/hospital/chat/rename'

export const HOSPITAL_ADMIN_UPLOAD = '/api/hospital/admin/upload';
export const HOSPITAL_ADMIN_USER = '/api/hospital/admin/users'
export const HOSPITAL_ADMIN_PERMISSION = '/api/hospital/admin/permissions'
