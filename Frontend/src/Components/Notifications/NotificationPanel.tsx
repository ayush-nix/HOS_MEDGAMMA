'use client';

import React, { useEffect, useState } from 'react';
import { useNotificationStore, Notification } from '../../store/useNotificationStore';
import { useUserStore } from '@/lib/stores/userStore';
import axios from 'axios';
import {
    getNotifications, markNotificationRead,
    markAllNotificationRead, deleteNotification,
} from '@/lib/constants';
import {
    Check, Bell, MessageSquare, ShieldAlert, FileText, Info, Trash2,
    ServerCrash, AlertTriangle, CheckCircle, ExternalLink, Activity,
} from 'lucide-react';

// ─── Types ────────────────────────────────────────────────────────────────────

interface NotificationPanelProps {
    onClose: () => void;
}

type Tab = 'all' | 'app' | 'alerts';

// ─── Grafana deep-link helpers ────────────────────────────────────────────────

const INFRA_TYPES = new Set(['infrastructure_alert', 'infrastructure_alert_resolved']);

const CONTAINER_ALERTS = new Set([
    'ContainerDown', 'ContainerHighCPU', 'ContainerHighMemory', 'ContainerRestarting',
]);
const HOST_ALERTS = new Set([
    'HostHighCPU', 'HostHighMemory', 'HostDiskSpaceLow',
    'HostDiskSpaceCritical', 'HostHighLoad', 'HostNetworkErrors',
]);
const OBSERVABILITY_ALERTS = new Set([
    'LokiIngestionErrors', 'PrometheusTargetDown',
]);

