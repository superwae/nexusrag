"use client";

import { Suspense, useEffect, useRef } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import posthog from "posthog-js";

// Application identifier to separate events from other applications using the same API key
const APP_NAME = process.env.NEXT_PUBLIC_POSTHOG_APP_NAME || "lynxai-frontend";

function PostHogPageView() {
  const pathname = usePathname();
  const searchParams = useSearchParams();

  // Track pageviews on route changes
  useEffect(() => {
    if (pathname && typeof window !== "undefined") {
      // Small delay to ensure PostHog is ready
      const timer = setTimeout(() => {
        if (posthog.__loaded) {
          let url = window.origin + pathname;
          if (searchParams && searchParams.toString()) {
            url = url + `?${searchParams.toString()}`;
          }
          posthog.capture("$pageview", {
            $current_url: url,
            app_name: APP_NAME, // Explicitly add app name to pageview events
          });
        }
      }, 100);

      return () => clearTimeout(timer);
    }
  }, [pathname, searchParams]);

  return null;
}

export function PostHogProvider({ children }: { children: React.ReactNode }) {
  const initialized = useRef(false);

  useEffect(() => {
    // Initialize PostHog only on client-side
    if (typeof window !== "undefined" && !initialized.current) {
      const apiKey = process.env.NEXT_PUBLIC_POSTHOG_API_KEY || 'phc_4JYcH4MjGkswAUXbMbmqRYy5hZm0IqrteRt71g8U0JY';
      const host = process.env.NEXT_PUBLIC_POSTHOG_HOST || 'https://app.posthog.com';
      // Note: If env vars are not set, it uses the hardcoded fallbacks above

      // Only initialize once
      if (!posthog.__loaded) {
        posthog.init(apiKey, {
          api_host: host,
          // Enable automatic pageview tracking
          loaded: (posthog: any) => {
            // Set global properties that will be included in all events
            // This helps separate events from different applications using the same API key
            posthog.register({
              app_name: APP_NAME,
              app_version: process.env.NEXT_PUBLIC_APP_VERSION || "1.0.0",
            });

            if (process.env.NODE_ENV === "development") {
              console.log("PostHog initialized for app:", APP_NAME);
            }
          },
          // Capture pageviews automatically
          capture_pageview: true,
          // Capture pageleaves automatically
          capture_pageleave: true,
          // Enable session recording (optional - you can disable this if needed)
          session_recording: {
            maskAllInputs: true, // Mask sensitive input fields
            maskTextSelector: '[data-sensitive]', // Mask elements with data-sensitive attribute
          },
        });
        initialized.current = true;
      }
    }
  }, []);

  return (
    <>
      <Suspense fallback={null}>
        <PostHogPageView />
      </Suspense>
      {children}
    </>
  );
}
