import React, { useEffect, useMemo, useState } from 'react';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Badge } from '@/Components/UI/Badge';
import { Card, CardContent } from '@/Components/UI/Card';
import { useToast } from '@/Hooks/useToast';
import { Users, UserPlus, Lock, Unlock, Search, X, Loader2 } from 'lucide-react';
import axios, { AxiosError } from 'axios';
import { getMILBotDetails, setDomainPrivacy } from '@/lib/constants';
import { sessionLoggedOut } from '@/lib/utils';
import { useRouter } from 'next/navigation';
import type { User } from './SubadminManager';

interface WhitelistManagerProps {
  botName: string;
  /**
   * Optional initial private flag for quick UI feedback.
   * The component will still fetch authoritative data from the API.
   */
  isPrivateInitial?: boolean;
  availableUsers: User[];
  loadingUsers: boolean;
  onClose?: () => void;
  /**
   * Called after a successful save so parent can update local state.
   */
  onSaved?: (isPrivate: boolean, whitelistedUsers: string[]) => void;
}

const WhitelistManager: React.FC<WhitelistManagerProps> = ({
  botName,
  isPrivateInitial = false,
  availableUsers,
  loadingUsers,
  onClose,
  onSaved,
}) => {
  const { toast } = useToast();
  const router = useRouter();

  const [isPrivate, setIsPrivate] = useState<boolean>(isPrivateInitial);
  const [whitelistedUsers, setWhitelistedUsers] = useState<string[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [loadingDetails, setLoadingDetails] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);

  // Fetch current privacy / whitelist details
  useEffect(() => {
    const fetchDetails = async () => {
      try {
        setLoadingDetails(true);
        const resp = await axios.get(getMILBotDetails(botName), {
          withCredentials: true,
        });
        const data = resp.data;
        setIsPrivate(data?.is_private ?? isPrivateInitial ?? false);
        setWhitelistedUsers(data?.whitelisted_users ?? []);
      } catch (error: unknown) {
        if (error instanceof AxiosError && error.response?.status === 401) {
          sessionLoggedOut(error, toast, router);
        } else {
          console.error('Failed to fetch bot privacy details:', error);
          toast({
            title: 'Error',
            description: 'Failed to load current privacy settings for this bot.',
            variant: 'destructive',
          });
        }
      } finally {
        setLoadingDetails(false);
      }
    };

    fetchDetails();
  }, [botName, isPrivateInitial, router, toast]);

  const filteredUsers = useMemo(() => {
    if (!searchQuery.trim()) return availableUsers;
    const q = searchQuery.toLowerCase();
    return availableUsers.filter((u) => u.id.toLowerCase().includes(q));
  }, [availableUsers, searchQuery]);

  const toggleWhitelistedUser = (userId: string) => {
    setWhitelistedUsers((prev) =>
      prev.includes(userId) ? prev.filter((id) => id !== userId) : [...prev, userId],
    );
  };

  const handleSave = async () => {
    try {
      setSaving(true);
      await axios.post(
        setDomainPrivacy,
        {
          domain: botName,
          is_private: isPrivate,
          whitelisted_users: whitelistedUsers,
        },
        { withCredentials: true },
      );

      toast({
        title: 'Privacy Updated',
        description: isPrivate
          ? 'Bot is now private and restricted to selected users.'
          : 'Bot is now public for all users.',
      });

      onSaved?.(isPrivate, whitelistedUsers);
      onClose?.();
    } catch (error: unknown) {
      if (error instanceof AxiosError && error.response?.status === 401) {
        sessionLoggedOut(error, toast, router);
      } else {
        console.error('Failed to update privacy:', error);
        toast({
          title: 'Error',
          description: 'Failed to update bot privacy settings.',
          variant: 'destructive',
        });
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-lg mx-4 max-h-[90vh] overflow-hidden animate-in fade-in-0 zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-border">
          <div className="flex items-center gap-2 min-w-0">
            <Users className="h-5 w-5 text-army-olive flex-shrink-0" />
            <div className="min-w-0">
              <h3 className="text-lg font-semibold truncate">Manage Access</h3>
              <p className="text-sm text-muted-foreground truncate">{botName}</p>
            </div>
          </div>
          {onClose && (
            <Button
              variant="ghost"
              size="sm"
              onClick={onClose}
              className="h-8 w-8 p-0 flex-shrink-0"
            >
              <X className="h-4 w-4" />
            </Button>
          )}
        </div>

        {/* Content */}
        <div className="p-4 space-y-4 overflow-y-auto max-h-[calc(90vh-80px)]">
          <Card className="border border-border/70">
            <CardContent className="py-3 px-3 flex items-center justify-between gap-3">
              <div className="space-y-0.5">
                <p className="text-sm font-medium flex items-center gap-2">
                  {isPrivate ? (
                    <>
                      <Lock className="h-4 w-4 text-red-500" />
                      Private Bot
                    </>
                  ) : (
                    <>
                      <Unlock className="h-4 w-4 text-green-500" />
                      Public Bot
                    </>
                  )}
                </p>
                <p className="text-xs text-muted-foreground">
                  {isPrivate
                    ? 'Only you (admin), subadmins, and whitelisted users can access this bot.'
                    : 'All users with access to this application can use this bot.'}
                </p>
              </div>
              <Button
                variant={isPrivate ? 'outline' : 'destructive'}
                size="sm"
                onClick={() => setIsPrivate((prev) => !prev)}
                disabled={loadingDetails || saving}
                className="flex items-center gap-1 h-8 whitespace-nowrap"
              >
                {isPrivate ? (
                  <>
                    <Unlock className="h-3 w-3" />
                    Make Public
                  </>
                ) : (
                  <>
                    <Lock className="h-3 w-3" />
                    Make Private
                  </>
                )}
              </Button>
            </CardContent>
          </Card>

          {loadingDetails ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-5 w-5 animate-spin text-muted-foreground mr-2" />
              <span className="text-sm text-muted-foreground">Loading access settings...</span>
            </div>
          ) : (
            <>
              {isPrivate && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <UserPlus className="h-4 w-4" />
                      <h4 className="text-sm font-medium">Whitelisted Users</h4>
                    </div>
                    {whitelistedUsers.length > 0 && (
                      <Badge variant="secondary" className="text-xs">
                        {whitelistedUsers.length} selected
                      </Badge>
                    )}
                  </div>

                  {/* Search */}
                  <div className="relative">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <Input
                      placeholder="Search users by user Id..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="pl-9 h-9"
                    />
                    {searchQuery && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setSearchQuery('')}
                        className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0"
                      >
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                  </div>

                  {/* Selected pills */}
                  {whitelistedUsers.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 p-2 bg-muted/40 rounded-lg">
                      {whitelistedUsers.map((userId) => (
                        <Badge
                          key={userId}
                          variant="secondary"
                          className="flex items-center gap-1 pr-1"
                        >
                          <span className="text-xs truncate max-w-[150px]">{userId}</span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => toggleWhitelistedUser(userId)}
                            className="h-4 w-4 p-0 hover:bg-transparent"
                          >
                            <X className="h-3 w-3" />
                          </Button>
                        </Badge>
                      ))}
                    </div>
                  )}

                  {/* User list */}
                  <div className="border rounded-lg max-h-56 overflow-y-auto">
                    {loadingUsers ? (
                      <div className="flex items-center justify-center py-6">
                        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground mr-2" />
                        <span className="text-sm text-muted-foreground">Loading users...</span>
                      </div>
                    ) : filteredUsers.length === 0 ? (
                      <p className="text-sm text-muted-foreground text-center py-4">
                        {availableUsers.length === 0
                          ? 'No users available'
                          : 'No users match your search'}
                      </p>
                    ) : (
                      filteredUsers.map((user) => {
                        const selected = whitelistedUsers.includes(user.id);
                        return (
                          <div
                            key={user.id}
                            onClick={() => toggleWhitelistedUser(user.id)}
                            className={`flex items-center gap-2 p-2.5 cursor-pointer transition-colors border-b last:border-b-0 ${
                              selected
                                ? 'bg-primary/10 hover:bg-primary/15'
                                : 'hover:bg-muted/50'
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={selected}
                              onChange={() => {}}
                              className="rounded border-gray-300 text-primary focus:ring-primary"
                            />
                            <span className="text-sm flex-1 truncate">{user.id}</span>
                            {selected && (
                              <Badge
                                variant="default"
                                className="text-[10px] px-1.5 py-0 whitespace-nowrap"
                              >
                                Whitelisted
                              </Badge>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 px-4 py-3 border-t border-border bg-background/80">
          <Button variant="outline" size="sm" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button size="sm" onClick={handleSave} disabled={saving || loadingDetails}>
            {saving ? (
              <>
                <Loader2 className="h-3 w-3 animate-spin mr-1.5" />
                Saving...
              </>
            ) : (
              <>
                <UserPlus className="h-3 w-3 mr-1.5" />
                Save Access
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default WhitelistManager;
