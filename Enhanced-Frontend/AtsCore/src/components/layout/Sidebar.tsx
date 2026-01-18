"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  MessageSquare,
  MessageCircle,
  Database,
  Upload,
  Plus,
  Users,
  Link2,
  FileText,
  Settings,
  FileStack,
  Activity,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ApiStatus } from "@/types";
import { useIsAdmin } from "@/contexts/AuthContext";
import { useConversation } from "@/contexts/ConversationContext";
import { API_CONFIG } from "@/config/api";

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
  apiStatus?: ApiStatus;
}

interface NavItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  href?: string;
  badge?: string | number;
}

export function Sidebar({
  isOpen = true,
  onClose,
  apiStatus = "connecting",
}: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const isAdmin = useIsAdmin();
  const { createNewConversation, clearCurrentConversation } = useConversation();
  const [whatsappMode, setWhatsappMode] = React.useState<"direct" | "flow">("flow");

  // Fetch WhatsApp mode on mount
  React.useEffect(() => {
    const fetchWhatsappConfig = async () => {
      try {
        const response = await fetch(`${API_CONFIG.BASE_URL}/api/whatsapp/config`);
        if (response.ok) {
          const data = await response.json();
          setWhatsappMode(data.message_mode || "flow");
        }
      } catch (error) {
        console.log("Could not fetch WhatsApp config, using default flow mode");
      }
    };
    fetchWhatsappConfig();
  }, []);

  // Base navigation items available to all users
  const baseNavItems: NavItem[] = [
    {
      id: "chat",
      label: "New Chat",
      icon: MessageSquare,
      href: "/",
    },
    {
      id: "upload",
      label: "Upload Files",
      icon: Upload,
      href: "/upload",
    },
  ];

  // Admin-only navigation items
  // WhatsApp Flow/Session pages are only shown when in "flow" mode
  const adminNavItems: NavItem[] = [
    {
      id: "users",
      label: "User Management",
      icon: Users,
      href: "/admin/users",
    },
    {
      id: "query-logs",
      label: "Query Logs",
      icon: FileText,
      href: "/admin/query-logs",
    },
    // Only show WhatsApp management pages when in flow mode
    ...(whatsappMode === "flow"
      ? [
          {
            id: "whatsapp-flows",
            label: "WhatsApp Flows",
            icon: MessageCircle,
            href: "/admin/whatsapp/flows",
          },
          {
            id: "whatsapp-sessions",
            label: "WhatsApp Sessions",
            icon: Activity,
            href: "/admin/whatsapp/sessions",
          },
        ]
      : []),
    {
      id: "database",
      label: "Database",
      icon: Database,
      href: "/database",
    },
    {
      id: "system-config",
      label: "System Config",
      icon: Settings,
      href: "/admin/config",
    },
  ];

  // Combine nav items based on user role
  const navItems: NavItem[] = isAdmin
    ? [...baseNavItems, ...adminNavItems]
    : baseNavItems;

  const handleNewChat = async () => {
    try {
      console.log("🆕 Starting new conversation...");

      // Clear old conversation - DON'T create a new one yet
      // The conversation will be created automatically when the first message is sent
      if (typeof window !== "undefined") {
        localStorage.removeItem("currentConversationId");
      }
      clearCurrentConversation();

      console.log("✅ Cleared conversation - ready for new chat");

      // Navigate to home page to show the welcome screen
      router.push("/");
    } catch (error) {
      console.error("❌ Error in handleNewChat:", error);
    }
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

      {/* Sidebar */}
      <div
        className={cn(
          "flex flex-col h-full bg-gradient-to-b from-teal-50/80 via-cyan-50/50 to-sky-50/30 dark:from-slate-900 dark:to-slate-800 border-r border-teal-200/60 dark:border-slate-700/60 transition-all duration-300",
          "fixed md:relative z-50 md:z-auto",
          isOpen
            ? "w-64 translate-x-0"
            : "w-64 -translate-x-full md:w-0 md:translate-x-0 overflow-hidden"
        )}
      >
        {/* Enhanced New Chat Button */}
        <div className="p-4 border-b border-teal-200/60 dark:border-slate-700/60">
          <Button
            onClick={handleNewChat}
            className="w-full bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white h-12 font-semibold rounded-xl shadow-lg shadow-cyan-500/25 hover:shadow-xl hover:shadow-cyan-500/30 transition-all duration-300 hover:scale-105"
          >
            <Plus className="h-5 w-5 mr-2" />
            New Conversation
          </Button>
        </div>

        {/* Enhanced Navigation */}
        <nav className="flex-1 overflow-y-auto p-4 space-y-2 custom-scrollbar">
          {/* Main Navigation Items */}
          {navItems.map((item, index) => {
            const Icon = item.icon;
            // Check if current path matches the nav item
            // For root path "/", only match exactly
            // For other paths, match if pathname starts with the href
            const isActive = item.href === "/" 
              ? pathname === "/" 
              : pathname?.startsWith(item.href || "");

            return (
              <div key={item.id} className="relative">
                <Link href={item.href || "#"}>
                  <Button
                    variant="ghost"
                    className={cn(
                      "w-full justify-start h-12 px-4 rounded-xl font-medium transition-all duration-200 group relative overflow-hidden",
                      isActive
                        ? "bg-gradient-to-r from-teal-100/80 to-cyan-100/80 dark:bg-cyan-900/20 text-slate-900 dark:text-slate-100 shadow-md border-l-4 border-cyan-500 animate-fadeIn"
                        : "hover:bg-white/60 dark:hover:bg-slate-800/50 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100 hover:shadow-sm hover:border-l-2 hover:border-cyan-300/80"
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-5 w-5 mr-3 transition-colors",
                        isActive
                          ? "text-slate-900 dark:text-slate-100"
                          : "text-slate-500 dark:text-slate-400 group-hover:text-slate-700 dark:group-hover:text-slate-300"
                      )}
                    />
                    <span className="flex-1 text-left text-sm font-medium">
                      {item.label}
                    </span>
                    {/* Active indicator dot */}
                    {isActive && (
                      <div className="absolute right-2 w-2 h-2 bg-cyan-500 dark:bg-cyan-400 rounded-full animate-pulse" />
                    )}
                    {item.badge && (
                      <Badge
                        variant="secondary"
                        className="ml-2 h-6 px-2 text-xs rounded-full bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-200"
                      >
                        {item.badge}
                      </Badge>
                    )}
                  </Button>
                </Link>
              </div>
            );
          })}

          {/* Conversation history will be added here when backend supports it */}
        </nav>

        {/* Bottom Section */}
        <div className="p-4 border-t border-teal-200/60 dark:border-slate-700/60">
          {/* AI Status Indicator */}
          <div
            className={cn(
              "flex items-center space-x-3 p-3 rounded-xl border transition-all duration-300",
              apiStatus === "online"
                ? "bg-gradient-to-r from-teal-50 to-cyan-50 dark:bg-cyan-900/20 border-cyan-200 dark:border-cyan-800"
                : apiStatus === "connecting"
                ? "bg-yellow-50 dark:bg-yellow-900/20 border-yellow-200 dark:border-yellow-800"
                : "bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800"
            )}
          >
            <div
              className={cn(
                "w-3 h-3 rounded-full transition-all duration-300",
                apiStatus === "online"
                  ? "bg-green-500"
                  : apiStatus === "connecting"
                  ? "bg-yellow-500 animate-pulse-soft"
                  : "bg-red-500 animate-pulse-soft"
              )}
            ></div>
            <div className="flex-1">
              <p
                className={cn(
                  "text-xs font-medium",
                  apiStatus === "online"
                    ? "text-green-700 dark:text-green-300"
                    : apiStatus === "connecting"
                    ? "text-yellow-700 dark:text-yellow-300"
                    : "text-red-700 dark:text-red-300"
                )}
              >
                LynxAI{" "}
                {apiStatus === "online"
                  ? "Online"
                  : apiStatus === "connecting"
                  ? "Connecting"
                  : "Offline"}
              </p>
              <p
                className={cn(
                  "text-xs",
                  apiStatus === "online"
                    ? "text-green-600 dark:text-green-400"
                    : apiStatus === "connecting"
                    ? "text-yellow-600 dark:text-yellow-400"
                    : "text-red-600 dark:text-red-400"
                )}
              >
                {apiStatus === "online"
                  ? "Ready to assist"
                  : apiStatus === "connecting"
                  ? "Establishing connection..."
                  : "Reconnecting..."}
              </p>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
