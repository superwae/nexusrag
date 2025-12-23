"use client";

import * as React from "react";
import { X, CheckCircle, Info, AlertTriangle } from "lucide-react";

type ToastType = "success" | "error" | "info" | "warning";

interface Toast {
  id: string;
  title?: string;
  description?: string;
  type?: ToastType;
  duration?: number; // ms
}

type ToastContextValue = {
  toasts: Toast[];
  show: (t: Omit<Toast, "id">) => string;
  dismiss: (id: string) => void;
};

const ToastContext = React.createContext<ToastContextValue | undefined>(
  undefined
);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<Toast[]>([]);

  const show = React.useCallback((t: Omit<Toast, "id">) => {
    const id = Math.random().toString(36).slice(2, 9);
    const toast: Toast = { id, duration: 5000, ...t };
    setToasts((s) => [...s, toast]);

    if (toast.duration && toast.duration > 0) {
      setTimeout(() => {
        setToasts((s) => s.filter((x) => x.id !== id));
      }, toast.duration);
    }

    return id;
  }, []);

  const dismiss = React.useCallback((id: string) => {
    setToasts((s) => s.filter((t) => t.id !== id));
  }, []);

  const typeStyles: Record<
    ToastType,
    { wrapper: string; title: string; desc: string }
  > = {
    success: {
      wrapper: "bg-green-50 dark:bg-green-900/30 border-green-200",
      title: "text-green-900 dark:text-green-100",
      desc: "text-green-800 dark:text-green-200",
    },
    error: {
      wrapper: "bg-red-50 dark:bg-red-900/30 border-red-200",
      title: "text-red-900 dark:text-red-100",
      desc: "text-red-800 dark:text-red-200",
    },
    info: {
      wrapper: "bg-teal-50 dark:bg-teal-900/30 border-teal-200",
      title: "text-teal-900 dark:text-teal-100",
      desc: "text-teal-800 dark:text-teal-200",
    },
    warning: {
      wrapper: "bg-yellow-50 dark:bg-yellow-900/30 border-yellow-200",
      title: "text-yellow-900 dark:text-yellow-100",
      desc: "text-yellow-800 dark:text-yellow-200",
    },
  };

  const Icon = ({ type }: { type?: ToastType }) => {
    switch (type) {
      case "success":
        return (
          <CheckCircle className="h-5 w-5 text-green-600 dark:text-green-300" />
        );
      case "error":
        return <X className="h-5 w-5 text-red-600 dark:text-red-300" />;
      case "warning":
        return (
          <AlertTriangle className="h-5 w-5 text-yellow-700 dark:text-yellow-300" />
        );
      default:
        return <Info className="h-5 w-5 text-teal-600 dark:text-teal-300" />;
    }
  };

  return (
    <ToastContext.Provider value={{ toasts, show, dismiss }}>
      {children}
      <div className="fixed right-4 bottom-4 z-50 flex flex-col gap-2 items-end">
        {toasts.map((t) => {
          const styles = typeStyles[t.type ?? "info"];
          return (
            <div
              key={t.id}
              className={`max-w-sm w-full rounded-md shadow-lg border p-3 flex items-start space-x-3 transition-all transform duration-150 ${styles.wrapper}`}
              role="status"
            >
              <div className="flex-shrink-0 mt-0.5">
                <Icon type={t.type} />
              </div>
              <div className="flex-1">
                {t.title && (
                  <div className={`font-semibold text-sm ${styles.title}`}>
                    {t.title}
                  </div>
                )}
                {t.description && (
                  <div className={`text-xs ${styles.desc}`}>
                    {t.description}
                  </div>
                )}
              </div>
              <button
                aria-label="Dismiss toast"
                className="text-slate-500 hover:text-slate-700 ml-2"
                onClick={() => dismiss(t.id)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = React.useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within a ToastProvider");
  return ctx;
}

export default ToastProvider;
