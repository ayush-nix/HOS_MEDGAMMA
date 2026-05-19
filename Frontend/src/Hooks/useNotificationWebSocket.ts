import { useEffect, useRef, useCallback } from 'react';
import { useNotificationStore } from '../store/useNotificationStore';

export const useNotificationWebSocket = (userId: string | null) => {
    const socketRef = useRef<WebSocket | null>(null);
    const retryTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const retryAttemptRef = useRef(0);
    const reconnectLockRef = useRef(false);
    const connectRef = useRef<() => void>(() => {});
    const { addNotification, setUnreadCount } = useNotificationStore();

    const userIdRef = useRef<string | null>(null);

    const clearRetryTimer = useCallback(() => {
        if (retryTimeoutRef.current) {
            clearTimeout(retryTimeoutRef.current);
            retryTimeoutRef.current = null;
        }
    }, []);

    const isSessionStillValid = useCallback(async () => {
        try {
            const response = await fetch('/api/v1/auth/me', {
                method: 'GET',
                credentials: 'include',
                cache: 'no-store',
            });
            return response.status === 200;
        } catch {
            // Network hiccup or temporary backend unreachability.
            // Treat as transient and allow reconnect with backoff.
            return true;
        }
    }, []);

    const scheduleReconnect = useCallback(async () => {
        if (reconnectLockRef.current) return;
        reconnectLockRef.current = true;

        try {
            if (!userIdRef.current) return;

            const isAuthorized = await isSessionStillValid();
            if (!isAuthorized) {
                clearRetryTimer();
                retryAttemptRef.current = 0;
                console.warn('Notification WS: auth/session invalid, reconnect halted.');
                return;
            }

            const retryDelayMs = Math.min(30000, 5000 * (2 ** retryAttemptRef.current));
            retryAttemptRef.current += 1;
            clearRetryTimer();

            // console.log(`Notification WebSocket closed. Retrying in ${Math.round(retryDelayMs / 1000)}s...`);
            retryTimeoutRef.current = setTimeout(() => {
                reconnectLockRef.current = false;
                connectRef.current();
            }, retryDelayMs);
        } finally {
            if (!retryTimeoutRef.current) {
                reconnectLockRef.current = false;
            }
        }
    }, [clearRetryTimer, isSessionStillValid]);

    const connect = useCallback(() => {
        if (!userId) return;

        // If userId changed, close existing socket to reconnect with new ID context
        if (userIdRef.current && userIdRef.current !== userId) {
            // console.log(`Notification WS: User ID changed from ${userIdRef.current} to ${userId}. Reconnecting...`);
            if (socketRef.current) {
                socketRef.current.close();
                socketRef.current = null;
            }
            clearRetryTimer();
            retryAttemptRef.current = 0;
            reconnectLockRef.current = false;
        }
        userIdRef.current = userId;

        if (socketRef.current?.readyState === WebSocket.OPEN ||
            socketRef.current?.readyState === WebSocket.CONNECTING) return;

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/api/v1/notifications/ws`;

        // console.log(`Connecting to Notification WS: ${wsUrl}`);
        const socket = new WebSocket(wsUrl);

        socket.onopen = () => {
            // console.log('Notification WebSocket connected');
            retryAttemptRef.current = 0;
            reconnectLockRef.current = false;
            clearRetryTimer();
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
                    });
                } else if (data.type === 'unread_count') {
                    setUnreadCount(data.count ?? data.unread_count ?? 0);
                }
            } catch (err) {
                console.error('Error parsing notification message:', err);
            }
        };

        socket.onclose = (event) => {
            if (userIdRef.current === userId) {
                // console.log(`Notification WebSocket closed (code: ${event.code}).`);
                void scheduleReconnect();
            } else {
                // console.log('Notification WebSocket closed due to user change.');
            }
            socketRef.current = null;
        };

        socket.onerror = (err) => {
            console.error('Notification WebSocket error:', err);
            // socket.close() will trigger the onclose retry logic
        };

        socketRef.current = socket;
    }, [userId, addNotification, setUnreadCount, clearRetryTimer, scheduleReconnect]);

    useEffect(() => {
        connectRef.current = connect;
    }, [connect]);

    useEffect(() => {
        connect();
        return () => {
            clearRetryTimer();
            retryAttemptRef.current = 0;
            reconnectLockRef.current = false;
            if (socketRef.current) {
                socketRef.current.close();
            }
        };
    }, [connect, clearRetryTimer]);

    return socketRef.current;
};
