// 'use client';
// import { useEffect, useState, useRef } from 'react';
// import { useRouter, usePathname } from 'next/navigation';
// import { useUserStore } from '@/lib/stores/userStore';
// import { me, maintenanceStatus } from '@/lib/constants';
// import axios from 'axios';

// /**
//  * Fetch user data from backend using cookies
//  */
// export async function fetchUserData() {
//   try {
//     const response = await axios.get(me, {
//       withCredentials: true,
//     });

//     if (response.status === 200 && response.data) {
//       return {
//         success: true,
//         data: {
//           id: response.data.id,
//           role: response.data.role,
//         },
//       };
//     }

//     return {
//       success: false,
//       error: 'Unexpected response format',
//     };
//   } catch (error) {
//     if (axios.isAxiosError(error)) {
//       return {
//         success: false,
//         error: error.response?.status === 401 ? 'Unauthorized' : error.message || 'Failed to fetch user data',
//         status: error.response?.status,
//       };
//     }

//     return {
//       success: false,
//       error: 'Network error',
//     };
//   }
// }

// export function useAuth() {
//   const router = useRouter();
//   const pathname = usePathname();
//   const { role, _hasHydrated, setUser, clearUser } = useUserStore();
//   const [isValidating, setIsValidating] = useState(false);
//   // Tracks whether the first async validation has fully completed.
//   // The redirect effect must NOT fire before this is true — prevents the race
//   // condition where the second effect reads isValidating=false on the initial
//   // render before the first effect's async setIsValidating(true) has fired.
//   const [validationCompleted, setValidationCompleted] = useState(false);
//   const hasValidatedRef = useRef(false);

//   const publicPaths = ['/login', '/signup', '/', '/maintenance'];
//   const isPublicPage = publicPaths.some((p) => pathname === p || pathname.startsWith(p + '/'));

//   useEffect(() => {
//     if (!_hasHydrated) return;
//     if (hasValidatedRef.current) return;

//     hasValidatedRef.current = true;

//     const validateSession = async () => {
//       setIsValidating(true);

//       const result = await fetchUserData();

//       if (result.success && result.data) {
//         setUser(result.data.id, result.data.role as 'admin' | 'user');
//         // /me is exempt from maintenance middleware — auth succeeds even during
//         // maintenance. Explicitly check for non-admin users and block them.
//         if (result.data.role !== 'admin') {
//           try {
//             const res = await axios.get(maintenanceStatus);
//             if (res.data?.maintenance_mode) {
//               setIsValidating(false);
//               setValidationCompleted(true);
//               router.push('/maintenance');
//               return;
//             }
//           } catch {
//             // If the check fails, allow through rather than blocking the user
//           }
//         }
//       } else if (result.status === 401 || !result.success) {
//         clearUser();
//       }

//       setIsValidating(false);
//       setValidationCompleted(true);
//     };

//     validateSession();
//   }, [_hasHydrated, setUser, clearUser, router]);

//   // Only runs after validateSession() fully completes (validationCompleted=true).
//   // This prevents the race condition: without this gate, the effect would fire on
//   // the initial render with isValidating=false (its initial value) before the
//   // async setIsValidating(true) inside validateSession() had a chance to run.
//   useEffect(() => {
//     if (!_hasHydrated || isValidating || !validationCompleted) return;

//     if (role === null && !isPublicPage) {
//       const checkMaintenanceAndRedirect = async () => {
//         try {
//           const res = await fetch('/api/v1/auth/maintenance/status', {
//             cache: 'no-store',
//           });
//           if (res.ok) {
//             const data = await res.json();
//             router.push(data.maintenance_mode ? '/maintenance' : '/login');
//           } else {
//             router.push('/login');
//           }
//         } catch {
//           router.push('/login');
//         }
//       };

//       checkMaintenanceAndRedirect();
//     }
//   }, [role, _hasHydrated, isValidating, validationCompleted, isPublicPage, pathname, router]);

//   return {
//     isAuthenticated: role !== null,
//     role,
//     // Include !validationCompleted so consumers stay in loading state on the
//     // initial render before the first validation attempt has finished.
//     isLoading: !_hasHydrated || isValidating || !validationCompleted,
//   };
// }


