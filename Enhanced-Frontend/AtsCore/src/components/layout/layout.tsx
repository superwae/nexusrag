"use client";

import * as React from "react";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";
import { ConversationsSidebar } from "@/components/chat/conversations-sidebar";
import { ToastProvider } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import { useApiStatus } from "@/hooks/useApiStatus";
import { usePathname } from "next/navigation";

interface LayoutProps {
  children: React.ReactNode;
  className?: string;
}

export function Layout({ children, className }: LayoutProps) {
  const [sidebarOpen, setSidebarOpen] = React.useState(true);
  const [conversationsSidebarOpen, setConversationsSidebarOpen] =
    React.useState(true); // Changed to true - open by default
  const [isMobile, setIsMobile] = React.useState(false);
  const pathname = usePathname();

  // API status monitoring - only check on page load and when tab becomes visible
  // No continuous polling to avoid draining PostHog free tier requests
  const { status: apiStatus } = useApiStatus({
    checkInterval: 300000, // 5 minutes (only used as fallback, not actively polled)
    maxRetryInterval: 600000, // 10 minutes max
    enabled: true,
    pollingEnabled: false, // Disable continuous polling
  });

  // Detect screen size changes
  React.useEffect(() => {
    const checkScreenSize = () => {
      const isMobileView = window.innerWidth < 768;
      setIsMobile(isMobileView);

      // Auto-close sidebar on mobile, auto-open on desktop
      if (isMobileView) {
        setSidebarOpen(false);
      } else {
        setSidebarOpen(true);
      }
    };

    // Check on mount
    checkScreenSize();

    // Add resize listener
    window.addEventListener("resize", checkScreenSize);
    return () => window.removeEventListener("resize", checkScreenSize);
  }, []);

  // Show conversations sidebar only on chat pages (home page)
  const showConversationsSidebar = pathname === "/";

  const handleMenuClick = () => {
    setSidebarOpen(!sidebarOpen);
  };

  const handleNotificationsClick = () => {
    console.log("Notifications clicked");
  };

  const handleSettingsClick = () => {
    console.log("Settings clicked");
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-teal-50 via-cyan-50 to-sky-50 dark:from-slate-950 dark:via-slate-900 dark:to-slate-800">
      <Header
        apiStatus={apiStatus}
        onMenuClick={handleMenuClick}
        onNotificationsClick={handleNotificationsClick}
        onSettingsClick={handleSettingsClick}
        showMenuButton={isMobile || !sidebarOpen}
        onConversationsClick={
          showConversationsSidebar
            ? () => setConversationsSidebarOpen(!conversationsSidebarOpen)
            : undefined
        }
      />

      <div className="flex h-[calc(100vh-3.5rem)] md:h-[calc(100vh-4rem)]">
        <Sidebar
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          apiStatus={apiStatus}
        />

        <main
          className={cn(
            "flex-1 overflow-auto transition-all duration-300 w-full",
            className
          )}
        >
          <ToastProvider>{children}</ToastProvider>
        </main>

        {/* Conversations Sidebar - Only show on chat page */}
        {showConversationsSidebar && (
          <ConversationsSidebar
            isOpen={conversationsSidebarOpen}
            onClose={() => setConversationsSidebarOpen(false)}
          />
        )}
      </div>
    </div>
  );
}
