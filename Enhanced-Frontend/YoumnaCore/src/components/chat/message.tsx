"use client";

import * as React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ProcessingIndicator } from "./processing-indicator";
import { StreamingSteps, StreamingStep } from "./streaming-steps";
import {
  Copy,
  ThumbsUp,
  ThumbsDown,
  RotateCcw,
  MoreHorizontal,
  Bot,
  User,
  Clock,
  Check,
  CheckCheck,
  ChevronDown,
  ChevronUp,
  FileDown,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiService } from "@/services/api";

interface Source {
  file: string;
  type: string;
  similarity: string;
}

interface Message {
  id: string;
  content: string;
  role: "user" | "assistant";
  timestamp: Date | string;
  isTyping?: boolean;
  isStreaming?: boolean;
  isHtml?: boolean;
  streamingStatus?:
    | "checking_templates"
    | "processing"
    | "searching"
    | "sources"
    | "generating"
    | "streaming"
    | "complete";
  status?: "sending" | "sent" | "delivered" | "error";
  threadId?: string;
  parentId?: string;
  toolsUsed?: string[];
  processingSteps?: {
    step: string;
    status: "pending" | "processing" | "completed" | "error";
    timestamp: Date | string;
  }[];
  metadata?: {
    sources?: Source[];
    confidence?: number;
    tokens?: number;
    searchQuery?: string;
    documentsRetrieved?: number;
    isTemplate?: boolean;
    templateName?: string;
  };
}

interface MessageProps {
  message: Message;
  onCopy?: (content: string) => void;
  onLike?: (messageId: string) => void;
  onDislike?: (messageId: string) => void;
  onRegenerate?: (messageId: string) => void;
  onShowSources?: (sources: Source[]) => void;
}

// ShadowTemplate.tsx  (or paste at top of your existing file)

declare global {
  interface Window {
    DOMPurify?: any;
  }
}

export function ShadowTemplate({
  html,
  sanitize = false,
  className = "",
}: {
  html: string;
  sanitize?: boolean;
  className?: string;
}) {
  const hostRef = React.useRef<HTMLDivElement | null>(null);
  const shadowRef = React.useRef<ShadowRoot | null>(null);

  React.useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    // create shadow root once
    if (!shadowRef.current) {
      shadowRef.current = host.attachShadow({ mode: "open" });
    }
    const shadow = shadowRef.current;

    // parse HTML
    const parser = new DOMParser();
    const doc = parser.parseFromString(html, "text/html");

    // collect <style> elements' contents
    const styles = Array.from(doc.querySelectorAll("style"))
      .map((s) => s.innerHTML)
      .join("\n");

    // grab body innerHTML or full html fallback
    let bodyHtml = doc.body && doc.body.innerHTML ? doc.body.innerHTML : html;

    // optional sanitization
    if (sanitize) {
      if (window.DOMPurify) {
        bodyHtml = window.DOMPurify.sanitize(bodyHtml, {
          ADD_TAGS: ["style"],
          WHOLE_DOCUMENT: false,
        });
      } else {
        // no DOMPurify available — you can import and set window.DOMPurify beforehand
        console.warn(
          "ShadowTemplate: sanitize requested but DOMPurify not found on window.DOMPurify"
        );
      }
    }

    // Compose shadow root content
    // :host { all: initial } resets inherited CSS inside the shadow
    // we still allow block-level layout via display:block
    const composed = `
      <style>
        :host { all: initial; display: block; box-sizing: border-box; }
        /* Ensure images and code blocks behave */
        img { max-width: 100%; height: auto; }
        pre, code { white-space: pre-wrap; }
        ${styles}
      </style>
      <div class="${className || "sop-template"}">
        ${bodyHtml}
      </div>
    `;

    // Replace shadow contents
    shadow.innerHTML = composed;

    return () => {
      // cleanup on unmount
      try {
        shadow.innerHTML = "";
      } catch {
        /* ignore */
      }
    };
  }, [html, sanitize, className]);

  // host element used to attach shadow root
  return <div ref={hostRef} />;
}

export default ShadowTemplate;

