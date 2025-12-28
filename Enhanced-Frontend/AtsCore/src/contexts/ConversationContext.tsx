"use client";

import React, {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
} from "react";
import { apiService } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import type { Conversation, Message } from "@/types";

interface ConversationContextType {
  // State
  conversations: Conversation[];
  currentConversationId: string | null;
  messages: Message[];
  isLoading: boolean;
  error: string | null;

  // Actions
  loadConversations: () => Promise<void>;
  selectConversation: (conversationId: string) => Promise<void>;
  createNewConversation: (title?: string) => Promise<string | null>;
  deleteConversation: (conversationId: string) => Promise<void>;
  updateConversationTitle: (
    conversationId: string,
    title: string
  ) => Promise<void>;
  addMessage: (message: Message) => void;
  clearCurrentConversation: () => void;
  refreshMessages: () => Promise<void>;
}

const ConversationContext = createContext<ConversationContextType | undefined>(
  undefined
);

export function ConversationProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentConversationId, setCurrentConversationId] = useState<
    string | null
  >(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasRestoredSession, setHasRestoredSession] = useState(false);

  // Load user's conversations
  const loadConversations = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await apiService.getConversations(1, 50);
      // Ensure conversations is always an array
      setConversations(response.conversations || []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load conversations"
      );
      console.error("Failed to load conversations:", err);
      // Set empty array on error to prevent undefined issues
      setConversations([]);
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Load messages for a specific conversation
  const loadMessages = useCallback(async (conversationId: string) => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await apiService.getConversationMessages(conversationId);
      setMessages(response.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load messages");
      console.error("Failed to load messages:", err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Select a conversation and load its messages
  const selectConversation = useCallback(
    async (conversationId: string) => {
      setCurrentConversationId(conversationId);

      // Store in localStorage for persistence immediately
      if (typeof window !== "undefined") {
        localStorage.setItem("currentConversationId", conversationId);
      }

      // Try to load messages, but don't fail if it doesn't work
      try {
        await loadMessages(conversationId);
      } catch (err) {
        console.warn(
          "Could not load messages for conversation:",
          conversationId,
          err
        );
        // Keep the conversation ID set even if messages fail to load
      }
    },
    [loadMessages]
  );

  // Create a new conversation
  const createNewConversation = useCallback(
    async (title?: string): Promise<string | null> => {
      try {
        setIsLoading(true);
        setError(null);
        const response = await apiService.createConversation(title);

        // Debug: Log the full API response
        console.log("📝 Create conversation API response:", response);

        // Backend can return conversation in two formats:
        // 1. Wrapped: { conversation: {...}, message: "..." }
        // 2. Direct: { id: "...", title: "...", ... }
        const newConversation = response.conversation || response;

        // Validate conversation object before adding
        if (!newConversation || typeof newConversation !== "object") {
          console.error("❌ Invalid conversation response:", response);
          throw new Error("No conversation object returned from server");
        }

        // Backend returns 'id' not 'conversation_id'
        const conversationId =
          newConversation.id || newConversation.conversation_id;

        if (!conversationId) {
          console.error("❌ No conversation ID in object:", newConversation);
          throw new Error("No conversation ID returned from server");
        }

        console.log("✅ Successfully created conversation:", conversationId);

        // Only add to list if it has a valid ID
        // Cast to Conversation type to satisfy TypeScript
        setConversations((prev) => [newConversation as Conversation, ...prev]);
        setCurrentConversationId(conversationId);
        setMessages([]);

        // Store in localStorage
        if (typeof window !== "undefined") {
          localStorage.setItem("currentConversationId", conversationId);
        }

        return conversationId;
      } catch (err) {
        const errorMessage =
          err instanceof Error ? err.message : "Failed to create conversation";
        setError(errorMessage);
        console.error("❌ Failed to create conversation:", err);
        return null;
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  // Delete a conversation
  const deleteConversation = useCallback(
    async (conversationId: string) => {
      try {
        setIsLoading(true);
        setError(null);
        const result = await apiService.deleteConversation(conversationId);

        if (result.success) {
          setConversations((prev) =>
            // Backend uses 'id' not 'conversation_id'
            prev.filter(
              (conv) => (conv.id || conv.conversation_id) !== conversationId
            )
          );

          // If we deleted the current conversation, clear it
          if (currentConversationId === conversationId) {
            setCurrentConversationId(null);
            setMessages([]);
            if (typeof window !== "undefined") {
              localStorage.removeItem("currentConversationId");
            }
          }
        } else {
          throw new Error(result.error || "Failed to delete conversation");
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to delete conversation"
        );
        console.error("Failed to delete conversation:", err);
      } finally {
        setIsLoading(false);
      }
    },
    [currentConversationId]
  );

  // Update conversation title
  const updateConversationTitle = useCallback(
    async (conversationId: string, title: string) => {
      try {
        console.log(
          `📝 Updating conversation ${conversationId} title to: "${title}"`
        );
        setIsLoading(true);
        setError(null);
        const result = await apiService.updateConversation(
          conversationId,
          title
        );

        console.log("📝 Update conversation result:", result);

        if (result.success && result.conversation) {
          console.log(
            "✅ Conversation title updated successfully:",
            result.conversation
          );
          setConversations((prev) =>
            prev.map((conv) =>
              // Backend uses 'id' not 'conversation_id'
              (conv.id || conv.conversation_id) === conversationId
                ? result.conversation!
                : conv
            )
          );
        } else {
          console.error("❌ Failed to update conversation:", result.error);
          throw new Error(result.error || "Failed to update conversation");
        }
      } catch (err) {
        const errorMessage =
          err instanceof Error ? err.message : "Failed to update conversation";
        setError(errorMessage);
        console.error("❌ Failed to update conversation:", err);
        throw err; // Re-throw so caller knows it failed
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  // Add a message to the current conversation
  const addMessage = useCallback((message: Message) => {
    setMessages((prev) => [...prev, message]);
  }, []);

  // Clear current conversation (for starting a new chat)
  const clearCurrentConversation = useCallback(() => {
    setCurrentConversationId(null);
    setMessages([]);
    if (typeof window !== "undefined") {
      localStorage.removeItem("currentConversationId");
      console.log("🗑️ Cleared currentConversationId from localStorage");
    }
  }, []);

  // Refresh messages for current conversation
  const refreshMessages = useCallback(async () => {
    if (currentConversationId) {
      await loadMessages(currentConversationId);
    }
  }, [currentConversationId, loadMessages]);

  // Load conversations and restore session when user is authenticated
  useEffect(() => {
    if (!isAuthenticated) {
      // Clear conversations when user logs out
      setConversations([]);
      setCurrentConversationId(null);
      setMessages([]);
      return;
    }

    // Load conversations only when authenticated
    // Wrap in try-catch to handle cases where backend endpoints don't exist yet
    loadConversations().catch((err) => {
      console.warn(
        "Could not load conversations - backend may not have this endpoint yet:",
        err
      );
    });

    // Restore last conversation from localStorage ONLY if currentConversationId is not already set
    // This prevents restoring after the user explicitly cleared it
    if (
      typeof window !== "undefined" &&
      currentConversationId === null &&
      !hasRestoredSession
    ) {
      const savedConversationId = localStorage.getItem("currentConversationId");
      if (savedConversationId) {
        console.log(
          "🔄 ConversationContext: Restoring conversation ID:",
          savedConversationId
        );
        // Set the conversation ID immediately
        setCurrentConversationId(savedConversationId);
        setHasRestoredSession(true);
        // Try to load messages in the background
        loadMessages(savedConversationId).catch((err) => {
          console.warn(
            "Could not load messages for restored conversation:",
            err
          );
          // Keep the conversation ID set even if messages fail to load
        });
      } else {
        // No saved conversation - DON'T create one automatically
        // Let the user start a new conversation when they're ready
        console.log(
          "🆕 No saved conversation - user will start one when ready"
        );
        setHasRestoredSession(true);
      }
    }
  }, [isAuthenticated]); // eslint-disable-line react-hooks/exhaustive-deps

  const value: ConversationContextType = {
    conversations,
    currentConversationId,
    messages,
    isLoading,
    error,
    loadConversations,
    selectConversation,
    createNewConversation,
    deleteConversation,
    updateConversationTitle,
    addMessage,
    clearCurrentConversation,
    refreshMessages,
  };

  return (
    <ConversationContext.Provider value={value}>
      {children}
    </ConversationContext.Provider>
  );
}

// Custom hook to use the conversation context
export function useConversation() {
  const context = useContext(ConversationContext);
  if (context === undefined) {
    throw new Error(
      "useConversation must be used within a ConversationProvider"
    );
  }
  return context;
}
