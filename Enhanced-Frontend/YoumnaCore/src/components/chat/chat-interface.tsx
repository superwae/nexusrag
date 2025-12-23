"use client";

import * as React from "react";
import { MessageComponent } from "./message";
import { ChatInput } from "./chat-input";
import { ConversationContext } from "./conversation-context";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  MessageSquare,
  Bot,
  User,
  Plus,
  MoreHorizontal,
  Star,
  Trash2,
  Download,
  Share,
  Settings,
  History,
  Zap,
  FileText,
  Search,
  TrendingUp,
  Clock,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface Source {
  file: string;
  type: string;
  similarity: string;
}

interface Message {
  id: string;
  content: string;
  role: "user" | "assistant";
  timestamp: Date | string;
  isTyping?: boolean;
  isStreaming?: boolean;
  isHtml?: boolean;
  streamingStatus?:
    | "checking_templates"
    | "processing"
    | "searching"
    | "sources"
    | "generating"
    | "streaming"
    | "complete";
  status?: "sending" | "sent" | "delivered" | "error";
  threadId?: string;
  parentId?: string;
  toolsUsed?: string[];
  processingSteps?: {
    step: string;
    status: "pending" | "processing" | "completed" | "error";
    timestamp: Date | string;
  }[];
  metadata?: {
    sources?: Source[];
    confidence?: number;
    tokens?: number;
    searchQuery?: string;
    documentsRetrieved?: number;
    isTemplate?: boolean;
    templateName?: string;
  };
}

interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  createdAt: Date;
  updatedAt: Date;
  isPinned?: boolean;
  summary?: string;
  threadId?: string;
  tags?: string[];
  context?: {
    documentsUsed: string[];
    previousQueries: string[];
    userPreferences?: Record<string, any>;
  };
}

interface ChatInterfaceProps {
  conversation?: Conversation;
  onSendMessage: (message: string, attachments?: File[]) => void;
  onNewConversation: () => void;
  onDeleteConversation?: (conversationId: string) => void;
  onPinConversation?: (conversationId: string) => void;
  onExportConversation?: (conversationId: string) => void;
  onShareConversation?: (conversationId: string) => void;
  isTyping?: boolean;
  className?: string;
}