export function MessageComponent({
  message,
  onCopy,
  onLike,
  onDislike,
  onRegenerate,
  onShowSources,
}: MessageProps) {
  const [isCopied, setIsCopied] = React.useState(false);
  const [isSourcesExpanded, setIsSourcesExpanded] = React.useState(false);
  const [isDownloadingPdf, setIsDownloadingPdf] = React.useState(false);

  // Debug: Log message props when isHtml is true
  React.useEffect(() => {
    if (message.isHtml) {
      console.log("📝 MessageComponent received HTML message:", {
        id: message.id,
        isHtml: message.isHtml,
        content_preview: message.content.substring(0, 100),
      });
    }
  }, [message.id, message.isHtml, message.content]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content);
      setIsCopied(true);
      onCopy?.(message.content);
      setTimeout(() => setIsCopied(false), 2000);
    } catch (err) {
      console.error("Failed to copy:", err);
    }
  };

  const handleDownloadPdf = async () => {
    // TEST MODE: Use test data if metadata is missing
    const templateName = message.metadata?.templateName || "Document";
    const htmlContent = message.content;

    setIsDownloadingPdf(true);
    try {
      const blob = await apiService.convertToPdf(htmlContent, templateName);

      // Create download link
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${templateName}.pdf`;
      document.body.appendChild(a);
      a.click();

      // Cleanup
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error("Failed to download PDF:", err);
      alert("Failed to generate PDF. Please try again.");
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const getStatusIcon = (status?: Message["status"]) => {
    switch (status) {
      case "sending":
        return <Clock className="h-3 w-3 text-muted-foreground" />;
      case "sent":
        return <Check className="h-3 w-3 text-muted-foreground" />;
      case "delivered":
        return <CheckCheck className="h-3 w-3 text-green-500" />;
      case "error":
        return <div className="h-3 w-3 rounded-full bg-red-500" />;
      default:
        return null;
    }
  };

  const getConfidenceColor = (confidence?: number) => {
    if (!confidence) return "default";
    if (confidence >= 0.8) return "default";
    if (confidence >= 0.6) return "secondary";
    return "destructive";
  };

  const formatTimestamp = (timestamp: Date | string) => {
    // Handle undefined or null
    if (!timestamp) {
      return new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      });
    }

    // If it's already a valid Date object, use it
    if (timestamp instanceof Date && !isNaN(timestamp.getTime())) {
      return timestamp.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      });
    }

    // If it's a string, try to parse it
    if (typeof timestamp === "string") {
      const date = new Date(timestamp);
      if (!isNaN(date.getTime())) {
        return date.toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        });
      }
    }

    // Fallback - show current time
    console.error("MessageComponent: Could not parse timestamp:", timestamp);
    return new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  return (
    <div
      className={cn(
        "group flex items-start space-x-2 md:space-x-3 px-2 md:px-4 py-2.5 md:py-3 hover:bg-accent/50 transition-colors duration-150",
        message.role === "assistant" ? "bg-muted/30" : ""
      )}
    >
      {/* Avatar */}
      <div className="flex-shrink-0">
        {message.role === "assistant" ? (
          <div className="w-7 h-7 md:w-8 md:h-8 rounded bg-primary flex items-center justify-center">
            <Bot className="h-4 w-4 md:h-5 md:w-5 text-white" />
          </div>
        ) : (
          <Avatar className="w-7 h-7 md:w-8 md:h-8">
            <AvatarImage src="/avatars/user.jpg" alt="User" />
            <AvatarFallback className="bg-primary text-white text-xs md:text-sm">
              <User className="h-3.5 w-3.5 md:h-4 md:w-4" />
            </AvatarFallback>
          </Avatar>
        )}
      </div>

      {/* Message Content */}
      <div className="flex-1 min-w-0 space-y-1.5 md:space-y-2">
        {/* Header */}
        <div className="flex items-center space-x-1.5 md:space-x-2 flex-wrap">
          <span className="font-semibold text-xs md:text-sm text-slate-900 dark:text-slate-100">
            {message.role === "assistant" ? "LynxAI" : "You"}
          </span>
          <span className="text-[10px] md:text-xs text-slate-500 dark:text-slate-400">
            {formatTimestamp(message.timestamp)}
          </span>
          {message.metadata?.confidence && (
            <Badge
              variant={getConfidenceColor(message.metadata.confidence)}
              className="text-[10px] md:text-xs font-medium"
            >
              {Math.round(message.metadata.confidence * 100)}%
            </Badge>
          )}
          {getStatusIcon(message.status)}
        </div>

        {/* Enhanced Streaming Status Indicator */}
        {message.isStreaming && message.streamingStatus && (
          <StreamingSteps
            currentStep={message.streamingStatus as StreamingStep}
            sources={message.metadata?.sources}
          />
        )}

        {/* Message Text - Always show if content exists or streaming */}
        {(message.content.length > 0 ||
          message.streamingStatus === "streaming" ||
          message.streamingStatus === "complete" ||
          !message.isStreaming) && (
          <div className="prose prose-sm max-w-none dark:prose-invert prose-headings:font-semibold prose-h1:text-xl prose-h2:text-lg prose-h3:text-base prose-h4:text-sm prose-p:text-sm prose-p:leading-relaxed prose-li:text-sm prose-strong:font-semibold prose-code:text-xs prose-code:bg-slate-100 dark:prose-code:bg-slate-800 prose-code:px-1 prose-code:py-0.5 prose-code:rounded prose-pre:bg-slate-100 dark:prose-pre:bg-slate-800 prose-pre:p-3 prose-pre:rounded-lg">
            {message.isTyping ? (
              <div className="flex items-center space-x-2 text-muted-foreground">
                <div className="flex space-x-1">
                  <div className="w-1.5 h-1.5 md:w-2 md:h-2 bg-primary rounded-full animate-bounce" />
                  <div
                    className="w-1.5 h-1.5 md:w-2 md:h-2 bg-primary rounded-full animate-bounce"
                    style={{ animationDelay: "0.1s" }}
                  />
                  <div
                    className="w-1.5 h-1.5 md:w-2 md:h-2 bg-primary rounded-full animate-bounce"
                    style={{ animationDelay: "0.2s" }}
                  />
                </div>
                <span className="text-xs md:text-sm">
                  LynxAI is thinking...
                </span>
              </div>
            ) : (
              <div className="text-foreground leading-relaxed">
                {message.isHtml ? (
                  // Render HTML safely inside Shadow DOM so styles won't leak
                  <ShadowTemplate html={message.content} sanitize={false} />
                ) : (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      // Customize how markdown elements are rendered
                      h1: ({ node, ...props }) => (
                        <h1
                          className="text-xl font-semibold mb-3 mt-4"
                          {...props}
                        />
                      ),
                      h2: ({ node, ...props }) => (
                        <h2
                          className="text-lg font-semibold mb-2 mt-3"
                          {...props}
                        />
                      ),
                      h3: ({ node, ...props }) => (
                        <h3
                          className="text-base font-semibold mb-2 mt-3"
                          {...props}
                        />
                      ),
                      h4: ({ node, ...props }) => (
                        <h4
                          className="text-sm font-semibold mb-2 mt-2"
                          {...props}
                        />
                      ),
                      p: ({ node, ...props }) => (
                        <p
                          className="mb-3 text-sm leading-relaxed"
                          {...props}
                        />
                      ),
                      ul: ({ node, ...props }) => (
                        <ul
                          className="list-disc mb-3 space-y-1 pl-6"
                          {...props}
                        />
                      ),
                      ol: ({ node, ...props }) => (
                        <ol
                          className="list-decimal mb-3 space-y-1 pl-6"
                          {...props}
                        />
                      ),
                      li: ({ node, ...props }) => (
                        <li className="text-sm" {...props} />
                      ),
                      strong: ({ node, ...props }) => (
                        <strong
                          className="font-semibold text-slate-900 dark:text-slate-100"
                          {...props}
                        />
                      ),
                      code: ({ node, inline, ...props }: any) =>
                        inline ? (
                          <code
                            className="bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded text-xs font-mono"
                            {...props}
                          />
                        ) : (
                          <code
                            className="block bg-slate-100 dark:bg-slate-800 p-3 rounded-lg text-xs font-mono overflow-x-auto"
                            {...props}
                          />
                        ),
                      pre: ({ node, ...props }) => (
                        <pre
                          className="bg-slate-100 dark:bg-slate-800 p-3 rounded-lg overflow-x-auto mb-3"
                          {...props}
                        />
                      ),
                      blockquote: ({ node, ...props }) => (
                        <blockquote
                          className="border-l-4 border-slate-400 pl-4 italic text-slate-600 dark:text-slate-400 mb-3"
                          {...props}
                        />
                      ),
                      a: ({ node, ...props }) => (
                        <a
                          className="text-slate-900 dark:text-slate-100 underline underline-offset-2 hover:opacity-80"
                          target="_blank"
                          rel="noopener noreferrer"
                          {...props}
                        />
                      ),
                      table: ({ node, ...props }) => (
                        <div className="overflow-x-auto my-4 rounded-lg border border-slate-200 dark:border-slate-700 shadow-sm bg-white dark:bg-slate-900">
                          <table
                            className="w-full border-collapse text-sm min-w-full"
                            {...props}
                          />
                        </div>
                      ),
                      thead: ({ node, ...props }) => (
                        <thead
                          className="bg-slate-50 dark:bg-slate-800/50 border-b-2 border-slate-200 dark:border-slate-700"
                          {...props}
                        />
                      ),
                      tbody: ({ node, ...props }) => (
                        <tbody
                          className="bg-white dark:bg-slate-900 divide-y divide-slate-100 dark:divide-slate-800"
                          {...props}
                        />
                      ),
                      tr: ({ node, ...props }) => (
                        <tr
                          className="border-b border-slate-100 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors [&:nth-child(even)]:bg-slate-50/50 dark:[&:nth-child(even)]:bg-slate-800/20"
                          {...props}
                        />
                      ),
                      th: ({ node, ...props }) => (
                        <th
                          className="px-4 py-3 text-left font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap"
                          {...props}
                        />
                      ),
                      td: ({ node, ...props }) => (
                        <td
                          className="px-4 py-3 text-slate-700 dark:text-slate-300 whitespace-normal"
                          {...props}
                        />
                      ),
                    }}
                  >
                    {message.content}
                  </ReactMarkdown>
                )}
                {message.isStreaming &&
                  message.streamingStatus === "streaming" && (
                    <span className="inline-block w-1 h-5 bg-blue-500 ml-0.5 animate-pulse" />
                  )}
              </div>
            )}
          </div>
        )}

        {/* Processing Steps */}
        {message.processingSteps && message.processingSteps.length > 0 && (
          <ProcessingIndicator
            steps={message.processingSteps}
            toolsUsed={message.toolsUsed}
          />
        )}

        {/* Search Query Info */}
        {message.metadata?.searchQuery && (
          <div className="mt-3 p-2 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
            <p className="text-xs text-slate-600 dark:text-slate-400">
              <span className="font-semibold">Search query:</span> &ldquo;
              {message.metadata.searchQuery}&rdquo;
              {message.metadata.documentsRetrieved && (
                <span className="ml-2">
                  • {message.metadata.documentsRetrieved} documents retrieved
                </span>
              )}
            </p>
          </div>
        )}

        {/* Sources - Only show when streaming is complete */}
        {message.metadata?.sources &&
          message.metadata.sources.length > 0 &&
          (!message.isStreaming || message.streamingStatus === "complete") && (
            <div className="space-y-2 mt-3 animate-slide-down">
              {/* Get unique sources by file name */}
              {(() => {
                const uniqueSources = message.metadata.sources.reduce(
                  (acc: Source[], source) => {
                    if (!acc.find((s) => s.file === source.file)) {
                      acc.push(source);
                    }
                    return acc;
                  },
                  []
                );
                const displayedSources = isSourcesExpanded
                  ? message.metadata.sources
                  : uniqueSources.slice(0, 2);
                const hasMore =
                  uniqueSources.length > 2 ||
                  message.metadata.sources.length > uniqueSources.length;

                return (
                  <>
                    <div className="flex items-center justify-between">
                      <div className="text-xs text-slate-600 dark:text-slate-400 font-medium">
                        📚 Sources{" "}
                        {isSourcesExpanded && (
                          <span className="text-slate-500">
                            ({message.metadata.sources.length} chunks from{" "}
                            {uniqueSources.length} documents)
                          </span>
                        )}
                      </div>
                      {hasMore && (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 px-2 text-xs text-blue-600 dark:text-blue-300 hover:bg-blue-50 dark:hover:bg-blue-950/30"
                          onClick={() =>
                            setIsSourcesExpanded(!isSourcesExpanded)
                          }
                        >
                          {isSourcesExpanded ? (
                            <>
                              <ChevronUp className="h-3 w-3 mr-1" />
                              Show less
                            </>
                          ) : (
                            <>
                              <ChevronDown className="h-3 w-3 mr-1" />
                              Show all ({message.metadata.sources.length})
                            </>
                          )}
                        </Button>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {displayedSources.map((source, index) => (
                        <div
                          key={`${source.file}-${index}`}
                          className="group relative animate-fade-in"
                          style={{ animationDelay: `${index * 50}ms` }}
                        >
                          <Button
                            variant="outline"
                            size="sm"
                            className="h-auto py-1.5 px-2.5 text-xs rounded-lg border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 hover:border-slate-400 dark:hover:border-slate-600 transition-all duration-200 flex flex-col items-start"
                            onClick={() =>
                              onShowSources?.(message.metadata?.sources || [])
                            }
                          >
                            <span className="font-medium text-slate-900 dark:text-slate-100 text-[11px]">
                              {source.file}
                            </span>
                            <span className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">
                              {source.type} •{" "}
                              {(parseFloat(source.similarity) * 100).toFixed(1)}
                              % match
                            </span>
                          </Button>
                        </div>
                      ))}
                    </div>
                  </>
                );
              })()}
            </div>
          )}

        {/* Actions */}
        {!message.isTyping && (
          <div className="flex items-center space-x-0.5 md:space-x-1 opacity-70 md:opacity-60 group-hover:opacity-100 transition-all duration-200 mt-1.5 md:mt-2 flex-wrap">
            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-2 md:h-8 md:px-3 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors"
              onClick={handleCopy}
            >
              {isCopied ? (
                <Check className="h-3 w-3 md:h-3.5 md:w-3.5 text-green-500 md:mr-1.5" />
              ) : (
                <Copy className="h-3 w-3 md:h-3.5 md:w-3.5 md:mr-1.5" />
              )}
              <span className="text-xs hidden md:inline">
                {isCopied ? "Copied" : "Copy"}
              </span>
            </Button>

            {message.role === "assistant" && (
              <>
                {/* PDF Export Button - TEST MODE: Always show for assistant messages */}
                {/* TODO: Change back to: message.metadata?.isTemplate && message.metadata?.templateName */}
                {true && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-7 px-2 md:h-8 md:px-3 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors"
                    onClick={handleDownloadPdf}
                    disabled={isDownloadingPdf}
                  >
                    <FileDown className="h-3 w-3 md:h-3.5 md:w-3.5 md:mr-1.5" />
                    <span className="text-xs hidden md:inline">
                      {isDownloadingPdf ? "Generating..." : "Export PDF"}
                    </span>
                  </Button>
                )}

                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 md:h-8 md:px-3 rounded-lg hover:bg-green-100 dark:hover:bg-green-950 hover:text-green-600 dark:hover:text-green-400 transition-colors"
                  onClick={() => onLike?.(message.id)}
                >
                  <ThumbsUp className="h-3 w-3 md:h-3.5 md:w-3.5" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 md:h-8 md:px-3 rounded-lg hover:bg-red-100 dark:hover:bg-red-950 hover:text-red-600 dark:hover:text-red-400 transition-colors"
                  onClick={() => onDislike?.(message.id)}
                >
                  <ThumbsDown className="h-3 w-3 md:h-3.5 md:w-3.5" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 md:h-8 md:px-3 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors"
                  onClick={() => onRegenerate?.(message.id)}
                >
                  <RotateCcw className="h-3 w-3 md:h-3.5 md:w-3.5 md:mr-1.5" />
                  <span className="text-xs hidden md:inline">Retry</span>
                </Button>
              </>
            )}

            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-1.5 md:h-8 md:px-2 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors"
            >
              <MoreHorizontal className="h-3 w-3 md:h-3.5 md:w-3.5" />
            </Button>
          </div>
        )}

        {/* Metadata */}
        {message.metadata?.tokens && (
          <div className="text-xs text-muted-foreground">
            {message.metadata.tokens} tokens
          </div>
        )}
      </div>
    </div>
  );
}
