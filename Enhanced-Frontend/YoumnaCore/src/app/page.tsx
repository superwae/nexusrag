"use client";

import * as React from "react";
import { Layout } from "@/components/layout/layout";
import { ChatInterface } from "@/components/chat/chat-interface";
import { useConversation } from "@/contexts/ConversationContext";
import { apiService, StreamingSource } from "@/services/api";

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
  metadata?: {
    sources?: Source[];
    confidence?: number;
    tokens?: number;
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
}

export default function ChatPage() {
  const {
    currentConversationId,
    conversations,
    messages: contextMessages,
    createNewConversation: createConversationInContext,
    clearCurrentConversation,
    deleteConversation: deleteConversationInContext,
    selectConversation,
  } = useConversation();

  const [localConversation, setLocalConversation] =
    React.useState<Conversation | null>(null);
  const [isTyping, setIsTyping] = React.useState(false);
  const [backendConversationId, setBackendConversationId] = React.useState<
    string | null
  >(() => {
    // Initialize from localStorage on mount to restore conversation on refresh
    if (typeof window !== "undefined") {
      const savedId = localStorage.getItem("currentConversationId");
      console.log(
        "🚀 Initial load - backendConversationId from localStorage:",
        savedId
      );
      return savedId;
    }
    return null;
  });

  // Sync backend conversation ID with context on mount/refresh
  React.useEffect(() => {
    console.log(
      "🔄 useEffect triggered - currentConversationId:",
      currentConversationId
    );
    if (currentConversationId) {
      console.log(
        "✅ Setting backendConversationId to:",
        currentConversationId
      );
      setBackendConversationId(currentConversationId);
    } else if (currentConversationId === null) {
      console.log("🗑️ Clearing backendConversationId");
      setBackendConversationId(null);
    }
  }, [currentConversationId]);

  // Sync context messages with local conversation
  React.useEffect(() => {
    if (currentConversationId) {
      // DEBUG: Log raw messages from backend to see what we're getting
      console.log("🔍 RAW contextMessages from backend:", contextMessages);

      // Convert backend messages to local format
      const convertedMessages: Message[] = contextMessages.map((msg) => {
        // DEBUG: Log each message's raw data
        console.log("📦 Raw message from backend:", {
          message_id: msg.message_id,
          id: (msg as any).id,
          role: msg.role,
          message_type: (msg as any).message_type,
          role_type: typeof msg.role,
          has_role: "role" in msg,
          has_message_type: "message_type" in msg,
          all_keys: Object.keys(msg),
          raw_msg: msg,
        });

        // CRITICAL: Detect if message content is HTML by checking the content itself
        const contentLower = msg.content.trimStart().toLowerCase();
        const isHtml =
          contentLower.startsWith("<!doctype") ||
          contentLower.startsWith("<html") ||
          contentLower.startsWith("<head") ||
          contentLower.startsWith("<body") ||
          msg.metadata?.isTemplate === true ||
          (msg as any).isHtml === true ||
          (msg as any).is_html === true;

        // Debug: Log HTML messages
        if (isHtml) {
          console.log("🔍 Converting HTML message:", {
            message_id: msg.message_id,
            backend_isHtml: (msg as any).isHtml,
            backend_is_html: (msg as any).is_html,
            metadata_isTemplate: msg.metadata?.isTemplate,
            detected_by_content:
              contentLower.startsWith("<!doctype") ||
              contentLower.startsWith("<html") ||
              contentLower.startsWith("<head") ||
              contentLower.startsWith("<body"),
            converted_isHtml: isHtml,
            content_preview: msg.content.substring(0, 100),
          });
        }

        return {
          id: (msg as any).id?.toString() || msg.message_id, // Backend uses 'id' (number) not 'message_id' (string)
          content: msg.content,
          role: (msg as any).message_type || msg.role, // Backend uses 'message_type' not 'role'
          timestamp: (msg as any).created_at || msg.timestamp, // Use created_at if available, fallback to timestamp
          status: "delivered" as const,
          isHtml: isHtml, // Preserve isHtml/is_html flag from backend so ShadowTemplate renders HTML content
          metadata: msg.metadata as any, // Type conversion for metadata
        };
      });

      // Find the current conversation from the conversations list to get its title
      const currentConv = conversations.find(
        (conv) => (conv.id || conv.conversation_id) === currentConversationId
      );

      setLocalConversation({
        id: currentConversationId,
        title: currentConv?.title || "Conversation", // Use actual title from backend, fallback to "Conversation"
        messages: convertedMessages,
        createdAt: currentConv?.created_at
          ? new Date(currentConv.created_at)
          : new Date(),
        updatedAt: currentConv?.updated_at
          ? new Date(currentConv.updated_at)
          : new Date(),
      });
    } else {
      setLocalConversation(null);
    }
  }, [currentConversationId, contextMessages, conversations]);

  const handleSendMessage = async (message: string, attachments?: File[]) => {
    if (isTyping) return;

    // Use backend conversation ID for context tracking
    // Backend will create new conversation if not provided
    const conversationId = backendConversationId;
    console.log("🔍 Sending message with conversation ID:", conversationId);
    console.log("🔍 backendConversationId state:", backendConversationId);
    console.log(
      "🔍 currentConversationId from context:",
      currentConversationId
    );
    console.log(
      "🔍 localStorage currentConversationId:",
      typeof window !== "undefined"
        ? localStorage.getItem("currentConversationId")
        : null
    );

    // Add user message to local state immediately
    const userMessage: Message = {
      id: Date.now().toString(),
      content: message,
      role: "user",
      timestamp: new Date(),
      status: "sent",
    };

    setLocalConversation((prev) =>
      prev
        ? {
            ...prev,
            messages: [...prev.messages, userMessage],
            updatedAt: new Date(),
          }
        : {
            id: conversationId
              ? conversationId.toString()
              : Date.now().toString(),
            title: message.slice(0, 50) + (message.length > 50 ? "..." : ""),
            messages: [userMessage],
            createdAt: new Date(),
            updatedAt: new Date(),
          }
    );

    // Create empty AI message for streaming
    const aiMessageId = (Date.now() + 1).toString();
    const aiMessage: Message = {
      id: aiMessageId,
      content: "",
      role: "assistant",
      timestamp: new Date(),
      status: "sending",
      isStreaming: true,
      streamingStatus: "checking_templates",
      metadata: {
        sources: [],
      },
    };

    setLocalConversation((prev) =>
      prev
        ? {
            ...prev,
            messages: [...prev.messages, aiMessage],
            updatedAt: new Date(),
          }
        : null
    );

    setIsTyping(true);

    // Use streaming API with conversation ID
    try {
      await apiService.queryStream(
        message,
        {
          onConversationCreated: (newConversationId: string) => {
            console.log("✨ Conversation created:", newConversationId);
            setBackendConversationId(newConversationId);
            // Update local conversation ID
            setLocalConversation((prev) =>
              prev ? { ...prev, id: newConversationId } : prev
            );
            // Store in localStorage for persistence on refresh
            if (typeof window !== "undefined") {
              localStorage.setItem("currentConversationId", newConversationId);
              console.log(
                "💾 Saved to localStorage:",
                localStorage.getItem("currentConversationId")
              );
            }
          },

          onConversationReused: (existingConversationId: string) => {
            console.log("Conversation reused:", existingConversationId);
            setBackendConversationId(existingConversationId);
            // Ensure it's stored in localStorage
            if (typeof window !== "undefined") {
              localStorage.setItem(
                "currentConversationId",
                existingConversationId
              );
            }
          },

          onCheckingTemplates: () => {
            updateMessageStatus(aiMessageId, {
              streamingStatus: "checking_templates",
            });
          },

          onProcessing: () => {
            updateMessageStatus(aiMessageId, { streamingStatus: "processing" });
          },

          onSearching: () => {
            updateMessageStatus(aiMessageId, { streamingStatus: "searching" });
          },

          onSources: (sources: StreamingSource[]) => {
            updateMessageStatus(aiMessageId, {
              streamingStatus: "sources",
              metadata: {
                sources: sources.map((s) => ({
                  file: s.file,
                  type: s.type,
                  similarity: s.similarity,
                })),
              },
            });
          },

          onGenerating: () => {
            updateMessageStatus(aiMessageId, { streamingStatus: "generating" });
          },

          onChunk: (chunk: string) => {
            setLocalConversation((prev) => {
              if (!prev) return prev;
              const updatedMessages = prev.messages.map((msg) =>
                msg.id === aiMessageId
                  ? {
                      ...msg,
                      content: msg.content + chunk,
                      streamingStatus: "streaming" as const,
                    }
                  : msg
              );
              return { ...prev, messages: updatedMessages };
            });
          },

          onComplete: (
            fullAnswer: string,
            isHtml?: boolean,
            isTemplate?: boolean,
            templateName?: string
          ) => {
            setLocalConversation((prev) => {
              if (!prev) return prev;
              const updatedMessages = prev.messages.map((msg) =>
                msg.id === aiMessageId
                  ? {
                      ...msg,
                      content: fullAnswer,
                      isHtml:
                        isHtml !== undefined
                          ? isHtml
                          : fullAnswer.trimStart().startsWith("<!DOCTYPE") ||
                            fullAnswer.trimStart().startsWith("<html") ||
                            fullAnswer.trimStart().startsWith("<head") ||
                            fullAnswer.trimStart().startsWith("<body"),
                      isStreaming: false,
                      streamingStatus: "complete" as const,
                      status: "delivered" as const,
                      metadata: {
                        ...msg.metadata,
                        isTemplate: isTemplate || false,
                        templateName: templateName,
                      },
                    }
                  : msg
              );
              return {
                ...prev,
                messages: updatedMessages,
                updatedAt: new Date(),
              };
            });
            setIsTyping(false);
          },

          onError: (error: string) => {
            console.error("Streaming error:", error);
            updateMessageStatus(aiMessageId, {
              content: `I apologize, but I'm having trouble connecting to the backend service.\n\n**Error:** ${error}\n\n**Troubleshooting:**\n- Ensure the Flask API server is running on port 5000\n- Check: \`python app.py\`\n- Verify the API URL in \`src/config/api.ts\`\n\nPlease start the backend server and try again.`,
              isStreaming: false,
              status: "error",
            });
            setIsTyping(false);
          },
        },
        conversationId || undefined // Pass conversation ID (GUID string) to backend
      );
    } catch (error) {
      console.error("Error sending message:", error);
      updateMessageStatus(aiMessageId, {
        content: `I apologize, but I'm having trouble connecting to the backend service.\n\n**Error:** ${
          error instanceof Error ? error.message : "Unknown error"
        }\n\n**Troubleshooting:**\n- Ensure the Flask API server is running on port 5000\n- Check: \`python app.py\`\n- Verify the API URL in \`src/config/api.ts\`\n\nPlease start the backend server and try again.`,
        isStreaming: false,
        status: "error",
      });
      setIsTyping(false);
    }
  };

  const updateMessageStatus = (
    messageId: string,
    updates: Partial<Message>
  ) => {
    setLocalConversation((prev) => {
      if (!prev) return prev;
      const updatedMessages = prev.messages.map((msg) =>
        msg.id === messageId ? { ...msg, ...updates } : msg
      );
      return { ...prev, messages: updatedMessages };
    });
  };

  const handleNewConversation = async () => {
    console.log("🆕 Starting new conversation - clearing all state");

    // Log current localStorage state
    if (typeof window !== "undefined") {
      console.log(
        "📦 Before clear - localStorage:",
        localStorage.getItem("currentConversationId")
      );
    }

    // Clear local state first
    setLocalConversation(null);
    setBackendConversationId(null);

    // Explicitly clear localStorage
    if (typeof window !== "undefined") {
      localStorage.removeItem("currentConversationId");
      console.log("🗑️ Manually removed from localStorage");
    }

    // Clear context (this also clears localStorage)
    clearCurrentConversation();

    // Don't create conversation yet - it will be created when first message is sent
    console.log(
      "✅ Ready for new conversation - will be created on first message"
    );

    // Note: We're NOT calling loadConversations here to avoid fetching empty conversations from backend
  };

  const handleDeleteConversation = (conversationId: string) => {
    deleteConversationInContext(conversationId);
  };

  const handlePinConversation = (conversationId: string) => {
    setLocalConversation((prev) =>
      prev && prev.id === conversationId
        ? {
            ...prev,
            isPinned: !prev.isPinned,
          }
        : prev
    );
  };

  const handleExportConversation = (conversationId: string) => {
    console.log("Exporting conversation:", conversationId);
    // Implement export functionality
  };

  const handleShareConversation = (conversationId: string) => {
    console.log("Sharing conversation:", conversationId);
    // Implement share functionality
  };

  return (
    <Layout>
      <div className="h-full flex flex-col">
        {/* Chat Interface */}
        <div className="flex-1 overflow-hidden">
          <ChatInterface
            conversation={localConversation || undefined}
            onSendMessage={handleSendMessage}
            onNewConversation={handleNewConversation}
            onDeleteConversation={handleDeleteConversation}
            onPinConversation={handlePinConversation}
            onExportConversation={handleExportConversation}
            onShareConversation={handleShareConversation}
            isTyping={isTyping}
            className="h-full"
          />
        </div>
      </div>
    </Layout>
  );
}
