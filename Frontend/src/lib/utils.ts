import { clsx, ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}


export const clearAllLocalStorage = () => {
  try {

    localStorage.removeItem('doc-query-store');
    localStorage.removeItem('chat-store');
    localStorage.removeItem('user-storage');
    localStorage.removeItem('sop-compendium-store');
    

    localStorage.removeItem('user');
    
    
    const keysToRemove: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key) {
        keysToRemove.push(key);
      }
    }
    
    
    keysToRemove.forEach(key => {
      if (key !== 'theme') {
        localStorage.removeItem(key);
      }
    });
    
    console.log('All localStorage data cleared successfully');
  } catch (error) {
    console.error('Error clearing localStorage:', error);
  }
};

export const sessionLoggedOut = (
  error: unknown,
  toast: (args: { title: string; description: string }) => void,
  router: { push: (path: string) => void }
) => {
  const status =
    typeof error === 'object' && error !== null && 'status' in error
      ? (error as { status?: number }).status
      : undefined;
  if (status == 401) {

    clearAllLocalStorage();
    
    try { sessionStorage.setItem('entrySource', 'sessionLoggedOut'); } catch {}

    toast({
      title: 'Session Timedout',
      description: 'Please login again',
    });
    setTimeout(() => {}, 1000);
    router.push('https://iam2.army.mil/IAM/User');
  } else {
    console.log('Error', error);
  }
};
