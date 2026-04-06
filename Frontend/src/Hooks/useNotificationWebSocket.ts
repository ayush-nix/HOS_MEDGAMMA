import { useEffect, useRef, useCallback } from 'react';
import { useNotificationStore } from '../store/useNotificationStore';

export const useNotificationWebSocket = (userId: string | null) => {
    const socketRef = useRef<WebSocket | null>(null);
    const { addNotification, setUnreadCount } = useNotificationStore();

    const userIdRef = useRef<string | null>(null);

    const connect = useCallback(() => {
        if (!userId) return;

        // If userId changed, close existing socket to reconnect with new ID context
        if (userIdRef.current && userIdRef.current !== userId) {
            console.log(`Notification WS: User ID changed from ${userIdRef.current} to ${userId}. Reconnecting...`);
            if (socketRef.current) {
                socketRef.current.close();
                socketRef.current = null;
            }
        }
        userIdRef.current = userId;

        if (socketRef.current?.readyState === WebSocket.OPEN ||
            socketRef.current?.readyState === WebSocket.CONNECTING) return;

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/api/v1/notifications/ws`;

        console.log(`Connecting to Notification WS: ${wsUrl}`);
        const socket = new WebSocket(wsUrl);

        socket.onopen = () => {
            console.log('Notification WebSocket connected');
        };

        socket.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'notification') {
                    // Backend sends a "flat" payload: { type: "notification", id, title, message, ... }
                    // But some clients may send/expect it wrapped in { payload: {...} }.
                    const raw = data.payload ?? data;
                    if (!raw) return;

                    // Normalize into the store's expected shape.
                    addNotification({
                        id: raw.id,
                        title: raw.title ?? raw.event_type ?? 'Notification',
                        message: raw.message ?? '',
                        is_read: typeof raw.is_read === 'boolean' ? raw.is_read : false,
                        event_type: raw.event_type ?? 'unknown',
                        meta: raw.meta ?? {},
                        created_at: raw.created_at ?? new Date().toISOString(),
                    } as any);
                } else if (data.type === 'unread_count') {
                    setUnreadCount(data.count ?? data.unread_count ?? 0);
                }
            } catch (err) {
                console.error('Error parsing notification message:', err);
            }
        };

        socket.onclose = (event) => {
            if (userIdRef.current === userId) {
                console.log(`Notification WebSocket closed (code: ${event.code}). Retrying in 5s...`);
                setTimeout(connect, 5000);
            } else {
                console.log('Notification WebSocket closed due to user change.');
            }
            socketRef.current = null;
        };

        socket.onerror = (err) => {
            console.error('Notification WebSocket error:', err);
            // socket.close() will trigger the onclose retry logic
        };

        socketRef.current = socket;
    }, [userId, addNotification, setUnreadCount]);

    useEffect(() => {
        connect();
        return () => {
            if (socketRef.current) {
                socketRef.current.close();
            }
        };
    }, [connect]);

    return socketRef.current;
};
