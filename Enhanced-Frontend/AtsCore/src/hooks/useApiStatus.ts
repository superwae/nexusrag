"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { apiService } from "@/services/api";
import { ApiStatus } from "@/types";

interface UseApiStatusOptions {
  checkInterval?: number; // in milliseconds (only used if pollingEnabled is true)
  maxRetryInterval?: number; // max backoff interval in milliseconds
  enabled?: boolean;
  pollingEnabled?: boolean; // If false, only check on page load, visibility change, and network events
}

interface UseApiStatusReturn {
  status: ApiStatus;
  lastChecked: Date | null;
  error: string | null;
  checkNow: () => Promise<void>;
}

export function useApiStatus(
  options: UseApiStatusOptions = {}
): UseApiStatusReturn {
  const {
    checkInterval = 300000, // 5 minutes default (only used if polling enabled)
    maxRetryInterval = 600000, // 10 minutes max
    enabled = true,
    pollingEnabled = false, // Default to no continuous polling to save API requests
  } = options;

  const [status, setStatus] = useState<ApiStatus>("connecting");
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [currentInterval, setCurrentInterval] = useState(checkInterval);

  const timeoutRef = useRef<NodeJS.Timeout | null>(null);
  const isCheckingRef = useRef(false);

  const checkHealth = useCallback(async () => {
    // Prevent concurrent checks
    if (isCheckingRef.current) {
      return;
    }

    isCheckingRef.current = true;

    try {
      const response = await Promise.race([
        apiService.healthCheck(),
        new Promise<never>((_, reject) =>
          setTimeout(() => reject(new Error("Health check timeout")), 5000)
        ),
      ]);

      if (response.status === "healthy" || response.status === "ok") {
        setStatus("online");
        setError(null);
        // Reset interval to normal on successful connection
        setCurrentInterval(checkInterval);
      } else {
        setStatus("offline");
        setError("API returned unhealthy status");
      }

      setLastChecked(new Date());
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : "Unknown error";
      setStatus("offline");
      setError(errorMessage);
      setLastChecked(new Date());

      // Exponential backoff on failure
      setCurrentInterval((prev) => Math.min(prev * 1.5, maxRetryInterval));
    } finally {
      isCheckingRef.current = false;
    }
  }, [checkInterval, maxRetryInterval]);

  // Manual check function
  const checkNow = useCallback(async () => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }
    await checkHealth();
  }, [checkHealth]);

  // Initial check on mount and setup polling (if enabled)
  useEffect(() => {
    if (!enabled) {
      return;
    }

    // Always do initial check on page load
    checkHealth();

    // Only setup continuous polling if explicitly enabled
    if (pollingEnabled) {
      const scheduleNextCheck = () => {
        timeoutRef.current = setTimeout(() => {
          checkHealth().then(() => {
            scheduleNextCheck();
          });
        }, currentInterval);
      };

      scheduleNextCheck();
    }

    // Cleanup
    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, [enabled, pollingEnabled, checkHealth, currentInterval]);

  // Listen to online/offline events
  useEffect(() => {
    if (!enabled) {
      return;
    }

    const handleOnline = () => {
      setStatus("connecting");
      checkHealth();
    };

    const handleOffline = () => {
      setStatus("offline");
      setError("Network connection lost");
    };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [enabled, checkHealth]);

  // Listen to visibility change - check when tab becomes visible
  useEffect(() => {
    if (!enabled) {
      return;
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        checkHealth();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [enabled, checkHealth]);

  return {
    status,
    lastChecked,
    error,
    checkNow,
  };
}
