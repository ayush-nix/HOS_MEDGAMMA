'use client';

import React, { useState, useEffect, useRef } from 'react';
import { Bell } from 'lucide-react';
import { useNotificationStore } from '../../store/useNotificationStore';
import NotificationPanel from './NotificationPanel';
import axios from "axios";
import { unreadNotificationCount } from '@/lib/constants';

const NotificationBell: React.FC = () => {
    const [isOpen, setIsOpen] = useState(false);
    const { unreadCount, setUnreadCount } = useNotificationStore();
    const bellRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        // Initial fetch of unread count
        const fetchUnreadCount = async () => {
            try {
                const response = await axios.get(unreadNotificationCount, {withCredentials: true});
                setUnreadCount(response.data.unread_count);
            } catch (err) {
                console.error('Failed to fetch unread count:', err);
            }
        };
        fetchUnreadCount();
    }, [setUnreadCount]);

    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (bellRef.current && !bellRef.current.contains(event.target as Node)) {
                setIsOpen(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    return (
        <div className="relative" ref={bellRef}>
            <button
                onClick={() => setIsOpen(!isOpen)}
                className="relative p-2 text-gray-400 hover:text-white transition-colors duration-200 focus:outline-none"
                aria-label="Notifications"
            >
                <Bell className="w-6 h-6" />
                {unreadCount > 0 && (
                    <span className="absolute top-1 right-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white">
                        {unreadCount > 99 ? '99+' : unreadCount}
                    </span>
                )}
            </button>

            {isOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 z-50">
                    <NotificationPanel onClose={() => setIsOpen(false)} />
                </div>
            )}
        </div>
    );
};

export default NotificationBell;
