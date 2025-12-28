"use client";

import * as React from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "./dialog";
import { Button } from "./button";
import { AlertTriangle, CheckCircle, Info, XCircle } from "lucide-react";

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange?: (open: boolean) => void;
  onConfirm: () => void;
  onCancel?: () => void;
  title: string;
  description: string;
  confirmText?: string;
  cancelText?: string;
  variant?: "default" | "danger" | "warning" | "success" | "destructive";
  isLoading?: boolean;
  requiresInput?: {
    placeholder: string;
    expectedValue: string;
  };
}

export function ConfirmDialog({
  open,
  onOpenChange,
  onConfirm,
  onCancel,
  title,
  description,
  confirmText = "Confirm",
  cancelText = "Cancel",
  variant = "default",
  isLoading = false,
  requiresInput,
}: ConfirmDialogProps) {
  const [inputValue, setInputValue] = React.useState("");
  const [isConfirming, setIsConfirming] = React.useState(false);

  const isInputValid =
    !requiresInput || inputValue === requiresInput.expectedValue;

  const isProcessing = isLoading || isConfirming;

  const handleConfirm = async () => {
    if (!isInputValid) return;

    setIsConfirming(true);
    try {
      await onConfirm();
      onOpenChange?.(false);
      setInputValue("");
    } finally {
      setIsConfirming(false);
    }
  };

  const handleCancel = () => {
    if (onCancel) {
      onCancel();
    } else {
      onOpenChange?.(false);
    }
    setInputValue("");
  };

  React.useEffect(() => {
    if (!open) {
      setInputValue("");
    }
  }, [open]);

  const getIcon = () => {
    switch (variant) {
      case "danger":
      case "destructive":
        return <XCircle className="h-6 w-6 text-red-600 dark:text-red-400" />;
      case "warning":
        return (
          <AlertTriangle className="h-6 w-6 text-orange-600 dark:text-orange-400" />
        );
      case "success":
        return (
          <CheckCircle className="h-6 w-6 text-green-600 dark:text-green-400" />
        );
      default:
        return <Info className="h-6 w-6 text-teal-600 dark:text-teal-400" />;
    }
  };

  const getConfirmButtonClass = () => {
    switch (variant) {
      case "danger":
      case "destructive":
        return "bg-red-600 hover:bg-red-700 text-white";
      case "warning":
        return "bg-orange-600 hover:bg-orange-700 text-white";
      case "success":
        return "bg-green-600 hover:bg-green-700 text-white";
      default:
        return "bg-teal-600 hover:bg-teal-700 text-white";
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange || (() => {})}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <div className="flex items-center gap-3 mb-2">
            {getIcon()}
            <DialogTitle>{title}</DialogTitle>
          </div>
          <DialogDescription className="text-base pt-2">
            {description}
          </DialogDescription>
        </DialogHeader>

        {requiresInput && (
          <div className="px-6 py-4">
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
              Type <strong>&quot;{requiresInput.expectedValue}&quot;</strong> to
              confirm:
            </label>
            <input
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              placeholder={requiresInput.placeholder}
              className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-md bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              autoFocus
            />
          </div>
        )}

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={handleCancel}
            disabled={isProcessing}
          >
            {cancelText}
          </Button>
          <Button
            type="button"
            onClick={handleConfirm}
            disabled={!isInputValid || isProcessing}
            className={getConfirmButtonClass()}
          >
            {isProcessing ? "Processing..." : confirmText}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
