'use client';

import Sidebar from '@/Components/Layout/Sidebar';
import ArmyBackground from '@/Components/UI/ArmyBackground';
import { useSidebar } from '@/contexts/SidebarContext';
import { useAuth } from '@/Hooks/useAuth';
import { useEffect } from 'react';
import { connectLogoutWebSocket, disconnectLogoutWebSocket } from '@/Hooks/useLogoutWebsocket';
import { useUserStore } from '@/lib/stores/userStore';
import { useRouter } from 'next/navigation';

export default function Layout({ children }: { children: React.ReactNode }) {
  const { isCollapsed } = useSidebar();
  const { isAuthenticated, isLoading } = useAuth();
  const { id } = useUserStore();
  const router = useRouter()

  useEffect(()=> {
   if (isAuthenticated && id) {
     connectLogoutWebSocket(id, (url)=> router.push(url) );
      
      return () => {
        disconnectLogoutWebSocket();
      };
    }
  }, [isAuthenticated, id, router])

  // Show loading state while auth is being validated
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-army-green-dark">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-army-gold mx-auto mb-4"></div>
          <p className="text-army-gold text-lg">Authenticating...</p>
        </div>
      </div>
    );
  }

  // Don't render protected content if not authenticated (redirect will happen automatically)
  if (!isAuthenticated) {
    return null;
  }

  return (
    <ArmyBackground variant="minimal">
      <div className="min-h-screen flex relative">
        <Sidebar />
        <main
          className={`flex-1 transition-all duration-300 ease-in-out relative z-10 ${
            isCollapsed ? 'ml-32' : 'ml-64'
          }`}
        >
          <div className="min-h-screen">{children}</div>
        </main>
      </div>
    </ArmyBackground>
  );
}