// =============================================================================
// PRODUCTION CODE (uncomment this block and comment the above for deployment)
// =============================================================================
//
'use client';
import { useEffect, useState, useRef } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { useUserStore } from '@/lib/stores/userStore';
import { me, maintenanceStatus } from '@/lib/constants';
import axios from 'axios';
import { useToast } from './useToast';

const IAM_CONFIRMATION_TIMEOUT_MS = 3000;

export async function fetchUserData() {
  try {
    const response = await axios.get(me, {
      withCredentials: true,
    });
    if (response.status === 200 && response.data) {
      return {
        success: true,
        data: {
          id: response.data.id,
          role: response.data.role,
        },
      };
    }
    return {
      success: false,
      error: 'Unexpected response format',
    };
  } catch (error) {
    if (axios.isAxiosError(error)) {
      return {
        success: false,
        error: error.response?.status === 401 ? 'Unauthorized' : error.message || 'Failed to fetch user data',
        status: error.response?.status,
      };
    }
    return {
      success: false,
      error: 'Network error',
    };
  }
}

async function checkMaintenanceActive(): Promise<boolean> {
  try {
    const res = await axios.get(maintenanceStatus);
    return res.data?.maintenance_mode === true;
  } catch {
    return false;
  }
}

async function sendConfirmationIAM(userId: string, userRole: string) {
  try {
    const roleName = userRole === 'user' ? 'User' : 'Admin';
    await axios.get(
      `https://iam2.army.mil/IAM/singleAppConfirmLoginResponse.htm?domainName=${encodeURIComponent(userId)}&appName=EKAM%20AI&appRoleName=${encodeURIComponent(roleName)}`,
      {
        timeout: IAM_CONFIRMATION_TIMEOUT_MS,
      }
    );
  } catch {
    // IAM confirmation is best-effort; don't break the auth flow
  }
}

export function useAuth() {
  const router = useRouter();
  const pathname = usePathname();
  const { role, _hasHydrated, setUser, clearUser } = useUserStore();
  const [hasCheckedAuth, setHasCheckedAuth] = useState(false);
  const [isFetching, setIsFetching] = useState(false);
  const hasFetchedRef = useRef(false);
  const { toast } = useToast();

  const publicPaths = ['/login', '/signup', '/', '/maintenance'];
  const isPublicPage = publicPaths.some((p) => pathname === p || pathname.startsWith(p + '/'));

  useEffect(() => {
    if (!_hasHydrated) return;
    if (hasFetchedRef.current) return;
    hasFetchedRef.current = true;

    const fetchData = async () => {
      setIsFetching(true);

      const result = await fetchUserData();

      if (!result.success && result.status === 401) {
        clearUser();
        toast({
          title: 'Session Timeout',
          description: 'Please login again',
        });
        setIsFetching(false);
        setHasCheckedAuth(true);
        return;
      }

      if (result.success && result.data) {
        setUser(result.data.id, result.data.role as 'admin' | 'user');

        // /me is exempt from the maintenance middleware, so auth always
        // succeeds.  For non-admin users we need an explicit check.
        if (result.data.role !== 'admin') {
          const inMaintenance = await checkMaintenanceActive();
          if (inMaintenance) {
            setIsFetching(false);
            setHasCheckedAuth(true);
            if (pathname !== '/maintenance') {
              router.push('/maintenance');
            }
            return;
          }
        }

        // Keep IAM confirmation best-effort and off the critical loading path.
        void sendConfirmationIAM(result.data.id, result.data.role);
      } else if (!result.success && result.status !== 401) {
        clearUser();
      }

      setIsFetching(false);
      setHasCheckedAuth(true);
    };

    fetchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [_hasHydrated, setUser, clearUser, role, pathname, router, toast]);

  useEffect(() => {
    if (_hasHydrated && hasCheckedAuth && !isFetching && role === null && !isPublicPage) {
      router.push('/login');
    }
  }, [role, _hasHydrated, hasCheckedAuth, isFetching, router, isPublicPage]);

  return {
    isAuthenticated: role !== null,
    role,
    isLoading: !_hasHydrated || !hasCheckedAuth || isFetching,
  };
}
