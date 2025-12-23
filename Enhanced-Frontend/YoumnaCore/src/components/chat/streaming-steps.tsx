"use client";

import * as React from "react";
import { Badge } from "@/components/ui/badge";
import {
  Loader2,
  Search,
  Database,
  FileText,
  CheckCircle2,
  Clock,
  Sparkles,
  FileSearch,
  Brain,
  ChevronDown,
  ChevronRight,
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
    label: "Checking for template requests",
    color: "text-blue-600 dark:text-blue-400",
    bgColor: "bg-blue-50 dark:bg-blue-950/20",
    borderColor: "border-blue-200 dark:border-blue-800",
  },
  processing: {
    icon: Brain,
    label: "Processing with intelligent reasoning",
    color: "text-blue-600 dark:text-blue-400",
    bgColor: "bg-blue-50 dark:bg-blue-950/20",
    borderColor: "border-blue-200 dark:border-blue-800",
  },
  searching: {
    icon: Search,
    label: "Searching knowledge base",
    color: "text-indigo-600 dark:text-indigo-400",
    bgColor: "bg-indigo-50 dark:bg-indigo-950/20",
    borderColor: "border-indigo-200 dark:border-indigo-800",
  },
  sources: {
    icon: Database,
    label: "Gathering information from sources",
    color: "text-green-600 dark:text-green-400",
    bgColor: "bg-green-50 dark:bg-green-950/20",
    borderColor: "border-green-200 dark:border-green-800",
  },
  generating: {
    icon: Sparkles,
    label: "Generating response",
    color: "text-amber-600 dark:text-amber-400",
    bgColor: "bg-amber-50 dark:bg-amber-950/20",
    borderColor: "border-amber-200 dark:border-amber-800",
  },
  streaming: {
    icon: FileText,
    label: "Streaming answer",
    color: "text-cyan-600 dark:text-cyan-400",
    bgColor: "bg-cyan-50 dark:bg-cyan-950/20",
    borderColor: "border-cyan-200 dark:border-cyan-800",
  },
  complete: {
    icon: CheckCircle2,
    label: "Complete",
    color: "text-green-600 dark:text-green-400",
    bgColor: "bg-green-50 dark:bg-green-950/20",
    borderColor: "border-green-200 dark:border-green-800",
  },
};

// Define which steps to show in the timeline
// Note: "complete" is excluded as it means streaming is done
const stepOrder: StreamingStep[] = [
  "checking_templates",
  "processing",
  "searching",
  "sources",
  "generating",
  "streaming",
];

