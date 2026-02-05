
import type { Metadata } from 'next';
import './globals.css';
import { SidebarProvider } from '@/contexts/SidebarContext';
import { ThemeProvider } from '@/contexts/ThemeContext';
import { Toaster } from '@/Components/UI/toaster';
import localFont from 'next/font/local';

const gunplay = localFont({
  src: '../../public/fonts/gunplay.regular.otf',
  variable: '--font-gunplay',
  display: 'swap',
});


export const metadata: Metadata = {
  title: 'EKAM AI',
  description: 'AI as a Service',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`antialiased ${gunplay.variable}`}>
        <ThemeProvider>
          <Toaster />
          <SidebarProvider>{children}</SidebarProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}