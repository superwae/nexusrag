"use client";

import * as React from "react";

export const dynamic = "force-dynamic";
import { Layout } from "@/components/layout/layout";
import { ChatInterface } from "@/components/chat/chat-interface";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Plus,
  Bot,
  Sparkles,
  Zap,
  MessageSquare,
  FileText,
  Search,
  TrendingUp,
  Brain,
  Shield,
  Clock,
  Star,
} from "lucide-react";

// Dashboard-specific types (compatible with chat-interface expectations)
interface Message {
  id: string;
  content: string;
  role: "user" | "assistant";
  timestamp: Date;
  isTyping?: boolean;
  isHtml?: boolean;
  status?: "sending" | "sent" | "delivered" | "error";
  metadata?: {
    sources?: Array<{
      file: string;
      type: string;
      similarity: string;
    }>;
    confidence?: number;
    tokens?: number;
    searchQuery?: string;
    documentsRetrieved?: number;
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

export default function DashboardPage() {
  const [conversation, setConversation] = React.useState<
    Conversation | undefined
  >(undefined);
  const [isLoading, setIsLoading] = React.useState(false);
  const [isTyping, setIsTyping] = React.useState(false);

  const handleSendMessage = async (message: string, attachments?: File[]) => {
    if (!conversation) {
      // Create new conversation
      const newConversation: Conversation = {
        id: Date.now().toString(),
        title: message.slice(0, 50) + (message.length > 50 ? "..." : ""),
        messages: [],
        createdAt: new Date(),
        updatedAt: new Date(),
      };
      setConversation(newConversation);
    }

    // Add user message
    const userMessage: Message = {
      id: Date.now().toString(),
      content: message,
      role: "user",
      timestamp: new Date(),
      status: "sent",
    };

    setConversation((prev) =>
      prev
        ? {
            ...prev,
            messages: [...prev.messages, userMessage],
            updatedAt: new Date(),
          }
        : undefined
    );

    setIsLoading(true);
    setIsTyping(true);

    // Simulate typing delay
    await new Promise((resolve) => setTimeout(resolve, 1000));

    // API call to RAG system
    try {
      const response = await fetch("http://localhost:8000/query", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          query: message,
          conversation_id: conversation?.id || undefined,
          stream: false,
        }),
      });

      const data = await response.json();

      // Add assistant response
      const assistantMessage: Message = {
        id: data.messageId || (Date.now() + 1).toString(),
        content:
          data.response ||
          data.answer ||
          "I'm here to help! This is a simulated response. The actual RAG system integration will provide intelligent responses based on your knowledge base.",
        role: "assistant",
        timestamp: new Date(),
        status: "delivered",
        metadata: data.metadata || data.sources,
      };

      setConversation((prev) =>
        prev
          ? {
              ...prev,
              id: data.conversationId || prev.id,
              messages: [...prev.messages, assistantMessage],
              updatedAt: new Date(),
            }
          : {
              id: data.conversationId || Date.now().toString(),
              title: message.slice(0, 50) + (message.length > 50 ? "..." : ""),
              messages: [userMessage, assistantMessage],
              createdAt: new Date(),
              updatedAt: new Date(),
            }
      );
    } catch (error) {
      console.error("Error sending message:", error);

      // Fallback response
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        content:
          "I apologize, but I'm having trouble processing your request right now. Please try again in a moment.",
        role: "assistant",
        timestamp: new Date(),
        status: "error",
      };

