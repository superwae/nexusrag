"use client";

import * as React from "react";
import { ToastProvider } from "@/components/ui/toast";
import { ConversationProvider } from "@/contexts/ConversationContext";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <ConversationProvider>{children}</ConversationProvider>
    </ToastProvider>
  );
}

export default Providers;
