// 'use client';
// import { useEffect, useState, useRef } from 'react';
// import { useRouter, usePathname } from 'next/navigation'; // ← Add usePathname
// import { useUserStore } from '@/lib/stores/userStore';
// import { me } from '@/lib/constants';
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
//   const pathname = usePathname(); // ← Get current path
//   const { role, _hasHydrated, setUser, clearUser } = useUserStore();
//   const [isValidating, setIsValidating] = useState(false);
//   const hasValidatedRef = useRef(false);

//   // Public pages where we should NOT redirect to IAM
//   const publicPaths = ['/login', '/signup', '/'];
//   const isPublicPage = publicPaths.includes(pathname);

//   useEffect(() => {
//     if (!_hasHydrated) return;
//     if (hasValidatedRef.current) return;
    
//     hasValidatedRef.current = true;
    
//     const validateSession = async () => {
//       setIsValidating(true);
      
//       const result = await fetchUserData();
      
//       if (result.success && result.data) {
//         setUser(result.data.id, result.data.role as 'admin' | 'user');
//       } else if (result.status === 401 || !result.success) {
//         clearUser();
//       }
      
//       setIsValidating(false);
//     };
    
//     validateSession();
//   }, [_hasHydrated, setUser, clearUser]);

//   // ← ONLY redirect if NOT on a public page
//   useEffect(() => {
//     if (!_hasHydrated || isValidating) return;
    
//     if (role === null && !isPublicPage) {
//       console.log('useAuth: Not authenticated → redirecting to IAM');
//       window.location.href = 'https://iam2.army.mil/IAM/User';
//     }
//   }, [role, _hasHydrated, isValidating, isPublicPage, pathname]); // ← add pathname

//   return {
//     isAuthenticated: role !== null,
//     role,
//     isLoading: !_hasHydrated || isValidating,
//   };
// }


'use client';
import { useEffect, useState, useRef } from 'react';
import { useRouter } from 'next/navigation';
import { useUserStore } from '@/lib/stores/userStore';
import { me } from '@/lib/constants';
import axios from 'axios';
import { useToast } from './useToast';


export function useAuth() {
  const router = useRouter();
  const { role, _hasHydrated, setUser } = useUserStore();
  const [hasCheckedAuth, setHasCheckedAuth] = useState(false);
  const [isFetching, setIsFetching] = useState(false);
  const hasFetchedRef = useRef(false);


  const { toast } = useToast();

  async function fetchUserData() {
  console.log('fetchUserData: Starting fetch to', me);
  try {
    const response = await axios.get(me, {
      withCredentials: true, 
    });
    console.log('fetchUserData: Response received', {
      status: response.status,
      data: response.data,
    });
    if(response.status === 401 ){
      toast({
        title: 'Session Timedout',
        description: 'Please login again',
      });
      setTimeout(() => {}, 1000);
      router.push('https://iam2.army.mil/IAM/User');
    }
    if (response.status === 200 && response.data) {
      const data = response.data;
      return {
        success: true,
        data: {
          id: data.id,
          role: data.role,
        },
      };
    } 
    else {
      console.warn('fetchUserData: Unexpected response', response);
      return {
        success: false,
        error: 'Unexpected response format',
      };
    }
  } catch (error) {
    if (axios.isAxiosError(error)) {
      console.error('fetchUserData: Axios error', {
        status: error.response?.status,
        statusText: error.response?.statusText,
        data: error.response?.data,
        message: error.message,
      });
      return {
        success: false,
        error: error.response?.status === 401 ? 'Unauthorized' : error.message || 'Failed to fetch user data',
        status: error.response?.status,
      };
    } else {
      console.error('fetchUserData: Unknown error', error);
      return {
        success: false,
        error: 'Network error',
      };
    }
  }
}

 async function sendConfirmationIAM(userId: string, Role: string){
   Role =(Role == 'user') ? 'User' : "Admin"
     await axios.get(`https://iam2.army.mil/IAM/singleAppConfirmLoginResponse.htm?domainName=${encodeURIComponent(userId)}&appName=EKAM%20AI&appRoleName=${encodeURIComponent(Role)}`)
}

  useEffect(() => {

    if (!_hasHydrated) {
      console.log('useAuth: Waiting for store to hydrate...');
      return;
    }
    if (hasFetchedRef.current) {
      console.log('useAuth: Already fetched, skipping');
      return;
    }
 
    hasFetchedRef.current = true;
    // Small delay to ensure cookies are set after redirect
    const fetchData = async () => {
      // Wait a bit for cookies to be available after redirect
      await new Promise(resolve => setTimeout(resolve, 100));
      setIsFetching(true);
      console.log('useAuth: Calling fetchUserData...');
      const result = await fetchUserData();
      console.log('useAuth: Fetch result', result);

      if(!result.success && result.status === 401){
        if(typeof window !== 'undefined'){
          window.location.href = 'https://iam2.army.mil/IAM/User'
        }
        return
      }
      

      if (result.success && result.data) {
      
        // Update user store with fetched data
        console.log('useAuth: Updating store with', result.data);
        setUser(result.data.id, result.data.role as 'admin' | 'user');
        // Verify store was updated
        const updatedRole = useUserStore.getState().role;
        const updatedId = useUserStore.getState().id;
        await sendConfirmationIAM(result.data.id, result.data.role);

        console.log('useAuth: Store updated - verifying', {
          updatedRole,
          updatedId,
          expectedRole: result.data.role,
          expectedId: result.data.id,
        });
        if (updatedRole !== result.data.role || updatedId !== result.data.id) {
          console.error('useAuth: Store update verification failed!');
        } else {
          console.log('useAuth: Store update verified successfully');
        }
      } else {
        console.warn('useAuth: Failed to fetch user data', {
          error: result.error,
          status: result.status,
        });
      }
      setIsFetching(false);
      // Give a small delay after fetching before checking auth
      setTimeout(() => {
        console.log('useAuth: Setting hasCheckedAuth to true');
        setHasCheckedAuth(true);
      }, 500);
    };
    fetchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [_hasHydrated, setUser, role]);

  useEffect(() => {
    console.log('useAuth: Auth check effect', {
      _hasHydrated,
      hasCheckedAuth,
      role,
      isFetching,
    });
    // Only redirect after:
    // 1. Store has rehydrated from localStorage
    // 2. User data fetch has completed
    // 3. Role is still null (user is not authenticated)
    if (_hasHydrated && hasCheckedAuth && !isFetching && role === null) {
      console.warn('useAuth: Redirecting to login - role is null after fetch');
      router.push('/login');
    } else {
      console.log('useAuth: Not redirecting', {
        reason: !_hasHydrated ? 'not hydrated' : !hasCheckedAuth ? 'not checked' : isFetching ? 'still fetching' : 'has role',
        _hasHydrated,
        hasCheckedAuth,
        isFetching,
        role,
      });
    }
  }, [role, _hasHydrated, hasCheckedAuth, isFetching, router]);
  return {
    isAuthenticated: role !== null,
    role,
    isLoading: !_hasHydrated || !hasCheckedAuth || isFetching, // Loading until hydrated, fetched, and checked
  };
}

