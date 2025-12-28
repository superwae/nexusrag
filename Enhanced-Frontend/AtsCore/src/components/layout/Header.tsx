"use client";

import * as React from "react";
import { useState, useRef, useEffect } from "react";
import Image from "next/image";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  Bell,
  Settings,
  Menu,
  LogOut,
  User as UserIcon,
  Shield,
  MessageSquare,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ApiStatus } from "@/types";
import { useAuth, useIsAdmin } from "@/contexts/AuthContext";
import { useRouter } from "next/navigation";

interface HeaderProps {
  apiStatus?: ApiStatus;
  onMenuClick?: () => void;
  onNotificationsClick?: () => void;
  onSettingsClick?: () => void;
  onConversationsClick?: () => void;
  showMenuButton?: boolean; // Add this prop to control menu button visibility
}

export function Header({
  apiStatus = "connecting",
  onMenuClick,
  onNotificationsClick,
  onSettingsClick,
  onConversationsClick,
  showMenuButton = true,
}: HeaderProps) {
  const [notificationCount, setNotificationCount] = useState(3);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const { user, logout } = useAuth();
  const isAdmin = useIsAdmin();
  const router = useRouter();
  const menuRef = useRef<HTMLDivElement>(null);

  // Close menu when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setShowUserMenu(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleLogout = () => {
    logout();
    setShowUserMenu(false);
  };

  const handleProfileClick = () => {
    router.push("/settings");
    setShowUserMenu(false);
  };

  // Get user initials for avatar
  const getUserInitials = () => {
    if (!user) return "U";
    const username = user.username || user.email;
    return username.substring(0, 2).toUpperCase();
  };

  return (
    <header className="sticky top-0 z-50 w-full border-b border-cyan-200/60 dark:border-slate-700/60 bg-white/80 dark:bg-slate-900/80 backdrop-blur-lg">
      <div className="flex h-14 md:h-16 items-center justify-between px-3 md:px-4 max-w-full">
        {/* Left Section */}
        <div className="flex items-center space-x-4">
          {showMenuButton && onMenuClick && (
            <Button
              variant="ghost"
              size="icon"
              onClick={onMenuClick}
              title="Toggle Sidebar"
            >
              <Menu className="h-5 w-5" />
            </Button>
          )}

          <div className="flex items-center space-x-2 md:space-x-3">
            <div className="flex items-center justify-center w-12 h-12 md:w-14 md:h-14 relative">
              <Image
                src="/logo.svg"
                alt="LynxAI Logo"
                fill
                className="object-contain rounded-md"
                priority
              />
            </div>
            <div>
              <h1 className="text-base md:text-lg font-semibold text-slate-900 dark:text-white">
                LynxAI
              </h1>
            </div>
          </div>
        </div>

        {/* Center Section - Status */}
        <div className="hidden md:flex items-center space-x-2">
          <div
            className={cn(
              "w-2 h-2 rounded-full transition-all duration-300",
              apiStatus === "online"
                ? "bg-green-500"
                : apiStatus === "connecting"
                ? "bg-yellow-500 animate-pulse-soft"
                : "bg-red-500 animate-pulse-soft"
            )}
          />
          <span className="text-sm text-muted-foreground">
            {apiStatus === "online"
              ? "AI Active"
              : apiStatus === "connecting"
              ? "Connecting"
              : "Offline"}
          </span>
        </div>

        {/* Right Section */}
        <div className="flex items-center space-x-0.5 md:space-x-1">
          {/* Conversations Toggle - Only show if handler is provided */}
          {onConversationsClick && (
            <Button
              variant="ghost"
              size="icon"
              className="h-9 w-9 md:h-10 md:w-10"
              onClick={onConversationsClick}
              title="Toggle Conversations"
            >
              <MessageSquare className="h-4 w-4 md:h-5 md:w-5" />
            </Button>
          )}

          {/* User Avatar with Dropdown */}
          <div className="relative" ref={menuRef}>
            <Button
              variant="ghost"
              className="relative h-7 w-7 md:h-8 md:w-8 rounded-full p-0 ml-1 md:ml-2"
              onClick={() => setShowUserMenu(!showUserMenu)}
            >
              <Avatar className="h-7 w-7 md:h-8 md:w-8">
                <AvatarFallback className="bg-primary text-white text-xs md:text-sm">
                  {getUserInitials()}
                </AvatarFallback>
              </Avatar>
            </Button>

            {/* Dropdown Menu */}
            {showUserMenu && (
              <div className="absolute right-0 mt-2 w-64 bg-white dark:bg-slate-800 rounded-xl shadow-xl border border-slate-200 dark:border-slate-700 py-2 z-50">
                {/* User Info Section */}
                <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-700">
                  <div className="flex items-center space-x-3">
                    <Avatar className="h-10 w-10">
                      <AvatarFallback className="bg-primary text-white">
                        {getUserInitials()}
                      </AvatarFallback>
                    </Avatar>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-slate-900 dark:text-white truncate">
                        {user?.username || "User"}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                        {user?.email}
                      </p>
                    </div>
                  </div>
                  {isAdmin && (
                    <div className="mt-2">
                      <span className="inline-flex items-center px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200">
                        <Shield className="h-3 w-3 mr-1" />
                        Admin
                      </span>
                    </div>
                  )}
                </div>

                {/* Menu Items */}
                <div className="py-1">
                  <button
                    onClick={handleProfileClick}
                    className="w-full flex items-center px-4 py-2 text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors"
                  >
                    <UserIcon className="h-4 w-4 mr-3" />
                    Profile & Settings
                  </button>
                </div>

                {/* Logout */}
                <div className="border-t border-slate-200 dark:border-slate-700 pt-1">
                  <button
                    onClick={handleLogout}
                    className="w-full flex items-center px-4 py-2 text-sm text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
                  >
                    <LogOut className="h-4 w-4 mr-3" />
                    Sign Out
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
