'use client';

import React, { useEffect } from 'react';
import { useNotificationStore, Notification } from '../../store/useNotificationStore';
import { useUserStore } from '@/lib/stores/userStore';
import axios from "axios";
import { getNotifications, markNotificationRead, markAllNotificationRead, deleteNotification } from '@/lib/constants';
import { Check, Bell, MessageSquare, ShieldAlert, FileText, Info, Trash2 } from 'lucide-react';

interface NotificationPanelProps {
    onClose: () => void;
}

const NotificationPanel: React.FC<NotificationPanelProps> = ({ onClose }) => {
    const { notifications, setNotifications, markAsRead, markAllAsRead, removeNotification, isLoading, setLoading } = useNotificationStore();
    const { role } = useUserStore();
    const safeNotifications: Notification[] = notifications.filter((n): n is Notification => n != null);
    const isAdmin = role === 'admin';

    const fetchNotifications = async () => {
        setLoading(true);
        try {
            const response = await axios.get(getNotifications, {withCredentials: true});
            setNotifications(response.data.notifications);
        } catch (err) {
            console.error('Failed to fetch notifications:', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchNotifications();
    }, [setNotifications, setLoading]);

    const handleMarkAsRead = async (id: number) => {
        try {
            await axios.patch(markNotificationRead(id), {withCredentials: true});
            markAsRead(id);
        } catch (err) {
            console.error('Failed to mark notification as read:', err);
        }
    };

    const handleMarkAllAsRead = async () => {
        try {
            await axios.patch(markAllNotificationRead, {withCredentials: true});
            markAllAsRead();
        } catch (err) {
            console.error('Failed to mark all as read:', err);
        }
    };

    const handleDeleteNotification = async (id: number) => {
        if (!isAdmin) return;

        try {
            const response = await axios.delete(deleteNotification(id), {withCredentials: true});
            if (response.status === 200) {
                removeNotification(id);
            }
        } catch (err) {
            console.error('Failed to delete notification:', err);

            if (axios.isAxiosError(err)) {
                if (err.response?.status === 404) {
                    removeNotification(id);
                } else if (err.response?.status === 403) {
                    alert('Access denied. Admin privileges required.');
                } else {
                    alert(`Failed to delete notification. Error: ${err.response?.status} ${err.response?.statusText}`);
                }
            } else {
                alert('Failed to delete notification. Please try again.');
            }
        }
    };

    const getIcon = (type: string) => {
        switch (type) {
            case 'feedback_submitted': return <MessageSquare className="w-5 h-5 text-blue-400" />;
            case 'feedback_status_change': return <Info className="w-5 h-5 text-yellow-400" />;
            case 'feedback_reply': return <MessageSquare className="w-5 h-5 text-green-400" />;
            case 'aiaas_request_submitted': return <Bell className="w-5 h-5 text-purple-400" />;
            case 'aiaas_approved': return <Check className="w-5 h-5 text-green-500" />;
            case 'aiaas_rejected': return <ShieldAlert className="w-5 h-5 text-red-400" />;
            case 'aiaas_report_ready': return <FileText className="w-5 h-5 text-blue-500" />;
            default: return <Bell className="w-5 h-5 text-gray-400" />;
        }
    };

    // Add this function inside your component or outside
    const formatDistanceToNowSimple = (date: Date): string => {
    const now = new Date();
    const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);

    if (diffInSeconds < 60) return 'just now';
    if (diffInSeconds < 3600) return `${Math.floor(diffInSeconds / 60)} minutes ago`;
    if (diffInSeconds < 86400) return `${Math.floor(diffInSeconds / 3600)} hours ago`;
    if (diffInSeconds < 2592000) return `${Math.floor(diffInSeconds / 86400)} days ago`;
    if (diffInSeconds < 31536000) return `${Math.floor(diffInSeconds / 2592000)} months ago`;
    
    return `${Math.floor(diffInSeconds / 31536000)} years ago`;
    };

    return (
        <div className="bg-gray-900 border border-gray-800 rounded-lg shadow-2xl overflow-hidden flex flex-col max-h-[500px]">
            <div className="p-4 border-b border-gray-800 flex justify-between items-center gap-2 bg-gray-900/50">
                <h3 className="text-sm font-semibold text-white">Notifications</h3>
                <div className="flex items-center gap-3 shrink-0">
                    {safeNotifications.some(n => !n.is_read) && (
                        <button
                            type="button"
                            onClick={handleMarkAllAsRead}
                            className="text-xs text-blue-400 hover:text-blue-300 transition-colors"
                        >
                            Mark all read
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={onClose}
                        className="text-xs text-gray-400 hover:text-white transition-colors"
                        aria-label="Close notifications"
                    >
                        Close
                    </button>
                </div>
            </div>

            <div className="overflow-y-auto flex-1 custom-scrollbar">
                {isLoading && (
                    <div className="p-8 text-center text-gray-500 text-sm">Loading...</div>
                )}
                {!isLoading && safeNotifications.length === 0 && (
                    <div className="p-8 text-center text-gray-500 text-sm">No notifications yet.</div>
                )}
                {safeNotifications.map((notification) => (
                    <div
                        key={notification.id}
                        className={`p-4 border-b border-gray-800/50 hover:bg-gray-800/30 transition-colors flex gap-3 ${!notification.is_read ? 'bg-blue-500/5' : ''
                            }`}
                    >
                        <div className="mt-1 flex-shrink-0">
                            {getIcon(notification.event_type)}
                        </div>
                        <div 
                            className="flex-1 min-w-0 cursor-pointer" 
                            onClick={() => !notification.is_read && handleMarkAsRead(notification.id)}
                        >
                            <div className="flex justify-between items-start gap-2">
                                <p className={`text-sm font-medium truncate ${notification.is_read ? 'text-gray-300' : 'text-white'}`}>
                                    {notification.title}
                                </p>
                                <span className="text-[10px] text-gray-500 whitespace-nowrap mt-0.5">
                                    {formatDistanceToNowSimple(new Date(notification.created_at))}
                                </span>
                            </div>
                            <p className="text-xs text-gray-400 mt-1 line-clamp-2">
                                {notification.message}
                            </p>
                        </div>
                        <div className="flex items-start gap-1 flex-shrink-0">
                            {isAdmin && (
                                <button
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        handleDeleteNotification(notification.id);
                                    }}
                                    className="p-1 text-gray-500 hover:text-red-400 transition-colors rounded"
                                    title="Delete notification"
                                >
                                    <Trash2 className="w-3 h-3" />
                                </button>
                            )}
                            {!notification.is_read && (
                                <div className="w-2 h-2 rounded-full bg-blue-500 mt-2" />
                            )}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default NotificationPanel;
