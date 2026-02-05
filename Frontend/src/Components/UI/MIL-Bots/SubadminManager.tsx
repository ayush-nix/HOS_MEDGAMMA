import React, { useState, useMemo } from 'react';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Badge } from '@/Components/UI/Badge';
import { Users, UserPlus, UserMinus, X, Search, Loader2 } from 'lucide-react';

export interface User {
  id: string;
  role: string;
  is_active: boolean;
}

interface SubadminManagerProps {
  // Bot/Domain info
  botName: string;
  currentSubadmins: string[];
  
  // Available users to choose from
  availableUsers: User[];
  loadingUsers: boolean;
  
  // Action handlers
  onAssignSubadmin: (userId: string) => Promise<void>;
  onRemoveSubadmin: (userId: string) => Promise<void>;
  onClose?: () => void;
  
  // Loading state for actions
  isProcessing?: boolean;
  
  // Mode: 'modal' shows full modal UI, 'inline' shows just the selector
  mode?: 'modal' | 'inline';
  
  // Title customization
  title?: string;
}

const SubadminManager: React.FC<SubadminManagerProps> = ({
  botName,
  currentSubadmins,
  availableUsers,
  loadingUsers,
  onAssignSubadmin,
  onRemoveSubadmin,
  onClose,
  isProcessing = false,
  mode = 'modal',
  title = 'Manage Subadmins',
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [processingUserId, setProcessingUserId] = useState<string | null>(null);

  // Filter available users based on search query (exclude already assigned)
  const filteredAvailableUsers = useMemo(() => {
    const notAssigned = availableUsers.filter(
      (user) => !currentSubadmins.includes(user.id)
    );
    
    if (!searchQuery.trim()) {
      return notAssigned;
    }
    
    const query = searchQuery.toLowerCase();
    return notAssigned.filter((user) =>
      user.id.toLowerCase().includes(query)
    );
  }, [availableUsers, currentSubadmins, searchQuery]);

  // Filter current subadmins based on search query
  const filteredCurrentSubadmins = useMemo(() => {
    if (!searchQuery.trim()) {
      return currentSubadmins;
    }
    
    const query = searchQuery.toLowerCase();
    return currentSubadmins.filter((userId) =>
      userId.toLowerCase().includes(query)
    );
  }, [currentSubadmins, searchQuery]);

  const handleAssign = async (userId: string) => {
    setProcessingUserId(userId);
    try {
      await onAssignSubadmin(userId);
    } finally {
      setProcessingUserId(null);
    }
  };

  const handleRemove = async (userId: string) => {
    setProcessingUserId(userId);
    try {
      await onRemoveSubadmin(userId);
    } finally {
      setProcessingUserId(null);
    }
  };

  const content = (
    <div className="space-y-4">
      {/* Search Input */}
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

      {/* Current Subadmins */}
      <div>
        <h4 className="text-sm font-medium mb-2 flex items-center gap-2">
          <Badge variant="secondary" className="text-xs">
            {currentSubadmins.length}
          </Badge>
          Current Subadmins
        </h4>
        {filteredCurrentSubadmins.length === 0 ? (
          <p className="text-sm text-muted-foreground py-2 text-center border border-dashed rounded-lg">
            {currentSubadmins.length === 0
              ? 'No subadmins assigned yet'
              : 'No matching subadmins found'}
          </p>
        ) : (
          <div className="space-y-1.5 max-h-36 overflow-y-auto pr-1">
            {filteredCurrentSubadmins.map((userId) => (
              <div
                key={userId}
                className="flex items-center justify-between p-2.5 bg-muted/50 rounded-lg group hover:bg-muted/70 transition-colors"
              >
                <span className="text-sm truncate flex-1 mr-2">{userId}</span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => handleRemove(userId)}
                  disabled={isProcessing || processingUserId === userId}
                  className="h-7 px-2 text-destructive hover:text-destructive hover:bg-destructive/10 opacity-70 group-hover:opacity-100 transition-opacity"
                >
                  {processingUserId === userId ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <>
                      <UserMinus className="h-3 w-3 mr-1" />
                      Remove
                    </>
                  )}
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Add New Subadmin */}
      <div className="border-t border-border pt-4">
        <h4 className="text-sm font-medium mb-2 flex items-center gap-2">
          <UserPlus className="h-4 w-4" />
          Add Subadmin
          {filteredAvailableUsers.length > 0 && (
            <Badge variant="outline" className="text-xs">
              {filteredAvailableUsers.length} available
            </Badge>
          )}
        </h4>
        {loadingUsers ? (
          <div className="flex items-center justify-center py-6">
            <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
            <span className="ml-2 text-sm text-muted-foreground">Loading users...</span>
          </div>
        ) : filteredAvailableUsers.length === 0 ? (
          <p className="text-sm text-muted-foreground py-4 text-center border border-dashed rounded-lg">
            {availableUsers.length === currentSubadmins.length
              ? 'All users are already assigned'
              : searchQuery
              ? 'No users match your search'
              : 'No users available'}
          </p>
        ) : (
          <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
            {filteredAvailableUsers.map((user) => (
              <div
                key={user.id}
                className="flex items-center justify-between p-2.5 border border-border/50 rounded-lg hover:bg-muted/30 hover:border-border transition-colors group"
              >
                <span className="text-sm truncate flex-1 mr-2">{user.id}</span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleAssign(user.id)}
                  disabled={isProcessing || processingUserId === user.id}
                  className="h-7 px-2 opacity-70 group-hover:opacity-100 transition-opacity"
                >
                  {processingUserId === user.id ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <>
                      <UserPlus className="h-3 w-3 mr-1" />
                      Add
                    </>
                  )}
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );

  // Inline mode - just return the content
  if (mode === 'inline') {
    return content;
  }

  // Modal mode - wrap in modal UI
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-md mx-4 max-h-[85vh] overflow-hidden animate-in fade-in-0 zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-border">
          <div className="flex-1 min-w-0">
            <h3 className="text-lg font-semibold flex items-center gap-2">
              <Users className="h-5 w-5 text-army-olive flex-shrink-0" />
              {title}
            </h3>
            <p className="text-sm text-muted-foreground truncate mt-0.5">{botName}</p>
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
        <div className="p-4 overflow-y-auto max-h-[calc(85vh-80px)]">
          {content}
        </div>
      </div>
    </div>
  );
};

export default SubadminManager;