export function ChatInterface({
  conversation,
  onSendMessage,
  onNewConversation,
  onDeleteConversation,
  onPinConversation,
  onExportConversation,
  onShareConversation,
  isTyping = false,
  className,
}: ChatInterfaceProps) {
  const messagesEndRef = React.useRef<HTMLDivElement>(null);
  const messagesContainerRef = React.useRef<HTMLDivElement>(null);
  const [shouldAutoScroll, setShouldAutoScroll] = React.useState(true);
  const [showDeleteDialog, setShowDeleteDialog] = React.useState(false);

  // Check if user is near bottom of scroll container
  const checkIfNearBottom = () => {
    if (!messagesContainerRef.current) return true;

    const container = messagesContainerRef.current;
    const scrollTop = container.scrollTop;
    const scrollHeight = container.scrollHeight;
    const clientHeight = container.clientHeight;

    // Consider "near bottom" if within 100px of the bottom
    const threshold = 100;
    const isNearBottom = scrollHeight - scrollTop - clientHeight < threshold;

    return isNearBottom;
  };

  // Handle scroll events to detect if user manually scrolled up
  const handleScroll = () => {
    setShouldAutoScroll(checkIfNearBottom());
  };

  // Auto-scroll to bottom only if user is near bottom (smart scrolling)
  React.useEffect(() => {
    if (shouldAutoScroll && messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [conversation?.messages, shouldAutoScroll]);

  // When new messages arrive, check if we should auto-scroll
  React.useEffect(() => {
    // Small delay to ensure DOM is updated
    const timeout = setTimeout(() => {
      const isNearBottom = checkIfNearBottom();
      if (isNearBottom) {
        setShouldAutoScroll(true);
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
      }
    }, 100);

    return () => clearTimeout(timeout);
  }, [conversation?.messages]);

  const handleMessageAction = (
    action: string,
    messageId: string,
    data?: any
  ) => {
    switch (action) {
      case "copy":
        console.log("Message copied:", messageId);
        break;
      case "like":
        console.log("Message liked:", messageId);
        break;
      case "dislike":
        console.log("Message disliked:", messageId);
        break;
      case "regenerate":
        console.log("Regenerating message:", messageId);
        break;
      case "showSources":
        console.log("Showing sources:", data);
        break;
    }
  };

  const handleFileUpload = (files: File[]) => {
    console.log("Files uploaded:", files);
    // Process file uploads
  };

  const handleVoiceInput = () => {
    console.log("Voice input activated");
    // Handle voice input
  };

  const handleDeleteClick = () => {
    setShowDeleteDialog(true);
  };

  const handleConfirmDelete = () => {
    if (conversation) {
      onDeleteConversation?.(conversation.id);
    }
  };

  if (!conversation) {
    return (
      <div
        className={cn(
          "flex flex-col h-full bg-white dark:bg-slate-900",
          className
        )}
      >
        {/* Fresh ChatGPT-like Welcome */}
        <div className="flex-1 flex flex-col items-center justify-center p-4 md:p-8">
          <div className="max-w-4xl mx-auto text-center space-y-8">
            {/* Simple, clean header */}
            <div className="space-y-3 md:space-y-4">
              <h1 className="text-2xl md:text-4xl font-semibold text-slate-900 dark:text-slate-100">
                How can I help you today?
              </h1>
              <p className="text-sm md:text-lg text-slate-600 dark:text-slate-400 max-w-2xl mx-auto px-4">
                LynxAI is your intelligent knowledge assistant that provides
                accurate insights from our comprehensive knowledge
                base, so it can guide you through daily tasks, workflows,
                templates, communication steps, and our operating standards.
              </p>
            </div>
          </div>
        </div>

        <ChatInput
          onSendMessage={onSendMessage}
          onFileUpload={handleFileUpload}
          onVoiceInput={handleVoiceInput}
          isTyping={isTyping}
          placeholder="Ask LynxAI anything..."
        />
      </div>
    );
  }

  return (
    <div className={cn("flex flex-col h-full", className)}>
      {/* Enhanced Chat Header */}
      <div className="flex items-center justify-between p-3 md:p-4 border-b border-slate-200/60 dark:border-slate-700/60 bg-white/80 dark:bg-slate-900/80 backdrop-blur-sm">
        <div className="flex items-center space-x-2 md:space-x-4 min-w-0 flex-1">
          <div className="relative flex-shrink-0">
            <div className="w-8 h-8 md:w-10 md:h-10 rounded-lg md:rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 flex items-center justify-center shadow-lg">
              <Bot className="h-4 w-4 md:h-6 md:w-6 text-white" />
            </div>
            <div className="absolute -bottom-0.5 -right-0.5 md:-bottom-1 md:-right-1 w-2.5 h-2.5 md:w-3 md:h-3 bg-green-500 rounded-full border-2 border-white dark:border-slate-900"></div>
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="font-semibold text-slate-900 dark:text-slate-100 text-sm md:text-lg truncate">
              {conversation.title}
            </h2>
            <p className="text-xs md:text-sm text-slate-600 dark:text-slate-400 flex items-center">
              <MessageSquare className="h-2.5 w-2.5 md:h-3 md:w-3 mr-1 flex-shrink-0" />
              <span className="truncate">
                {conversation.messages.length} messages
              </span>
              <span className="hidden sm:inline">
                {" • "}
                <Clock className="h-2.5 w-2.5 md:h-3 md:w-3 ml-1 mr-1 inline" />
                Updated {conversation.updatedAt.toLocaleDateString()}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-0.5 md:space-x-1 flex-shrink-0">
          {conversation.isPinned && (
            <Badge
              variant="secondary"
              className="hidden md:flex bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400 text-xs"
            >
              <Star className="h-3 w-3 mr-1 fill-current" />
              Pinned
            </Badge>
          )}

          <Button
            variant="ghost"
            size="icon"
            onClick={() => onPinConversation?.(conversation.id)}
            className="h-8 w-8 md:h-10 md:w-10 hover:bg-yellow-100 dark:hover:bg-yellow-900/20"
          >
            <Star
              className={`h-3.5 w-3.5 md:h-4 md:w-4 ${
                conversation.isPinned ? "fill-current text-yellow-500" : ""
              }`}
            />
          </Button>

          <Button
            variant="ghost"
            size="icon"
            onClick={() => onExportConversation?.(conversation.id)}
            className="hidden sm:inline-flex h-8 w-8 md:h-10 md:w-10 hover:bg-blue-100 dark:hover:bg-blue-900/20"
          >
            <Download className="h-3.5 w-3.5 md:h-4 md:w-4" />
          </Button>

          <Button
            variant="ghost"
            size="icon"
            onClick={() => onShareConversation?.(conversation.id)}
            className="hidden sm:inline-flex h-8 w-8 md:h-10 md:w-10 hover:bg-green-100 dark:hover:bg-green-900/20"
          >
            <Share className="h-3.5 w-3.5 md:h-4 md:w-4" />
          </Button>

          <Button
            variant="ghost"
            size="icon"
            onClick={handleDeleteClick}
            className="hidden sm:inline-flex h-8 w-8 md:h-10 md:w-10 hover:bg-red-100 dark:hover:bg-red-900/20"
          >
            <Trash2 className="h-3.5 w-3.5 md:h-4 md:w-4" />
          </Button>

          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 md:h-10 md:w-10 hover:bg-slate-100 dark:hover:bg-slate-800/50"
          >
            <MoreHorizontal className="h-3.5 w-3.5 md:h-4 md:w-4" />
          </Button>
        </div>
      </div>

      {/* Enhanced Messages Area */}
      <div
        ref={messagesContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto custom-scrollbar bg-gradient-to-b from-slate-50/50 to-white dark:from-slate-900/50 dark:to-slate-800"
      >
        {conversation.messages.length === 0 ? (
          <div className="flex items-center justify-center h-full text-muted-foreground p-4 md:p-8">
            <div className="text-center space-y-6 max-w-md">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-100 to-indigo-100 dark:from-blue-900/30 dark:to-indigo-800/30 flex items-center justify-center mx-auto">
                <MessageSquare className="h-8 w-8 text-blue-600 dark:text-blue-400" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  No messages yet
                </h3>
                <p className="text-slate-600 dark:text-slate-400">
                  Start the conversation by typing a message below!
                </p>
              </div>

              {/* Conversation Context if available */}
              {(conversation.context || conversation.tags) && (
                <div className="mt-6">
                  <ConversationContext
                    context={conversation.context}
                    tags={conversation.tags}
                  />
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-1 p-2 md:p-4">
            {/* Show conversation context at the top */}
            {(conversation.context || conversation.tags) &&
              conversation.messages.length > 0 && (
                <div className="p-3 md:p-4 border border-slate-200 dark:border-slate-700 rounded-xl bg-slate-50 dark:bg-slate-800/50 mb-3 md:mb-4">
                  <ConversationContext
                    context={conversation.context}
                    tags={conversation.tags}
                  />
                </div>
              )}

            {conversation.messages.map((message, index) => (
              <div key={message.id}>
                <MessageComponent
                  message={message}
                  onCopy={(content) =>
                    handleMessageAction("copy", message.id, content)
                  }
                  onLike={(id) => handleMessageAction("like", id)}
                  onDislike={(id) => handleMessageAction("dislike", id)}
                  onRegenerate={(id) => handleMessageAction("regenerate", id)}
                  onShowSources={(sources) =>
                    handleMessageAction("showSources", message.id, sources)
                  }
                />
              </div>
            ))}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Chat Input */}
      <ChatInput
        onSendMessage={onSendMessage}
        onFileUpload={handleFileUpload}
        onVoiceInput={handleVoiceInput}
        isTyping={isTyping}
        placeholder="Continue the conversation..."
      />

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        open={showDeleteDialog}
        onOpenChange={setShowDeleteDialog}
        onConfirm={handleConfirmDelete}
        title="Delete Conversation"
        description={`Are you sure you want to delete "${conversation.title}"? This action cannot be undone and all messages will be permanently removed.`}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
      />
    </div>
  );
}
