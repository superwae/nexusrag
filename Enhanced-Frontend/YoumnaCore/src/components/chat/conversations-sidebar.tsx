"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DropdownMenu, DropdownMenuItem } from "@/components/ui/dropdown-menu";
import {
  MessageSquare,
  Trash2,
  X,
  Loader2,
  Clock,
  Search,
  AlertCircle,
  MoreVertical,
} from "lucide-react";
import { Input } from "@/components/ui/input";
import { useConversation } from "@/contexts/ConversationContext";
import type { Conversation } from "@/types";

interface ConversationsSidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
  className?: string;
}

export function ConversationsSidebar({
  isOpen = true,
  onClose,
  className,
}: ConversationsSidebarProps) {
  const {
    conversations,
    currentConversationId,
    selectConversation,
    deleteConversation,
    isLoading,
    error,
    loadConversations,
  } = useConversation();

  const [searchQuery, setSearchQuery] = React.useState("");
  const [deleteConfirmId, setDeleteConfirmId] = React.useState<string | null>(
    null
  );
  const [isDeleting, setIsDeleting] = React.useState(false);

  // Load conversations on mount
  React.useEffect(() => {
    if (isOpen) {
      loadConversations();
    }
  }, [isOpen, loadConversations]);

  // Debug: Log conversations when they change
  React.useEffect(() => {
    console.log("📋 Conversations loaded:", conversations);
    if (conversations.length > 0) {
      console.log("📋 First conversation:", conversations[0]);
    }
  }, [conversations]);

  // Filter conversations based on search
  const filteredConversations = React.useMemo(() => {
    if (!searchQuery.trim()) return conversations;

    const query = searchQuery.toLowerCase();
    return conversations.filter((conv) =>
      (conv.title || "").toLowerCase().includes(query)
    );
  }, [conversations, searchQuery]);

  // Handle conversation click
  const handleConversationClick = async (conversationId: string) => {
    try {
      console.log("🖱️ Conversation clicked:", conversationId);

      // Store in localStorage
      if (typeof window !== "undefined") {
        localStorage.setItem("currentConversationId", conversationId);
      }

      // Select conversation
      await selectConversation(conversationId);

      // Close sidebar on mobile
      if (window.innerWidth < 768) {
        onClose?.();
      }
    } catch (error) {
      console.error("Failed to select conversation:", error);
    }
  };

  // Handle delete conversation
  const handleDeleteConversation = async (conversationId: string) => {
    setIsDeleting(true);
    try {
      await deleteConversation(conversationId);
      setDeleteConfirmId(null);
    } catch (error) {
      console.error("Failed to delete conversation:", error);
    } finally {
      setIsDeleting(false);
    }
  };

  // Format date
  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
    });
  };

  return (
    <>
      {/* Mobile Overlay */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 md:hidden backdrop-blur-sm transition-opacity"
          onClick={onClose}
        />
      )}

      {/* Conversations Sidebar */}
      <div
        className={cn(
          "flex flex-col h-full bg-gradient-to-b from-slate-50 to-white dark:from-slate-900 dark:to-slate-800 border-l border-slate-200/60 dark:border-slate-700/60 transition-all duration-300",
          "fixed md:relative z-50 md:z-auto right-0",
          isOpen
            ? "w-80 translate-x-0"
            : "w-80 translate-x-full md:w-0 md:translate-x-0 overflow-hidden",
          className
        )}
      >
        {/* Header */}
        <div className="p-4 border-b border-slate-200/60 dark:border-slate-700/60">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center space-x-2">
              <MessageSquare className="h-5 w-5 text-blue-600 dark:text-blue-400" />
              <h2 className="font-semibold text-slate-900 dark:text-slate-100">
                Conversations
              </h2>
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={onClose}
              className="h-8 w-8 hover:bg-slate-200 dark:hover:bg-slate-700"
              title="Close sidebar"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>

          {/* Search */}
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <Input
              type="text"
              placeholder="Search conversations..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9 h-9 text-sm"
            />
          </div>
        </div>

        {/* Conversations List */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2 custom-scrollbar">
          {isLoading && conversations.length === 0 ? (
            <div className="flex items-center justify-center py-12">
              <div className="text-center space-y-3">
                <Loader2 className="h-8 w-8 animate-spin text-blue-600 dark:text-blue-400 mx-auto" />
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Loading conversations...
                </p>
              </div>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center py-12">
              <div className="text-center space-y-3">
                <AlertCircle className="h-8 w-8 text-red-600 dark:text-red-400 mx-auto" />
                <p className="text-sm text-red-600 dark:text-red-400">
                  {error}
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => loadConversations()}
                  className="mt-2"
                >
                  Try Again
                </Button>
              </div>
            </div>
          ) : filteredConversations.length === 0 ? (
            <div className="flex items-center justify-center py-12">
              <div className="text-center space-y-3">
                <MessageSquare className="h-8 w-8 text-slate-400 mx-auto" />
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  {searchQuery
                    ? "No conversations found"
                    : "No conversations yet"}
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-500">
                  {searchQuery
                    ? "Try a different search"
                    : "Start a new chat to begin"}
                </p>
              </div>
            </div>
          ) : (
            filteredConversations
              .filter((conversation) => {
                // Ensure conversation exists and has an ID
                if (!conversation) return false;
                const conversationId =
                  conversation.id || conversation.conversation_id;
                return !!conversationId;
              })
              .map((conversation) => {
                // Extra safety check - should not be null here due to filter above
                if (!conversation) return null;

                const conversationId =
                  conversation.id || conversation.conversation_id;
                if (!conversationId) return null;

                return (
                  <ConversationCard
                    key={conversationId}
                    conversation={conversation}
                    isActive={currentConversationId === conversationId}
                    onSelect={() => handleConversationClick(conversationId)}
                    onDelete={() => setDeleteConfirmId(conversationId)}
                    formatDate={formatDate}
                  />
                );
              })
          )}
        </div>

        {/* Footer Stats */}
        {!isLoading && conversations.length > 0 && (
          <div className="p-4 border-t border-slate-200/60 dark:border-slate-700/60">
            <div className="text-xs text-slate-600 dark:text-slate-400 text-center">
              {filteredConversations.length} of {conversations.length}{" "}
              conversation{conversations.length !== 1 ? "s" : ""}
            </div>
          </div>
        )}
      </div>

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        open={deleteConfirmId !== null}
        onOpenChange={(open) => !open && setDeleteConfirmId(null)}
        title="Delete Conversation"
        description="Are you sure you want to delete this conversation? This action cannot be undone and all messages will be permanently removed."
        confirmText="Delete"
        cancelText="Cancel"
        variant="destructive"
        onConfirm={() => {
          if (deleteConfirmId) {
            handleDeleteConversation(deleteConfirmId);
          }
        }}
        isLoading={isDeleting}
      />
    </>
  );
}