function getGrafanaUrl(notification: Notification): string | null {
    if (!INFRA_TYPES.has(notification.event_type)) return null;

    const alertName = (notification.meta?.alert_name as string) ?? '';
    const timeRange = '?orgId=1&from=now-3h&to=now';

    // Pre-filter container variable when only one container is affected
    const alerts = notification.meta?.alerts as Array<{ labels: Record<string, string> }> | undefined;
    const count = (notification.meta?.count as number) ?? 1;
    const containerName = count === 1 ? alerts?.[0]?.labels?.name : undefined;

    if (CONTAINER_ALERTS.has(alertName)) {
        const varParam = containerName
            ? `&var-container=${encodeURIComponent(containerName)}`
            : '';
        return `/grafana/d/ekam-containers/ekam-container-metrics${timeRange}${varParam}`;
    }
    if (HOST_ALERTS.has(alertName)) {
        return `/grafana/d/ekam-host-metrics/ekam-host-metrics${timeRange}`;
    }
    if (OBSERVABILITY_ALERTS.has(alertName)) {
        return `/grafana/d/ekam-logs/ekam-application-logs${timeRange}`;
    }
    return `/grafana/${timeRange}`;
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function isInfraNotification(n: Notification) {
    return INFRA_TYPES.has(n.event_type);
}

function formatAgo(date: Date): string {
    const s = Math.floor((Date.now() - date.getTime()) / 1000);
    if (s < 60) return 'just now';
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    if (s < 2592000) return `${Math.floor(s / 86400)}d ago`;
    if (s < 31536000) return `${Math.floor(s / 2592000)}mo ago`;
    return `${Math.floor(s / 31536000)}y ago`;
}

function getIcon(type: string, meta?: Record<string, unknown>) {
    if (type === 'infrastructure_alert') {
        const sev = (meta?.severity as string) ?? 'warning';
        return sev === 'critical'
            ? <ServerCrash className="w-5 h-5 text-red-400" />
            : <AlertTriangle className="w-5 h-5 text-yellow-400" />;
    }
    if (type === 'infrastructure_alert_resolved') return <CheckCircle className="w-5 h-5 text-green-400" />;
    switch (type) {
        case 'feedback_submitted':      return <MessageSquare className="w-5 h-5 text-blue-400" />;
        case 'feedback_status_change':  return <Info className="w-5 h-5 text-yellow-400" />;
        case 'feedback_reply':          return <MessageSquare className="w-5 h-5 text-green-400" />;
        case 'aiaas_request_submitted': return <Bell className="w-5 h-5 text-purple-400" />;
        case 'aiaas_approved':          return <Check className="w-5 h-5 text-green-500" />;
        case 'aiaas_rejected':          return <ShieldAlert className="w-5 h-5 text-red-400" />;
        case 'aiaas_report_ready':      return <FileText className="w-5 h-5 text-blue-500" />;
        default:                        return <Bell className="w-5 h-5 text-gray-400" />;
    }
}

function getSeverityBorder(type: string, meta?: Record<string, unknown>) {
    if (type === 'infrastructure_alert') {
        return (meta?.severity as string) === 'critical'
            ? 'border-l-2 border-l-red-500'
            : 'border-l-2 border-l-yellow-500';
    }
    if (type === 'infrastructure_alert_resolved') return 'border-l-2 border-l-green-500';
    return '';
}

// ─── Component ────────────────────────────────────────────────────────────────

const NotificationPanel: React.FC<NotificationPanelProps> = ({ onClose }) => {
    const {
        notifications, setNotifications,
        markAsRead, markAllAsRead,
        removeNotification, isLoading, setLoading,
    } = useNotificationStore();
    const { role } = useUserStore();

    const [activeTab, setActiveTab] = useState<Tab>('all');

    const isAdmin = role === 'admin';
    const all = notifications.filter((n): n is Notification => n != null);

    // Per-tab filtered lists
    const appNotifications   = all.filter(n => !isInfraNotification(n));
    const alertNotifications = all.filter(n =>  isInfraNotification(n));
    const visible = activeTab === 'app' ? appNotifications
                  : activeTab === 'alerts' ? alertNotifications
                  : all;

    // Per-tab unread counts (used as badge labels)
    const unreadAll    = all.filter(n => !n.is_read).length;
    const unreadApp    = appNotifications.filter(n => !n.is_read).length;
    const unreadAlerts = alertNotifications.filter(n => !n.is_read).length;

    // ── Data fetching ──────────────────────────────────────────────────────────
    const fetchNotifications = async () => {
        setLoading(true);
        try {
            const response = await axios.get(getNotifications, { withCredentials: true });
            setNotifications(response.data.notifications);
        } catch (err) {
            console.error('Failed to fetch notifications:', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchNotifications(); }, [setNotifications, setLoading]);

    // ── Actions ────────────────────────────────────────────────────────────────
    const handleMarkAsRead = async (id: number) => {
        try {
            await axios.patch(markNotificationRead(id), { withCredentials: true });
            markAsRead(id);
        } catch (err) {
            console.error('Failed to mark notification as read:', err);
        }
    };

    const handleMarkAllAsRead = async () => {
        try {
            await axios.patch(markAllNotificationRead, { withCredentials: true });
            markAllAsRead();
        } catch (err) {
            console.error('Failed to mark all as read:', err);
        }
    };

    const handleDelete = async (id: number) => {
        if (!isAdmin) return;
        try {
            const res = await axios.delete(deleteNotification(id), { withCredentials: true });
            if (res.status === 200) removeNotification(id);
        } catch (err) {
            if (axios.isAxiosError(err)) {
                if (err.response?.status === 404) removeNotification(id);
                else if (err.response?.status === 403) alert('Admin privileges required.');
                else alert(`Failed to delete. ${err.response?.status} ${err.response?.statusText}`);
            } else {
                alert('Failed to delete notification.');
            }
        }
    };

    const handleNotificationClick = async (notification: Notification) => {
        if (!notification.is_read) await handleMarkAsRead(notification.id);
        const url = getGrafanaUrl(notification);
        if (url) window.open(url, '_blank', 'noopener,noreferrer');
    };

    // ── Tab badge ──────────────────────────────────────────────────────────────
    const TabBadge = ({ count }: { count: number }) =>
        count > 0
            ? <span className="ml-1.5 text-[9px] font-bold bg-blue-500 text-white rounded-full px-1.5 py-0.5 leading-none">
                {count > 99 ? '99+' : count}
              </span>
            : null;

    // ── Tab button ─────────────────────────────────────────────────────────────
    const TabButton = ({ id, label, unread }: { id: Tab; label: string; unread: number }) => (
        <button
            type="button"
            onClick={() => setActiveTab(id)}
            className={`flex items-center text-xs font-medium px-3 py-2 border-b-2 transition-colors whitespace-nowrap
                ${activeTab === id
                    ? 'border-blue-500 text-white'
                    : 'border-transparent text-gray-400 hover:text-gray-200'
                }`}
        >
            {label}
            <TabBadge count={unread} />
        </button>
    );

    // ── Empty state copy ───────────────────────────────────────────────────────
    const emptyLabel =
        activeTab === 'alerts' ? 'No infrastructure alerts.'
      : activeTab === 'app'    ? 'No application notifications.'
      : 'No notifications yet.';

    // ─────────────────────────────────────────────────────────────────────────
    return (
        <div className="bg-gray-900 border border-gray-800 rounded-lg shadow-2xl overflow-hidden flex flex-col max-h-[520px]">

            {/* ── Header ──────────────────────────────────────────────────── */}
            <div className="px-4 pt-4 pb-0 border-b border-gray-800 bg-gray-900/50">
                <div className="flex justify-between items-center mb-2">
                    <h3 className="text-sm font-semibold text-white">Notifications</h3>
                    <div className="flex items-center gap-3">
                        {visible.some(n => !n.is_read) && (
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
                        >
                            Close
                        </button>
                    </div>
                </div>

                {/* ── Filter tabs ─────────────────────────────────────────── */}
                <div className="flex gap-0 -mb-px">
                    <TabButton id="all"    label="All"        unread={unreadAll} />
                    <TabButton id="app"    label="App"        unread={unreadApp} />
                    <TabButton id="alerts" label="Alerts"     unread={unreadAlerts} />
                </div>
            </div>

            {/* ── List ────────────────────────────────────────────────────── */}
            <div className="overflow-y-auto flex-1 custom-scrollbar">
                {isLoading && (
                    <div className="p-8 text-center text-gray-500 text-sm">Loading…</div>
                )}
                {!isLoading && visible.length === 0 && (
                    <div className="p-8 text-center text-gray-500 text-sm">{emptyLabel}</div>
                )}

                {visible.map((notification) => {
                    const grafanaUrl = getGrafanaUrl(notification);
                    const isInfra = !!grafanaUrl;

                    return (
                        <div
                            key={notification.id}
                            onClick={() => handleNotificationClick(notification)}
                            className={`group relative p-4 border-b border-gray-800/50 flex gap-3 transition-colors cursor-pointer
                                ${getSeverityBorder(notification.event_type, notification.meta)}
                                ${!notification.is_read ? 'bg-blue-500/5' : ''}
                                ${isInfra ? 'hover:bg-gray-800/50' : 'hover:bg-gray-800/30'}
                            `}
                        >
                            {/* Icon */}
                            <div className="mt-1 flex-shrink-0">
                                {getIcon(notification.event_type, notification.meta)}
                            </div>

                            {/* Body */}
                            <div className="flex-1 min-w-0">
                                <div className="flex justify-between items-start gap-2">
                                    <p className={`text-sm font-medium truncate
                                        ${notification.is_read ? 'text-gray-300' : 'text-white'}`}>
                                        {notification.title}
                                    </p>
                                    <span className="text-[10px] text-gray-500 whitespace-nowrap mt-0.5 flex-shrink-0">
                                        {formatAgo(new Date(notification.created_at))}
                                    </span>
                                </div>

                                {/* Message expands on hover; newlines rendered */}
                                <p className="text-xs text-gray-400 mt-1 line-clamp-2 group-hover:line-clamp-none whitespace-pre-line leading-relaxed transition-all">
                                    {notification.message}
                                </p>

                                {/* Grafana hint — visible only on hover */}
                                {isInfra && (
                                    <span className="hidden group-hover:inline-flex items-center gap-1 mt-2 text-[10px] text-blue-400 font-medium">
                                        <Activity className="w-3 h-3" />
                                        View in Grafana
                                        <ExternalLink className="w-2.5 h-2.5" />
                                    </span>
                                )}
                            </div>

                            {/* Actions */}
                            <div className="flex items-start gap-1 flex-shrink-0">
                                {isAdmin && (
                                    <button
                                        onClick={(e) => { e.stopPropagation(); handleDelete(notification.id); }}
                                        className="p-1 text-gray-600 hover:text-red-400 transition-colors rounded opacity-0 group-hover:opacity-100"
                                        title="Delete notification"
                                    >
                                        <Trash2 className="w-3 h-3" />
                                    </button>
                                )}
                                {!notification.is_read && (
                                    <div className="w-2 h-2 rounded-full bg-blue-500 mt-2 flex-shrink-0" />
                                )}
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
};

export default NotificationPanel;
