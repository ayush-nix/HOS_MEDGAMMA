import { useEffect, useCallback, useState } from 'react';

/**
 * Hook to manage object URLs for file blobs
 * Automatically handles creation and cleanup
 */
export const useFileUrl = (initialUrl: string | null = null) => {
  const [url, setUrl] = useState<string | null>(initialUrl);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (url) {
        URL.revokeObjectURL(url);
      }
    };
  }, [url]);

  const createUrl = useCallback((blob: Blob): string => {
    return URL.createObjectURL(blob);
  }, []);

  const updateUrl = useCallback((blob: Blob | null): void => {
    setUrl(prev => {
      if (prev) URL.revokeObjectURL(prev);
      return blob ? URL.createObjectURL(blob) : null;
    });
  }, []);

  const clearUrl = useCallback((): void => {
    setUrl(prev => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, []);

  return { url, createUrl, updateUrl, clearUrl };
};
