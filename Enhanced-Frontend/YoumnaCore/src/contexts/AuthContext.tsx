"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { apiService } from "@/services/api";
import type { AuthUser, AuthContextType } from "@/types";

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    // Check if user is authenticated on mount
    const initAuth = async () => {
      try {
        const token = apiService.getAccessToken();

        if (token) {
          // Verify token is still valid by fetching user info
          const currentUser = await apiService.getCurrentUser();

          if (currentUser) {
            setUser(currentUser);
            setIsLoading(false);
          } else {
            // Token invalid, clear everything
            apiService.clearTokens();
            setIsLoading(false);

            // Only redirect to login if not already on an auth page
            if (!pathname?.startsWith("/auth")) {
              router.push("/auth/login");
            }
          }
        } else {
          // No token, redirect immediately
          setIsLoading(false);

          const isAuthPage = pathname?.startsWith("/auth");
          const isPublicPage = pathname === "/health";

          if (!isAuthPage && !isPublicPage) {
            router.replace("/auth/login");
          }
        }
      } catch (error) {
        console.error("Auth initialization error:", error);
        apiService.clearTokens();
        setIsLoading(false);

        if (!pathname?.startsWith("/auth")) {
          router.replace("/auth/login");
        }
      }
    };

    initAuth();
  }, [router, pathname]);

  // Show loading screen while checking authentication
  // This prevents flash of unauthenticated content
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-900">
        <div className="text-center">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-600 mb-4 animate-pulse">
            <svg
              className="w-8 h-8 text-white"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
          </div>
          <p className="text-lg font-semibold text-slate-700 dark:text-slate-300">
            Loading...
          </p>
        </div>
      </div>
    );
  }

  const login = async (
    username: string,
    password: string
  ): Promise<{ success: boolean; error?: string }> => {
    try {
      const result = await apiService.login(username, password);

      if (result.success && result.user) {
        setUser(result.user);
        return { success: true };
      } else {
        return { success: false, error: result.error || "Login failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Login failed",
      };
    }
  };

  const register = async (
    invitationToken: string,
    username: string,
    password: string
  ): Promise<{ success: boolean; error?: string }> => {
    try {
      const result = await apiService.register(
        invitationToken,
        username,
        password
      );

      if (result.success && result.user) {
        setUser(result.user);
        return { success: true };
      } else {
        return { success: false, error: result.error || "Registration failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Registration failed",
      };
    }
  };

  const logout = () => {
    apiService.logout();
    setUser(null);
    router.push("/auth/login");
  };

  const refreshAccessToken = async (): Promise<boolean> => {
    try {
      const success = await apiService.refreshAccessToken();

      if (!success) {
        // Refresh failed, log user out
        logout();
        return false;
      }

      return true;
    } catch (error) {
      console.error("Token refresh error:", error);
      logout();
      return false;
    }
  };

  const value: AuthContextType = {
    user,
    isAuthenticated: !!user,
    isLoading,
    login,
    register,
    logout,
    refreshAccessToken,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);

  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }

  return context;
}

// Hook to check if user has specific role
export function useRole(requiredRole: "admin" | "user"): boolean {
  const { user } = useAuth();

  if (!user) return false;

  // Admin has access to everything
  if (user.role === "admin") return true;

  // Otherwise, check exact role match
  return user.role === requiredRole;
}

// Hook to check if user is admin
export function useIsAdmin(): boolean {
  const { user } = useAuth();
  return user?.role === "admin" || false;
}