      setConversation((prev) =>
        prev
          ? {
              ...prev,
              messages: [...prev.messages, errorMessage],
              updatedAt: new Date(),
            }
          : {
              id: Date.now().toString(),
              title: message.slice(0, 50) + (message.length > 50 ? "..." : ""),
              messages: [userMessage, errorMessage],
              createdAt: new Date(),
              updatedAt: new Date(),
            }
      );
    } finally {
      setIsLoading(false);
      setIsTyping(false);
    }
  };

  const handleNewConversation = () => {
    setConversation(undefined);
  };

  const handleDeleteConversation = (conversationId: string) => {
    if (conversation?.id === conversationId) {
      setConversation(undefined);
    }
  };

  const handlePinConversation = (conversationId: string) => {
    setConversation((prev) =>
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
      <div className="h-full flex flex-col bg-slate-50 dark:bg-slate-900 transition-all duration-500">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-200/60 dark:border-slate-700/60 bg-white dark:bg-slate-900">
          <div className="flex items-center space-x-4">
            <div className="w-12 h-12 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center shadow-sm">
              <Bot className="h-7 w-7 text-slate-800 dark:text-slate-200" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
                LynxAI
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-400 flex items-center">
                <Shield className="h-3 w-3 mr-1" />
                Your intelligent executive assistant
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <Badge
              variant="secondary"
              className="bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100"
            >
              <div className="w-2 h-2 bg-green-500 rounded-full mr-2"></div>
              Ready
            </Badge>
            <Button
              onClick={handleNewConversation}
              variant="outline"
              size="sm"
              className="flex items-center space-x-2 hover:bg-slate-100 dark:hover:bg-slate-800 transition-all duration-200"
            >
              <Plus className="h-4 w-4" />
              <span>New chat</span>
            </Button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-hidden">
          {!conversation ? (
            <div className="h-full flex items-center justify-center p-6">
              <div className="max-w-3xl w-full">
                <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 md:p-8 shadow-sm">
                  <div className="flex items-start md:items-center justify-between flex-col md:flex-row gap-4">
                    <div className="flex items-center gap-4">
                      <div className="w-14 h-14 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center">
                        <Bot className="h-7 w-7 text-slate-800 dark:text-slate-200" />
                      </div>
                      <div>
                        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Ask anything from your knowledge base</h2>
                        <p className="text-sm text-slate-600 dark:text-slate-400">LynxAI will search your documents and provide precise, sourced answers.</p>
                      </div>
                    </div>
                    <Button onClick={handleNewConversation} className="shrink-0">Start a new chat</Button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-6">
                    <div className="rounded-lg border border-slate-200 dark:border-slate-700 p-4 bg-slate-50 dark:bg-slate-800">
                      <div className="text-sm font-medium text-slate-900 dark:text-slate-100 mb-1">Quick tips</div>
                      <ul className="text-sm text-slate-600 dark:text-slate-400 list-disc pl-5 space-y-1">
                        <li>Ask about specific topics or documents</li>
                        <li>Upload files on the Upload page</li>
                        <li>Cite sources with “show sources”</li>
                      </ul>
                    </div>
                    <div className="rounded-lg border border-slate-200 dark:border-slate-700 p-4 bg-slate-50 dark:bg-slate-800">
                      <div className="text-sm font-medium text-slate-900 dark:text-slate-100 mb-1">Examples</div>
                      <ul className="text-sm text-slate-600 dark:text-slate-400 list-disc pl-5 space-y-1">
                        <li>“Summarize the latest policy changes”</li>
                        <li>“Find the Q3 revenue from reports”</li>
                        <li>“What did we agree on with ACME?”</li>
                      </ul>
                    </div>
                    <div className="rounded-lg border border-slate-200 dark:border-slate-700 p-4 bg-slate-50 dark:bg-slate-800">
                      <div className="text-sm font-medium text-slate-900 dark:text-slate-100 mb-1">Shortcuts</div>
                      <ul className="text-sm text-slate-600 dark:text-slate-400 list-disc pl-5 space-y-1">
                        <li>Enter to send, Shift+Enter to newline</li>
                        <li>Attach docs with the clip icon</li>
                        <li>Export templates to PDF</li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <ChatInterface
              conversation={conversation}
              onSendMessage={handleSendMessage}
              onNewConversation={handleNewConversation}
              onDeleteConversation={handleDeleteConversation}
              onPinConversation={handlePinConversation}
              onExportConversation={handleExportConversation}
              onShareConversation={handleShareConversation}
              isTyping={isTyping}
              className="h-full"
            />
          )}
        </div>
      </div>
    </Layout>
  );
}
