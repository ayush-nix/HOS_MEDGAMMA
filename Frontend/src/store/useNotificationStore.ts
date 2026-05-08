import { create } from 'zustand';

export interface Notification {
    id: number;
    title: string;
    message: string;
    is_read: boolean;
    event_type: string;
    meta: Record<string, unknown>;
    created_at: string;
}

interface NotificationState {
    notifications: Notification[];
    unreadCount: number;
    isLoading: boolean;
    setNotifications: (notifications: Notification[]) => void;
    addNotification: (notification: Notification) => void;
    removeNotification: (id: number) => void;
    markAsRead: (id: number) => void;
    markAllAsRead: () => void;
    setUnreadCount: (count: number) => void;
    setLoading: (loading: boolean) => void;
}

export const useNotificationStore = create<NotificationState>((set) => ({
    notifications: [],
    unreadCount: 0,
    isLoading: false,
    setNotifications: (notifications) =>
        set({
            notifications: (notifications ?? []).filter(
                (n): n is Notification => n != null && typeof n.id === 'number'
            ),
        }),
    addNotification: (notification) =>
        set((state) => {
            if (!notification) return state;
            const incoming = notification as Partial<Notification> & { id: number };
            if (typeof incoming.id !== 'number') return state;

            const normalized: Notification = {
                ...incoming,
                is_read: typeof incoming.is_read === 'boolean' ? incoming.is_read : false,
                created_at: incoming.created_at ?? new Date().toISOString(),
                meta: incoming.meta ?? {},
                event_type: incoming.event_type ?? 'unknown',
                title: incoming.title ?? 'Notification',
                message: incoming.message ?? '',
            };

            // Avoid duplicates based on ID if already exist
            if (state.notifications.some((n) => n.id === normalized.id)) {
                return state;
            }
            return {
                notifications: [normalized, ...state.notifications],
                unreadCount: state.unreadCount + (normalized.is_read ? 0 : 1),
            };
        }),
    removeNotification: (id) =>
        set((state) => {
            const current = state.notifications.filter((n) => n != null);
            const notificationToRemove = current.find((n) => n.id === id);
            const updatedNotifications = current.filter((n) => n.id !== id);
            
            // Decrease unread count if the removed notification was unread
            const wasUnread = notificationToRemove && !notificationToRemove.is_read;
            
            return {
                notifications: updatedNotifications,
                unreadCount: wasUnread ? Math.max(0, state.unreadCount - 1) : state.unreadCount,
            };
        }),
    markAsRead: (id) =>
        set((state) => {
            const current = state.notifications.filter((n) => n != null);
            const updated = current.map((n) =>
                n.id === id ? { ...n, is_read: true } : n
            );
            const wasUnread = current.find((n) => n.id === id && !n.is_read);
            return {
                notifications: updated,
                unreadCount: wasUnread ? Math.max(0, state.unreadCount - 1) : state.unreadCount,
            };
        }),
    markAllAsRead: () =>
        set((state) => ({
            notifications: state.notifications.filter((n) => n != null).map((n) => ({ ...n, is_read: true })),
            unreadCount: 0,
        })),
    setUnreadCount: (unreadCount) => set({ unreadCount }),
    setLoading: (isLoading) => set({ isLoading }),
}));
