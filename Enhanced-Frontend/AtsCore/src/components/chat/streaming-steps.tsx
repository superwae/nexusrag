"use client";

import * as React from "react";
import {
  Loader2,
  Search,
  Database,
  Sparkles,
  FileSearch,
  Brain,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface Source {
  file: string;
  type: string;
  similarity: string;
}

export type StreamingStep =
  | "checking_templates"
  | "processing"
  | "searching"
  | "sources"
  | "generating"
  | "streaming"
  | "complete";

interface StreamingStepsProps {
  currentStep: StreamingStep;
  sources?: Source[];
  className?: string;
}

const stepConfig = {
  checking_templates: {
    icon: FileSearch,
    label: "Checking templates...",
    color: "text-blue-600 dark:text-blue-400",
  },
  processing: {
    icon: Brain,
    label: "Processing...",
    color: "text-blue-600 dark:text-blue-400",
  },
  searching: {
    icon: Search,
    label: "Searching knowledge base...",
    color: "text-indigo-600 dark:text-indigo-400",
  },
  sources: {
    icon: Database,
    label: "Gathering sources...",
    color: "text-green-600 dark:text-green-400",
  },
  generating: {
    icon: Sparkles,
    label: "Generating response...",
    color: "text-amber-600 dark:text-amber-400",
  },
  streaming: {
    icon: Sparkles,
    label: "Streaming...",
    color: "text-cyan-600 dark:text-cyan-400",
  },
  complete: {
    icon: Sparkles,
    label: "Complete",
    color: "text-green-600 dark:text-green-400",
  },
};

export function StreamingSteps({
  currentStep,
  className,
}: StreamingStepsProps) {
  // Don't show if complete or streaming (show content instead)
  if (currentStep === "complete" || currentStep === "streaming") {
    return null;
  }

  const config = stepConfig[currentStep];
  const StepIcon = config.icon;

  return (
    <div
      className={cn(
        "flex items-center gap-2 text-sm",
        className
      )}
    >
      <Loader2 className={cn("h-4 w-4 animate-spin", config.color)} />
      <StepIcon className={cn("h-4 w-4", config.color)} />
      <span className={cn("font-medium", config.color)}>
        {config.label}
      </span>
    </div>
  );
}