export function StreamingSteps({
  currentStep,
  sources,
  className,
}: StreamingStepsProps) {
  const [isExpanded, setIsExpanded] = React.useState(true);
  const [completedSteps, setCompletedSteps] = React.useState<Set<StreamingStep>>(
    new Set()
  );
  const [visitedSteps, setVisitedSteps] = React.useState<StreamingStep[]>([]);

  // Track visited steps (only steps that actually occurred)
  React.useEffect(() => {
    if (currentStep !== "complete" && currentStep !== "streaming") {
      setVisitedSteps((prev) => {
        // Only add if not already in the list
        if (!prev.includes(currentStep)) {
          return [...prev, currentStep];
        }
        return prev;
      });
    }
  }, [currentStep]);

  // Mark previous visited steps as completed
  React.useEffect(() => {
    setCompletedSteps((prev) => {
      const newCompleted = new Set(prev);
      const currentVisitedIndex = visitedSteps.indexOf(currentStep);

      if (currentVisitedIndex > 0) {
        // Mark all previous steps as completed
        visitedSteps.slice(0, currentVisitedIndex).forEach((step) => {
          newCompleted.add(step);
        });
      }

      return newCompleted;
    });
  }, [currentStep, visitedSteps]);

  // Don't show if complete or streaming (show content instead)
  if (currentStep === "complete" || currentStep === "streaming") {
    return null;
  }

  const config = stepConfig[currentStep];
  const StepIcon = config.icon;

  return (
    <div
      className={cn(
        "mb-3 rounded-lg border transition-all duration-300",
        config.bgColor,
        config.borderColor,
        className
      )}
    >
      {/* Current Step Header - Always Visible */}
      <div
        className="flex items-center gap-3 p-3 cursor-pointer"
        onClick={() => setIsExpanded(!isExpanded)}
      >
        {/* Animated Icon */}
        <div className="flex-shrink-0">
          <StepIcon
            className={cn("h-5 w-5 animate-pulse", config.color)}
          />
        </div>

        {/* Step Label */}
        <div className="flex-1 min-w-0">
          <p className={cn("text-sm font-medium", config.color)}>
            {config.label}
          </p>
        </div>

        {/* Expand/Collapse Icon */}
        <div className="flex-shrink-0">
          {isExpanded ? (
            <ChevronDown className="h-4 w-4 text-slate-500" />
          ) : (
            <ChevronRight className="h-4 w-4 text-slate-500" />
          )}
        </div>

        {/* Spinner */}
        <div className="flex-shrink-0">
          <Loader2 className={cn("h-4 w-4 animate-spin", config.color)} />
        </div>
      </div>

      {/* Expanded Timeline View */}
      {isExpanded && (
        <div className="px-3 pb-3 space-y-2 animate-in slide-in-from-top-2">
          <div className="pl-2 space-y-1.5">
            {visitedSteps.map((step, index) => {
              const stepCfg = stepConfig[step];
              const StepIconItem = stepCfg.icon;
              const isCompleted = completedSteps.has(step);
              const isCurrent = step === currentStep;

              return (
                <div
                  key={step}
                  className={cn(
                    "flex items-center gap-2.5 text-xs transition-all duration-200",
                    isCompleted && "opacity-60"
                  )}
                >
                  {/* Checkpoint */}
                  <div className="flex-shrink-0 relative">
                    {isCompleted ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-green-600 dark:text-green-400" />
                    ) : isCurrent ? (
                      <div className="h-3.5 w-3.5">
                        <div className="absolute inset-0 rounded-full bg-blue-500 animate-ping opacity-75" />
                        <div className="relative h-3.5 w-3.5 rounded-full bg-blue-500" />
                      </div>
                    ) : (
                      <Clock className="h-3.5 w-3.5 text-slate-400" />
                    )}
                  </div>

                  {/* Step Icon */}
                  <StepIconItem
                    className={cn(
                      "h-3.5 w-3.5",
                      isCompleted
                        ? "text-slate-400 dark:text-slate-600"
                        : isCurrent
                        ? stepCfg.color
                        : "text-slate-300 dark:text-slate-700"
                    )}
                  />

                  {/* Step Label */}
                  <span
                    className={cn(
                      "font-medium",
                      isCompleted
                        ? "text-slate-600 dark:text-slate-400 line-through"
                        : isCurrent
                        ? stepCfg.color
                        : "text-slate-400 dark:text-slate-600"
                    )}
                  >
                    {stepCfg.label}
                  </span>
                </div>
              );
            })}
          </div>

          {/* Sources Preview */}
          {currentStep === "sources" && sources && sources.length > 0 && (
            <div className="mt-3 pt-3 border-t border-slate-200 dark:border-slate-700">
              <p className="text-xs font-semibold text-slate-600 dark:text-slate-400 mb-2">
                Found {sources.length} relevant {sources.length === 1 ? "source" : "sources"}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {sources.slice(0, 3).map((source, index) => (
                  <Badge
                    key={index}
                    variant="secondary"
                    className="text-[10px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700"
                  >
                    <FileText className="h-2.5 w-2.5 mr-1" />
                    {source.file.length > 30
                      ? source.file.substring(0, 30) + "..."
                      : source.file}
                  </Badge>
                ))}
                {sources.length > 3 && (
                  <Badge
                    variant="secondary"
                    className="text-[10px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700"
                  >
                    +{sources.length - 3} more
                  </Badge>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
