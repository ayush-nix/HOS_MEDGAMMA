'use client';
import React, { useState, useEffect } from 'react';
import { Button } from '../UI/Button';
import { Menu, X } from 'lucide-react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useUserStore } from '@/lib/stores/userStore';
import { clearAllLocalStorage } from '@/lib/utils';

const Header = () => {
  const {clearUser} = useUserStore()


  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [user, setUser] = useState<{
    name: string;
    email: string;
    role: string;
  } | null>(null);
  const [isScrolled, setIsScrolled] = useState(false);
  const router = useRouter();

  useEffect(() => {
    const storedUser = localStorage.getItem('user');
    if (storedUser) {
      setUser(JSON.parse(storedUser));
    }

    const handleScroll = () => {
      if (window.scrollY > 10) {
        setIsScrolled(false);
      } else {
        setIsScrolled(true);
      }
    };

    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  const toggleMenu = () => {
    setIsMenuOpen(!isMenuOpen);
  };

  const handleLogout = () => {
    // Clear all localStorage data on logout
    clearAllLocalStorage();
    setUser(null);
    clearUser();
    router.push('/')
  };

  const scrollToSection = (sectionId: string) => {
    const element = document.getElementById(sectionId);
    if (element) {
      element.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    }
    setIsMenuOpen(false);
  };

  return (
    <header
      className={`w-[95%] fixed top-6 left-1/2 -translate-x-1/2 border-shadow-lg
        border-[#C0BBF7] 
        border-2 rounded-lg
        z-50 transition-all duration-300 ${
          isScrolled ? 'bg-white/95 backdrop-blur-md shadow-sm' : 'bg-white/80 backdrop-blur-sm'
        }`}
    >
      <div className="container mx-auto px-4 py-4 flex items-center justify-between">
        <div className="flex items-center">
          <Link href="/" className="text-2xl font-bold text-army-olive">
            <span className="font-sans">EKAM AI</span>
          </Link>
        </div>

        <nav className="hidden md:flex items-center space-x-8 text-lg">
          <Link
            href="/"
            className="text-black hover:text-army-olive transition-colors font-medium"
            onClick={() => scrollToSection('hero')}
          >
            Home
          </Link>
          <button
            onClick={() => scrollToSection('about')}
            className="text-black hover:text-army-olive transition-colors font-medium cursor-pointer"
          >
            About
          </button>
          <button
            onClick={() => scrollToSection('features')}
            className="text-black hover:text-army-olive transition-colors font-medium cursor-pointer"
          >
            Features
          </button>
          <button
            onClick={() => scrollToSection('how-it-works')}
            className=" hover:text-army-olive transition-colors font-medium cursor-pointer text-black"
          >
            How it works
          </button>
        </nav>

        <div className="hidden md:flex items-center gap-3">
          {user ? (
            <div className="flex items-center gap-4">
              <Button
                bg-gradient-to-r
                from-army-olive
                to-army-forest
                onClick={() => router.push('/dashboard')}
              >
                Dashboard
              </Button>
              <Button
                onClick={handleLogout}
                className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
              >
                Logout
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-3 ">
              <Button
                asChild
                className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all text-white"
              >
                <Link href="/login">Login</Link>
              </Button>
              <Button
                className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
                asChild
              >
                <Link href="/signup">Create Account</Link>
              </Button>
            </div>
          )}
        </div>

        <button
          className="md:hidden text-gray-600 hover:text-gray-900 focus:outline-none"
          onClick={toggleMenu}
        >
          {isMenuOpen ? <X size={24} /> : <Menu size={24} />}
        </button>
      </div>

      {isMenuOpen && (
        <div className="md:hidden bg-white/95 backdrop-blur-md border-t py-4 px-4 shadow-md">
          <nav className="flex flex-col space-y-4">
            <Link
              href="/"
              className="text-popover-foreground hover:text-army-olive transition-colors font-medium"
              onClick={toggleMenu}
            >
              Home
            </Link>
            <button
              onClick={() => scrollToSection('about')}
              className="text-popover-foreground hover:text-army-olive transition-colors font-medium text-left"
            >
              About
            </button>
            <button
              onClick={() => scrollToSection('features')}
              className="text-popover-foreground hover:text-army-olive transition-colors font-medium text-left"
            >
              Features
            </button>
            <button
              onClick={() => scrollToSection('how-it-works')}
              className="text-popover-foreground hover:text-army-olive transition-colors font-medium text-left"
            >
              How it works
            </button>
            <div className="pt-2 flex flex-col space-y-2">
              {user ? (
                <>
                  <Button
                    className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
                    asChild
                    onClick={() => {
                      router.push('/dashboard');
                      toggleMenu();
                    }}
                  >
                    Dashboard
                  </Button>
                  <Button
                    onClick={handleLogout}
                    asChild
                    className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
                  >
                    Logout
                  </Button>
                </>
              ) : (
                <>
                  <Button
                    className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
                    asChild
                  >
                    <Link href="/login" onClick={toggleMenu}>
                      Login
                    </Link>
                  </Button>
                  <Button
                    className="bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all"
                    asChild
                  >
                    <Link href="/signup" onClick={toggleMenu}>
                      Get Started
                    </Link>
                  </Button>
                </>
              )}
            </div>
          </nav>
        </div>
      )}
    </header>
  );
};

export default Header;
