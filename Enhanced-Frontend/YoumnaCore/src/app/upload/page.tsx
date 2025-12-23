"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Layout } from "@/components/layout/layout";
import { apiService } from "@/services/api";
import { useIsAdmin } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Upload,
  FileText,
  CheckCircle,
  XCircle,
  Loader2,
  X,
  FileIcon,
  Database,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { SUPPORTED_FILE_TYPES } from "@/config/api";

interface UploadedFile {
  file: File;
  status: "pending" | "uploading" | "success" | "error";
  progress: number;
  result?: {
    name: string;
    chunks: number;
  };
  error?: string;
}

export default function UploadPage() {
  const router = useRouter();
  const isAdmin = useIsAdmin();
  const [files, setFiles] = React.useState<UploadedFile[]>([]);
  const [isDragging, setIsDragging] = React.useState(false);
  const [isUploading, setIsUploading] = React.useState(false);
  const [totalChunks, setTotalChunks] = React.useState(0);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  // Redirect if not admin
  React.useEffect(() => {
    if (!isAdmin) {
      router.push("/");
    }
  }, [isAdmin, router]);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const droppedFiles = Array.from(e.dataTransfer.files);
    addFiles(droppedFiles);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const selectedFiles = Array.from(e.target.files);
      addFiles(selectedFiles);
    }
  };

  const addFiles = (newFiles: File[]) => {
    const uploadFiles: UploadedFile[] = newFiles.map((file) => ({
      file,
      status: "pending" as const,
      progress: 0,
    }));
    setFiles((prev) => [...prev, ...uploadFiles]);
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleUpload = async () => {
    const pendingFiles = files.filter((f) => f.status === "pending");
    if (pendingFiles.length === 0) return;

    setIsUploading(true);

    try {
      // Update all pending files to uploading
      setFiles((prev) =>
        prev.map((f) =>
          f.status === "pending"
            ? { ...f, status: "uploading" as const, progress: 50 }
            : f
        )
      );

      // Upload all files
      const filesToUpload = pendingFiles.map((f) => f.file);
      const response = await apiService.uploadFiles(filesToUpload);

      // Update files with results
      setFiles((prev) =>
        prev.map((f) => {
          if (f.status === "uploading") {
            const result = response.processed_files.find(
              (pf) => pf.name === f.file.name
            );
            return {
              ...f,
              status: "success" as const,
              progress: 100,
              result,
            };
          }
          return f;
        })
      );

      setTotalChunks((prev) => prev + response.total_chunks);
    } catch (error) {
      console.error("Upload error:", error);
      setFiles((prev) =>
        prev.map((f) =>
          f.status === "uploading"
            ? {
                ...f,
                status: "error" as const,
                progress: 0,
                error: error instanceof Error ? error.message : "Upload failed",
              }
            : f
        )
      );
    } finally {
      setIsUploading(false);
    }
  };

  const clearCompleted = () => {
    setFiles((prev) => prev.filter((f) => f.status !== "success"));
  };

  const pendingCount = files.filter((f) => f.status === "pending").length;
  const successCount = files.filter((f) => f.status === "success").length;
  const errorCount = files.filter((f) => f.status === "error").length;

  if (!isAdmin) return null;

  return (
    <Layout>
      <div className="container mx-auto p-6 max-w-5xl">
        {/* Header */}
        <div className="mb-8 animate-fade-in-up">
          <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100">
            Upload Documents
          </h1>
          <p className="text-slate-600 dark:text-slate-400 mt-2">
            Add documents to enhance LynxAI&apos;s knowledge base
          </p>
        </div>

        {/* Stats Cards */}
        <div
          className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6 animate-fade-in-up"
          style={{ animationDelay: "0.1s" }}
        >
          <Card className="p-4 hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Total Chunks Indexed
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {totalChunks}
                </p>
              </div>
              <Database className="h-8 w-8 text-slate-700 dark:text-slate-300" />
            </div>
          </Card>
          <Card className="p-4 hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Files Uploaded
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {successCount}
                </p>
              </div>
              <CheckCircle className="h-8 w-8 text-slate-700 dark:text-slate-300" />
            </div>
          </Card>
          <Card className="p-4 hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Pending
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {pendingCount}
                </p>
              </div>
              <FileText className="h-8 w-8 text-slate-700 dark:text-slate-300" />
            </div>
          </Card>
        </div>

        {/* Upload Area */}
        <Card className="p-6 mb-6 animate-fade-in-up" style={{ animationDelay: "0.2s" }}>
          <div
            className={cn(
              "border-2 border-dashed rounded-xl p-10 text-center transition-all duration-200 cursor-pointer",
              isDragging
                ? "border-slate-500 bg-slate-50 dark:bg-slate-800 scale-[1.02]"
                : "border-slate-300 dark:border-slate-700 hover:border-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800/30"
            )}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <div className="flex flex-col items-center space-y-4">
              <div
                className={cn(
                  "w-16 h-16 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center transition-transform duration-200",
                  isDragging && "scale-110"
                )}
              >
                <Upload className="h-8 w-8 text-slate-700 dark:text-slate-300" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  Drop files here or click to browse
                </h3>
                <p className="text-sm text-slate-600 dark:text-slate-400 mt-2">
                  Supported formats: PDF, DOCX, DOC, TXT, JSON, CSV, SQL
                </p>
              </div>
              <Button
                onClick={(e) => {
                  e.stopPropagation();
                  fileInputRef.current?.click();
                }}
                className="mt-4"
              >
                <FileIcon className="h-4 w-4 mr-2" />
                Select Files
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.docx,.doc,.txt,.json,.csv,.sql"
                className="hidden"
                onChange={handleFileSelect}
              />
            </div>
          </div>

   
        </Card>

        {/* File List */}
        {files.length > 0 && (
          <Card
            className="p-6 animate-fade-in-up"
            style={{ animationDelay: "0.3s" }}
          >
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                Files ({files.length})
              </h3>
              <div className="flex gap-2">
                {successCount > 0 && (
                  <Button variant="outline" size="sm" onClick={clearCompleted}>
                    Clear Completed
                  </Button>
                )}
                {pendingCount > 0 && (
                  <Button onClick={handleUpload} disabled={isUploading}>
                    {isUploading ? (
                      <>
                        <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                        Uploading...
                      </>
                    ) : (
                      <>
                        <Upload className="h-4 w-4 mr-2" />
                        Upload {pendingCount}{" "}
                        {pendingCount === 1 ? "File" : "Files"}
                      </>
                    )}
                  </Button>
                )}
              </div>
            </div>

            <div className="space-y-3">
              {files.map((fileItem, index) => (
                <div
                  key={index}
                  className="flex items-center justify-between p-4 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-all duration-200"
                >
                  <div className="flex items-center space-x-3 flex-1 min-w-0">
                    <div
                      className={cn(
                        "flex-shrink-0 w-10 h-10 rounded-lg flex items-center justify-center transition-all duration-200",
                        fileItem.status === "success" &&
                          "bg-teal-100 dark:bg-teal-950/30",
                        fileItem.status === "error" &&
                          "bg-red-100 dark:bg-red-950/30",
                        fileItem.status === "uploading" &&
                          "bg-blue-100 dark:bg-blue-950/30 animate-pulse",
                        fileItem.status === "pending" &&
                          "bg-slate-100 dark:bg-slate-800"
                      )}
                    >
                      {fileItem.status === "success" && (
                        <CheckCircle className="h-5 w-5 text-teal-600 dark:text-teal-400" />
                      )}
                      {fileItem.status === "error" && (
                        <XCircle className="h-5 w-5 text-red-600 dark:text-red-400" />
                      )}
                      {fileItem.status === "uploading" && (
                        <Loader2 className="h-5 w-5 text-blue-600 dark:text-blue-400 animate-spin" />
                      )}
                      {fileItem.status === "pending" && (
                        <FileText className="h-5 w-5 text-slate-600 dark:text-slate-400" />
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                        {fileItem.file.name}
                      </p>
                      <div className="flex items-center space-x-2 mt-1">
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {(fileItem.file.size / 1024).toFixed(2)} KB
                        </p>
                        {fileItem.result && (
                          <Badge variant="secondary" className="text-xs">
                            {fileItem.result.chunks} chunks
                          </Badge>
                        )}
                        {fileItem.error && (
                          <p className="text-xs text-red-600 dark:text-red-400">
                            {fileItem.error}
                          </p>
                        )}
                      </div>
                      {fileItem.status === "uploading" && (
                        <Progress
                          value={fileItem.progress}
                          className="mt-2 h-1"
                        />
                      )}
                    </div>
                  </div>
                  {fileItem.status === "pending" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => removeFile(index)}
                      className="flex-shrink-0 hover:bg-red-100 dark:hover:bg-red-950/30"
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>
    </Layout>
  );
}
