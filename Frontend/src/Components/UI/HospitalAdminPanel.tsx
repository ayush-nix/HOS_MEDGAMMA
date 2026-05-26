'use client';

import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Shield, Search, Loader2, X } from 'lucide-react';
import { toast } from '@/Hooks/useToast';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/Components/UI/Card";
import { Badge } from "@/Components/UI/Badge";
import { Button } from "@/Components/UI/Button";
import { Label } from "@/Components/UI/Label";
import { HOSPITAL_ADMIN_USER,HOSPITAL_ADMIN_PERMISSION,HOSPITAL_CHAT_ACCESS } from '@/lib/constants';

interface UserData {
    id: string;
    role: string;
    is_active: boolean;
}

interface PermissionData {
    user_id: string;
    has_access: boolean;
}

export default function HospitalAdminPanel() {
    const [availableUsers, setAvailableUsers] = useState<UserData[]>([]);
    const [whitelistedUsers, setWhitelistedUsers] = useState<string[]>([]);
    const [loadingUsers, setLoadingUsers] = useState(true);
    const [loadingWhitelist, setLoadingWhitelist] = useState(true);
    const [whitelistSearchQuery, setWhitelistSearchQuery] = useState("");
    const [systemAdminEmail, setSystemAdminEmail] = useState<string>("");

    const fetchData = async () => {
        try {
            setLoadingUsers(true);
            setLoadingWhitelist(true);
            const [usersRes, permsRes, accessRes] = await Promise.all([
                axios.get(HOSPITAL_ADMIN_USER, { withCredentials: true }),
                axios.get(HOSPITAL_ADMIN_PERMISSION, { withCredentials: true }),
                axios.get(HOSPITAL_CHAT_ACCESS, { withCredentials: true })
            ]);

            const users: UserData[] = usersRes.data.users || [];
            // Filter to only active users if needed, or show all
            setAvailableUsers(users);
            setSystemAdminEmail(accessRes.data.admin_email || "");
            
            const permsMap: Record<string, PermissionData> = {};
            const whitelisted: string[] = [];
            (permsRes.data.permissions || []).forEach((p: PermissionData) => {
                permsMap[p.user_id] = p;
                if (p.has_access) {
                    whitelisted.push(p.user_id);
                }
            });
            setWhitelistedUsers(whitelisted);
        } catch (error) {
            console.error('Failed to fetch admin data', error);
            toast({
                title: 'Error',
                description: 'Failed to load user permissions. Make sure you have admin access.',
                variant: 'destructive',
            });
        } finally {
            setLoadingUsers(false);
            setLoadingWhitelist(false);
        }
    };

    useEffect(() => {
        fetchData();
    }, []);

    const handleToggleWhitelistUser = async (userId: string) => {
        const isSelected = whitelistedUsers.includes(userId);
        
        // Prevent revoking admin access from UI just in case
        if (userId === systemAdminEmail && isSelected) {
            toast({
                title: "Action Denied",
                description: "Cannot revoke system admin access.",
                variant: "destructive"
            });
            return;
        }

        try {
            if (isSelected) {
                await axios.post(HOSPITAL_ADMIN_PERMISSION + `/revoke/${userId}`, {}, { withCredentials: true });
                setWhitelistedUsers((prev) => prev.filter((id) => id !== userId));
                toast({
                    title: "Access Revoked",
                    description: `${userId} removed from hospital chat access.`,
                });
            } else {
                await axios.post(HOSPITAL_ADMIN_PERMISSION + `/grant/${userId}`, {}, { withCredentials: true });
                if (!whitelistedUsers.includes(userId)) {
                    setWhitelistedUsers((prev) => [...prev, userId]);
                }
                toast({
                    title: "Access Granted",
                    description: `${userId} can now access the hospital chat.`,
                });
            }
        } catch (error) {
            console.error('Failed to update permission', error);
            toast({
                title: 'Error',
                description: 'Failed to update user permission.',
                variant: 'destructive',
            });
        }
    };

    return (
        <Card className="shadow-lg border-border/50 max-w-3xl mx-auto mt-6 bg-card/90 backdrop-blur-sm">
            <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-xl text-army-olive">
                    <Shield className="h-5 w-5" />
                    Access Control
                </CardTitle>
                <CardDescription className="text-sm">
                    Manage whitelisted users who can access the Hospital Chat module.
                    Admins always have access.
                </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
                {/* Search users */}
                <div className="space-y-2">
                    <Label className="text-sm">Search Users</Label>
                    <div className="relative">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                        <input
                            type="text"
                            value={whitelistSearchQuery}
                            onChange={(e) => setWhitelistSearchQuery(e.target.value)}
                            className="pl-9 h-9 w-full rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                            placeholder="Search users by user Id..."
                        />
                        {whitelistSearchQuery && (
                            <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => setWhitelistSearchQuery("")}
                                className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0"
                            >
                                <X className="h-3 w-3" />
                            </Button>
                        )}
                    </div>
                </div>

                {/* Selected whitelist pills */}
                {whitelistedUsers.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 p-3 bg-muted/30 rounded-lg border border-border/50">
                        {whitelistedUsers.map((userId) => (
                            <Badge
                                key={userId}
                                variant="secondary"
                                className="flex items-center gap-1 pr-1 bg-background hover:bg-muted"
                            >
                                <span className="text-xs truncate max-w-[150px]">
                                    {userId}
                                </span>
                                {userId !== systemAdminEmail && (
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() => handleToggleWhitelistUser(userId)}
                                        className="h-4 w-4 p-0 hover:bg-transparent text-muted-foreground hover:text-foreground"
                                    >
                                        <X className="h-3 w-3" />
                                    </Button>
                                )}
                            </Badge>
                        ))}
                    </div>
                )}

                {/* User list with checkboxes */}
                <div className="space-y-2 mt-4">
                    <Label className="text-sm flex items-center">
                        Whitelisted Users{" "}
                        {loadingWhitelist && (
                            <span className="text-xs text-muted-foreground ml-2">
                                (loading current whitelist...)
                            </span>
                        )}
                        {loadingUsers && (
                            <span className="text-xs text-muted-foreground ml-2 inline-flex items-center gap-1">
                                <Loader2 className="h-3 w-3 animate-spin" />
                                Loading users...
                            </span>
                        )}
                    </Label>
                    <div className="border rounded-lg max-h-64 overflow-y-auto bg-background/50">
                        {availableUsers.length === 0 && !loadingUsers ? (
                            <p className="text-xs text-muted-foreground text-center py-6">
                                No users available.
                            </p>
                        ) : (
                            (() => {
                                const query = whitelistSearchQuery.toLowerCase().trim();
                                const filtered = query
                                    ? availableUsers.filter((u) =>
                                        u.id.toLowerCase().includes(query)
                                    )
                                    : availableUsers;

                                if (filtered.length === 0) {
                                    return (
                                        <p className="text-xs text-muted-foreground text-center py-6">
                                            No users match your search.
                                        </p>
                                    );
                                }

                                return filtered.map((user) => {
                                    const isSelected = whitelistedUsers.includes(user.id);
                                    const isAdmin = user.id === systemAdminEmail;
                                    return (
                                        <div
                                            key={user.id}
                                            onClick={() => !isAdmin && handleToggleWhitelistUser(user.id)}
                                            className={`flex items-center gap-3 p-3 cursor-pointer transition-colors border-b last:border-b-0 ${isSelected
                                                ? "bg-primary/5 hover:bg-primary/10"
                                                : "hover:bg-muted/50"
                                                } ${isAdmin ? "opacity-70 cursor-not-allowed" : ""}`}
                                        >
                                            <input
                                                type="checkbox"
                                                checked={isSelected}
                                                readOnly
                                                disabled={isAdmin}
                                                className="rounded border-gray-300 text-primary focus:ring-primary h-4 w-4"
                                            />
                                            <div className="flex flex-col flex-1 truncate">
                                                <span className="text-sm font-medium">{user.id}</span>
                                                <span className="text-xs text-muted-foreground">{user.role}</span>
                                            </div>
                                            {isSelected && (
                                                <Badge
                                                    variant="default"
                                                    className="text-[10px] px-2 py-0.5 whitespace-nowrap bg-green-500/10 text-green-600 border border-green-500/20 hover:bg-green-500/20"
                                                >
                                                    Whitelisted
                                                </Badge>
                                            )}
                                            {isAdmin && (
                                                <Badge
                                                    variant="outline"
                                                    className="text-[10px] px-2 py-0.5 whitespace-nowrap text-purple-500 border-purple-500/30"
                                                >
                                                    Admin
                                                </Badge>
                                            )}
                                        </div>
                                    );
                                });
                            })()
                        )}
                    </div>
                </div>
            </CardContent>
        </Card>
    );
}
