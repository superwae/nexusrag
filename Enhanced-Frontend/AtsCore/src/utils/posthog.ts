// PostHog utility functions for tracking custom events

// Application identifier to separate events from other applications using the same API key
const APP_NAME = process.env.NEXT_PUBLIC_POSTHOG_APP_NAME || "lynxai-frontend";

/**
 * Track API request events to PostHog
 * This is called from the API service to track API calls
 */
export function trackApiRequest(
  endpoint: string,
  method: string,
  status: "success" | "error",
  duration?: number,
  errorMessage?: string
) {
  if (typeof window !== "undefined") {
    try {
      // Dynamically import posthog to avoid SSR issues
      import("posthog-js").then((posthogModule) => {
        const posthog = posthogModule.default;
        // Check if PostHog is loaded and initialized
        if (posthog && posthog.__loaded) {
          posthog.capture("api_request", {
            endpoint,
            method,
            status,
            duration,
            error_message: errorMessage,
            app_name: APP_NAME, // Add app identifier to filter events
          });
        }
      }).catch(() => {
        // Silently fail if PostHog is not available
      });
    } catch (error) {
      // Silently fail if PostHog is not available
    }
  }
}

/**
 * Track custom events to PostHog
 */
export function trackEvent(eventName: string, properties?: Record<string, any>) {
  if (typeof window !== "undefined") {
    try {
      import("posthog-js").then((posthogModule) => {
        const posthog = posthogModule.default;
        if (posthog && posthog.__loaded) {
          posthog.capture(eventName, {
            ...properties,
            app_name: APP_NAME, // Add app identifier to all custom events
          });
        }
      }).catch(() => {
        // Silently fail if PostHog is not available
      });
    } catch (error) {
      // Silently fail if PostHog is not available
    }
  }
}

/**
 * Identify a user in PostHog
 */
export function identifyUser(userId: string, properties?: Record<string, any>) {
  if (typeof window !== "undefined") {
    try {
      import("posthog-js").then((posthogModule) => {
        const posthog = posthogModule.default;
        if (posthog && posthog.__loaded) {
          posthog.identify(userId, {
            ...properties,
            app_name: APP_NAME, // Add app identifier to user properties
          });
        }
      }).catch(() => {
        // Silently fail if PostHog is not available
      });
    } catch (error) {
      // Silently fail if PostHog is not available
    }
  }
}

/**
 * Reset user identification (on logout)
 */
export function resetUser() {
  if (typeof window !== "undefined") {
    try {
      import("posthog-js").then((posthogModule) => {
        const posthog = posthogModule.default;
        if (posthog && posthog.__loaded) {
          posthog.reset();
        }
      }).catch(() => {
        // Silently fail if PostHog is not available
      });
    } catch (error) {
      // Silently fail if PostHog is not available
    }
  }
}

