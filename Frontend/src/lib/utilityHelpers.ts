import axios from 'axios';
import { toast } from '@/Hooks/useToast';

/**
 * Common utilities for PDF/file conversion operations
 */

export interface ConversionOptions {
  endpoint: string;
  fileName: string;
  mimeType: string;
  withCredentials?: boolean;
}

export interface ConversionResult {
  url: string;
  blob: Blob;
}

/**
 * Generic file conversion handler
 */
export const convertFile = async (
  file: File | File[],
  options: ConversionOptions
): Promise<ConversionResult> => {
  try {
    const formData = new FormData();

    if (Array.isArray(file)) {
      file.forEach((f) => formData.append('files', f));
    } else {
      formData.append('file', file);
    }

    const response = await axios.post(options.endpoint, formData, {
      responseType: 'blob',
      withCredentials: options.withCredentials ?? true,
    });

    const blob = new Blob([response.data], { type: options.mimeType });
    const url = URL.createObjectURL(blob);

    return { url, blob };
  } catch (error) {
    const message =
      error instanceof Error
        ? error.message
        : `Failed to convert file. Please try again.`;
    throw new Error(message);
  }
};

/**
 * Download file from object URL
 */
export const downloadFile = (url: string, fileName: string): void => {
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
};

/**
 * Extract file extension from filename
 */
export const getFileExtension = (fileName: string): string => {
  return fileName.substring(fileName.lastIndexOf('.') + 1).toLowerCase();
};

/**
 * Format file size for display
 */
export const formatFileSize = (bytes: number): string => {
  const mb = bytes / (1024 * 1024);
  return mb >= 0.1 ? `${mb.toFixed(2)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
};

/**
 * Calculate reduction percentage
 */
export const calculateReduction = (original: number, compressed: number): string => {
  if (original === 0) return '0%';
  return `${(((original - compressed) / original) * 100).toFixed(1)}%`;
};

/**
 * Revoke object URL safely
 */
export const revokeUrl = (url: string | null): null => {
  if (url) URL.revokeObjectURL(url);
  return null;
};

/**
 * Clamp text input to a maximum length
 */
let lastTextLimitToastAt = 0;

export const clampTextInput = (value: string, maxChars: number): string => {
  if (maxChars <= 0) return '';
  if (value.length >= maxChars && typeof window !== 'undefined') {
    const now = Date.now();
    if (now - lastTextLimitToastAt > 2500) {
      toast({
        title: 'Character limit reached',
        description: `Maximum ${maxChars} characters allowed.`,
        variant: 'destructive',
      });
      lastTextLimitToastAt = now;
    }
  }
  if (value.length <= maxChars) return value;
  return value.slice(0, maxChars);
};

/**
 * Maximum file size in bytes (50MB)
 */
export const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50MB in bytes

/**
 * Validate file extension
 */
export const validateFileExtension = (
  fileName: string,
  allowedExtensions: string[]
): { valid: boolean; error?: string } => {
  const extension = fileName.substring(fileName.lastIndexOf('.')).toLowerCase();
  
  if (!allowedExtensions.includes(extension)) {
    const extensionList = allowedExtensions.join(', ').toUpperCase();
    return {
      valid: false,
      error: `Invalid file type. Please upload ${extensionList} file(s) only.`,
    };
  }
  
  return { valid: true };
};

/**
 * Validate file size
 */
export const validateFileSize = (
  file: File,
  maxSize: number = MAX_FILE_SIZE
): { valid: boolean; error?: string } => {
  if (file.size > maxSize) {
    const maxSizeMB = maxSize / (1024 * 1024);
    const fileSizeMB = (file.size / (1024 * 1024)).toFixed(2);
    return {
      valid: false,
      error: `File size (${fileSizeMB}MB) exceeds the maximum allowed size of ${maxSizeMB}MB.`,
    };
  }
  
  return { valid: true };
};

const normalizeExtensions = (allowedExtensions: string[]): string[] => {
  return allowedExtensions.map((ext) => {
    const lowered = ext.trim().toLowerCase();
    return lowered.startsWith('.') ? lowered : `.${lowered}`;
  });
};

/**
 * Validate file size and extension in one call
 */
export const validateUploadLimit = (
  file: File,
  maxBytes: number,
  allowedExtensions?: string[]
): { valid: boolean; error?: string } => {
  if (allowedExtensions && allowedExtensions.length > 0) {
    const extensionCheck = validateFileExtension(
      file.name,
      normalizeExtensions(allowedExtensions)
    );
    if (!extensionCheck.valid) {
      return extensionCheck;
    }
  }

  const sizeCheck = validateFileSize(file, maxBytes);
  if (!sizeCheck.valid) {
    return sizeCheck;
  }

  return { valid: true };
};

/**
 * Validate file (extension and size)
 */
export const validateFile = (
  file: File,
  allowedExtensions: string[],
  maxSize: number = MAX_FILE_SIZE
): { valid: boolean; error?: string } => {
  return validateUploadLimit(file, maxSize, allowedExtensions);
};