// Conversation Card Component
interface ConversationCardProps {
  conversation: Conversation;
  isActive: boolean;
  onSelect: () => void;
  onDelete: () => void;
  formatDate: (date: string) => string;
}

function ConversationCard({
  conversation,
  isActive,
  onSelect,
  onDelete,
  formatDate,
}: ConversationCardProps) {
  const [isHovered, setIsHovered] = React.useState(false);

  // Safety check
  if (!conversation) return null;

  return (
    <div
      className={cn(
        "group relative rounded-xl p-3 cursor-pointer transition-all duration-200",
        "hover:shadow-md border",
        isActive
          ? "bg-gradient-to-r from-blue-50 to-blue-100/50 dark:from-blue-900/20 dark:to-blue-800/10 border-blue-200 dark:border-blue-800 shadow-md"
          : "bg-white dark:bg-slate-800/50 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600"
      )}
      onClick={onSelect}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      {/* Card Content */}
      <div className="flex items-start justify-between space-x-2">
        <div className="flex-1 min-w-0">
          {/* Title */}
          <h3
            className={cn(
              "font-medium text-sm mb-1 truncate",
              isActive
                ? "text-blue-700 dark:text-blue-300 font-semibold"
                : "text-slate-900 dark:text-slate-100"
            )}
          >
            {conversation.title || "Untitled Conversation"}
          </h3>

          {/* Summary (if available) */}
          {conversation.summary && (
            <p className="text-xs text-slate-600 dark:text-slate-400 line-clamp-2 mb-2">
              {conversation.summary}
            </p>
          )}

          {/* Metadata */}
          <div className="flex items-center space-x-2 text-xs text-slate-500 dark:text-slate-500">
            <div className="flex items-center space-x-1">
              <MessageSquare className="h-3 w-3" />
              <span>
                {conversation.message_count || 0}{" "}
                {(conversation.message_count || 0) === 1 ? "msg" : "msgs"}
              </span>
            </div>
            <span>•</span>
            <div className="flex items-center space-x-1">
              <Clock className="h-3 w-3" />
              <span>
                {formatDate(
                  conversation.updated_at ||
                    conversation.last_updated ||
                    conversation.created_at ||
                    new Date().toISOString()
                )}
              </span>
            </div>
          </div>
        </div>

        {/* Menu Button */}
        <DropdownMenu
          trigger={
            <Button
              variant="ghost"
              size="icon"
              className={cn(
                "h-8 w-8 flex-shrink-0 hover:bg-slate-200 dark:hover:bg-slate-700 transition-opacity",
                isHovered || isActive ? "opacity-100" : "opacity-0"
              )}
            >
              <MoreVertical className="h-4 w-4" />
            </Button>
          }
        >
          <DropdownMenuItem
            icon={<Trash2 className="h-4 w-4" />}
            variant="danger"
            onClick={(e) => {
              e.stopPropagation();
              onDelete();
            }}
          >
            Delete Conversation
          </DropdownMenuItem>
        </DropdownMenu>
      </div>

      {/* Active Indicator */}
      {isActive && (
        <div className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-8 bg-gradient-to-b from-blue-600 to-cyan-500 dark:from-blue-400 dark:to-cyan-400 rounded-r-full shadow-lg" />
      )}
    </div>
  );
}
