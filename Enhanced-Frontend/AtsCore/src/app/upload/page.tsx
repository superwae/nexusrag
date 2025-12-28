"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Layout } from "@/components/layout/layout";
import { apiService } from "@/services/api";
import { useIsAdmin } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Upload,
  FileText,
  CheckCircle,
  XCircle,
  Loader2,
  X,
  FileUp,
  Database,
  Cloud,
  Sparkles,
  FolderOpen,
  Type,
  Files,
  HardDrive,
  Image,
  ScanText,
} from "lucide-react";
import { cn } from "@/lib/utils";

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
  const [activeTab, setActiveTab] = React.useState<"files" | "text">("files");
  const [textContent, setTextContent] = React.useState("");
  const [isProcessingText, setIsProcessingText] = React.useState(false);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  // Helper to check if file is an image
  const isImageFile = (file: File) => {
    return file.type.startsWith('image/') || /\.(jpg|jpeg|png|bmp|webp|tiff?)$/i.test(file.name);
  };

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
      setFiles((prev) =>
        prev.map((f) =>
          f.status === "pending"
            ? { ...f, status: "uploading" as const, progress: 50 }
            : f
        )
      );

      const filesToUpload = pendingFiles.map((f) => f.file);
      const response = await apiService.uploadFiles(filesToUpload);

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

  const handleTextUpload = async () => {
    if (!textContent.trim()) return;
    setIsProcessingText(true);

    try {
      // Create a text file from the content
      const blob = new Blob([textContent], { type: 'text/plain' });
      const file = new File([blob], `text-content-${Date.now()}.txt`, { type: 'text/plain' });

      const response = await apiService.uploadFiles([file]);
      setTotalChunks((prev) => prev + response.total_chunks);
      setTextContent("");
    } catch (error) {
      console.error("Text upload error:", error);
    } finally {
      setIsProcessingText(false);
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
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          {/* Hero Header */}
          <div className="mb-8">
            <div className="flex items-center gap-4 mb-4">
              <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-teal-400 via-cyan-400 to-sky-400 flex items-center justify-center shadow-xl shadow-cyan-500/30">
                <Cloud className="h-7 w-7 text-white" />
              </div>
              <div>
                <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
                  Knowledge Base
                </h1>
                <p className="text-slate-600 dark:text-slate-400">
                  Upload documents to enhance LynxAI&apos;s intelligence
                </p>
              </div>
            </div>
          </div>

          {/* Stats Row */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
            <div className="bg-gradient-to-br from-teal-500 to-cyan-500 rounded-2xl p-5 text-white shadow-xl shadow-cyan-500/20">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-teal-100 text-sm font-medium">Total Chunks</p>
                  <p className="text-3xl font-bold mt-1">{totalChunks}</p>
                </div>
                <div className="w-12 h-12 rounded-xl bg-white/20 flex items-center justify-center">
                  <Database className="h-6 w-6" />
                </div>
              </div>
            </div>

            <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl p-5 border border-cyan-200/60 dark:border-slate-700">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-slate-600 dark:text-slate-400 text-sm font-medium">Uploaded</p>
                  <p className="text-3xl font-bold text-slate-900 dark:text-white mt-1">{successCount}</p>
                </div>
                <div className="w-12 h-12 rounded-xl bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
                  <CheckCircle className="h-6 w-6 text-green-600 dark:text-green-400" />
                </div>
              </div>
            </div>

            <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl p-5 border border-cyan-200/60 dark:border-slate-700">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-slate-600 dark:text-slate-400 text-sm font-medium">Pending</p>
                  <p className="text-3xl font-bold text-slate-900 dark:text-white mt-1">{pendingCount}</p>
                </div>
                <div className="w-12 h-12 rounded-xl bg-amber-100 dark:bg-amber-900/30 flex items-center justify-center">
                  <Files className="h-6 w-6 text-amber-600 dark:text-amber-400" />
                </div>
              </div>
            </div>

            <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl p-5 border border-cyan-200/60 dark:border-slate-700">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-slate-600 dark:text-slate-400 text-sm font-medium">Errors</p>
                  <p className="text-3xl font-bold text-slate-900 dark:text-white mt-1">{errorCount}</p>
                </div>
                <div className="w-12 h-12 rounded-xl bg-red-100 dark:bg-red-900/30 flex items-center justify-center">
                  <XCircle className="h-6 w-6 text-red-600 dark:text-red-400" />
                </div>
              </div>
            </div>
          </div>

          {/* Main Content Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left Column - Upload Methods */}
            <div className="lg:col-span-2 space-y-6">
              {/* Upload Method Tabs */}
              <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl border border-cyan-200/60 dark:border-slate-700 overflow-hidden">
                {/* Tab Headers */}
                <div className="flex border-b border-cyan-200/60 dark:border-slate-700">
                  <button
                    onClick={() => setActiveTab("files")}
                    className={cn(
                      "flex-1 px-6 py-4 text-sm font-medium transition-all flex items-center justify-center gap-2",
                      activeTab === "files"
                        ? "bg-gradient-to-r from-teal-400/10 via-cyan-400/10 to-sky-400/10 text-cyan-600 dark:text-cyan-400 border-b-2 border-cyan-500"
                        : "text-slate-600 dark:text-slate-400 hover:text-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-slate-700/50"
                    )}
                  >
                    <FolderOpen className="h-4 w-4" />
                    Upload Files
                  </button>
                  <button
                    onClick={() => setActiveTab("text")}
                    className={cn(
                      "flex-1 px-6 py-4 text-sm font-medium transition-all flex items-center justify-center gap-2",
                      activeTab === "text"
                        ? "bg-gradient-to-r from-teal-400/10 via-cyan-400/10 to-sky-400/10 text-cyan-600 dark:text-cyan-400 border-b-2 border-cyan-500"
                        : "text-slate-600 dark:text-slate-400 hover:text-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-slate-700/50"
                    )}
                  >
                    <Type className="h-4 w-4" />
                    Paste Text
                  </button>
                </div>

                {/* Tab Content */}
                <div className="p-6">
                  {activeTab === "files" && (
                    <div
                      className={cn(
                        "relative border-2 border-dashed rounded-2xl p-12 text-center transition-all duration-300 cursor-pointer group",
                        isDragging
                          ? "border-cyan-400 bg-gradient-to-br from-teal-50 via-cyan-50 to-sky-50 dark:from-cyan-950/30 dark:via-cyan-900/20 dark:to-sky-950/30 scale-[1.02]"
                          : "border-cyan-200 dark:border-slate-600 hover:border-cyan-400 hover:bg-gradient-to-br hover:from-teal-50/50 hover:via-cyan-50/50 hover:to-sky-50/50 dark:hover:from-cyan-950/20 dark:hover:via-cyan-900/10 dark:hover:to-sky-950/20"
                      )}
                      onDragOver={handleDragOver}
                      onDragLeave={handleDragLeave}
                      onDrop={handleDrop}
                      onClick={() => fileInputRef.current?.click()}
                    >
                      <div className="flex flex-col items-center space-y-4">
                        <div
                          className={cn(
                            "w-20 h-20 rounded-2xl bg-gradient-to-br from-teal-400 via-cyan-400 to-sky-400 flex items-center justify-center shadow-xl shadow-cyan-500/30 transition-transform duration-300",
                            isDragging && "scale-110 rotate-3"
                          )}
                        >
                          <Upload className="h-10 w-10 text-white" />
                        </div>
                        <div>
                          <h3 className="text-xl font-semibold text-slate-900 dark:text-white mb-2">
                            Drop files here or click to browse
                          </h3>
                          <p className="text-slate-500 dark:text-slate-400">
                            Documents &amp; Images supported
                          </p>
                          <div className="flex items-center justify-center gap-2 mt-2">
                            <span className="px-2 py-1 text-xs bg-cyan-100 dark:bg-cyan-900/30 text-cyan-700 dark:text-cyan-300 rounded">PDF</span>
                            <span className="px-2 py-1 text-xs bg-cyan-100 dark:bg-cyan-900/30 text-cyan-700 dark:text-cyan-300 rounded">DOCX</span>
                            <span className="px-2 py-1 text-xs bg-cyan-100 dark:bg-cyan-900/30 text-cyan-700 dark:text-cyan-300 rounded">TXT</span>
                            <span className="px-2 py-1 text-xs bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 rounded flex items-center gap-1">
                              <Image className="h-3 w-3" />
                              Images
                            </span>
                          </div>
                        </div>
                        <Button
                          onClick={(e) => {
                            e.stopPropagation();
                            fileInputRef.current?.click();
                          }}
                          className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                        >
                          <FileUp className="h-4 w-4 mr-2" />
                          Select Files
                        </Button>
                        <input
                          ref={fileInputRef}
                          type="file"
                          multiple
                          accept=".pdf,.docx,.doc,.txt,.json,.csv,.sql,.jpg,.jpeg,.png,.bmp,.webp,.tiff,.tif"
                          className="hidden"
                          onChange={handleFileSelect}
                        />
                      </div>
                    </div>
                  )}

                  {activeTab === "text" && (
                    <div className="space-y-4">
                      <textarea
                        placeholder="Paste or type your text content here... This will be processed and added to the knowledge base."
                        value={textContent}
                        onChange={(e) => setTextContent(e.target.value)}
                        className="w-full min-h-[200px] resize-none rounded-xl border border-cyan-200 dark:border-slate-600 bg-white dark:bg-slate-900 px-4 py-3 text-slate-900 dark:text-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 focus:border-transparent"
                      />
                      <div className="flex items-center justify-between">
                        <p className="text-sm text-slate-500 dark:text-slate-400">
                          {textContent.length} characters
                        </p>
                        <Button
                          onClick={handleTextUpload}
                          disabled={!textContent.trim() || isProcessingText}
                          className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                        >
                          {isProcessingText ? (
                            <>
                              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                              Processing...
                            </>
                          ) : (
                            <>
                              <Sparkles className="h-4 w-4 mr-2" />
                              Add to Knowledge Base
                            </>
                          )}
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* File List */}
              {files.length > 0 && (
                <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl border border-cyan-200/60 dark:border-slate-700 overflow-hidden">
                  <div className="flex items-center justify-between p-4 border-b border-cyan-200/60 dark:border-slate-700">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-400 to-cyan-400 flex items-center justify-center shadow-md shadow-cyan-500/30">
                        <HardDrive className="h-5 w-5 text-white" />
                      </div>
                      <div>
                        <h3 className="font-semibold text-slate-900 dark:text-white">
                          Upload Queue
                        </h3>
                        <p className="text-sm text-slate-500 dark:text-slate-400">
                          {files.length} file{files.length !== 1 ? 's' : ''} total
                        </p>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      {successCount > 0 && (
                        <Button variant="outline" size="sm" onClick={clearCompleted} className="border-cyan-200 hover:bg-cyan-50 dark:border-slate-600 dark:hover:bg-slate-700">
                          Clear Completed
                        </Button>
                      )}
                      {pendingCount > 0 && (
                        <Button
                          onClick={handleUpload}
                          disabled={isUploading}
                          size="sm"
                          className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                        >
                          {isUploading ? (
                            <>
                              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                              Uploading...
                            </>
                          ) : (
                            <>
                              <Upload className="h-4 w-4 mr-2" />
                              Upload {pendingCount}
                            </>
                          )}
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="divide-y divide-cyan-100 dark:divide-slate-700">
                    {files.map((fileItem, index) => (
                      <div
                        key={index}
                        className="flex items-center justify-between p-4 hover:bg-cyan-50/50 dark:hover:bg-slate-700/50 transition-colors"
                      >
                        <div className="flex items-center space-x-4 flex-1 min-w-0">
                          <div
                            className={cn(
                              "flex-shrink-0 w-12 h-12 rounded-xl flex items-center justify-center transition-all duration-200",
                              fileItem.status === "success" &&
                                "bg-gradient-to-br from-green-400 to-emerald-500 shadow-md shadow-green-500/30",
                              fileItem.status === "error" &&
                                "bg-gradient-to-br from-red-400 to-rose-500 shadow-md shadow-red-500/30",
                              fileItem.status === "uploading" &&
                                "bg-gradient-to-br from-cyan-400 to-sky-500 shadow-md shadow-cyan-500/30 animate-pulse",
                              fileItem.status === "pending" &&
                                "bg-slate-100 dark:bg-slate-700"
                            )}
                          >
                            {fileItem.status === "success" && (
                              <CheckCircle className="h-6 w-6 text-white" />
                            )}
                            {fileItem.status === "error" && (
                              <XCircle className="h-6 w-6 text-white" />
                            )}
                            {fileItem.status === "uploading" && (
                              <Loader2 className="h-6 w-6 text-white animate-spin" />
                            )}
                            {fileItem.status === "pending" && (
                              isImageFile(fileItem.file) ? (
                                <Image className="h-6 w-6 text-purple-500 dark:text-purple-400" />
                              ) : (
                                <FileText className="h-6 w-6 text-slate-500 dark:text-slate-400" />
                              )
                            )}
                          </div>
                          <div className="flex-1 min-w-0">
                            <p className="text-sm font-medium text-slate-900 dark:text-white truncate">
                              {fileItem.file.name}
                            </p>
                            <div className="flex items-center space-x-3 mt-1 flex-wrap gap-1">
                              <p className="text-xs text-slate-500 dark:text-slate-400">
                                {(fileItem.file.size / 1024).toFixed(1)} KB
                              </p>
                              {isImageFile(fileItem.file) && (
                                <Badge className="text-xs bg-gradient-to-r from-purple-400 to-violet-400 text-white border-0 flex items-center gap-1">
                                  <ScanText className="h-3 w-3" />
                                  AI
                                </Badge>
                              )}
                              {fileItem.result && (
                                <Badge className="text-xs bg-gradient-to-r from-teal-400 to-cyan-400 text-white border-0">
                                  {fileItem.result.chunks} chunks
                                </Badge>
                              )}
                              {fileItem.error && (
                                <p className="text-xs text-red-500">
                                  {fileItem.error}
                                </p>
                              )}
                            </div>
                            {fileItem.status === "uploading" && (
                              <Progress
                                value={fileItem.progress}
                                className="mt-2 h-1.5"
                              />
                            )}
                          </div>
                        </div>
                        {fileItem.status === "pending" && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => removeFile(index)}
                            className="flex-shrink-0 hover:bg-red-100 dark:hover:bg-red-950/30 text-slate-400 hover:text-red-500"
                          >
                            <X className="h-4 w-4" />
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Right Column - Tips & Info */}
            <div className="space-y-6">
              {/* Supported Formats */}
              <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl border border-cyan-200/60 dark:border-slate-700 p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-400 to-cyan-400 flex items-center justify-center shadow-md shadow-cyan-500/30">
                    <FileText className="h-5 w-5 text-white" />
                  </div>
                  <h3 className="font-semibold text-slate-900 dark:text-white">Supported Formats</h3>
                </div>

                {/* Documents */}
                <p className="text-xs text-slate-500 dark:text-slate-400 mb-2 font-medium">Documents</p>
                <div className="grid grid-cols-2 gap-2 mb-4">
                  {['PDF', 'DOCX', 'TXT', 'JSON', 'CSV', 'SQL'].map((format) => (
                    <div
                      key={format}
                      className="px-3 py-2 bg-gradient-to-r from-cyan-50 to-teal-50 dark:from-cyan-950/30 dark:to-teal-950/30 rounded-lg text-center text-sm font-medium text-cyan-700 dark:text-cyan-300 border border-cyan-200/60 dark:border-cyan-800/60"
                    >
                      .{format.toLowerCase()}
                    </div>
                  ))}
                </div>

                {/* Images with AI Text Extraction */}
                <p className="text-xs text-slate-500 dark:text-slate-400 mb-2 font-medium flex items-center gap-1">
                  <ScanText className="h-3 w-3" />
                  Images (AI Text Extraction)
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {['JPG', 'PNG', 'WEBP'].map((format) => (
                    <div
                      key={format}
                      className="px-3 py-2 bg-gradient-to-r from-purple-50 to-violet-50 dark:from-purple-950/30 dark:to-violet-950/30 rounded-lg text-center text-sm font-medium text-purple-700 dark:text-purple-300 border border-purple-200/60 dark:border-purple-800/60"
                    >
                      .{format.toLowerCase()}
                    </div>
                  ))}
                </div>
              </div>

              {/* Tips Card */}
              <div className="bg-gradient-to-br from-teal-500 via-cyan-500 to-sky-500 rounded-2xl p-6 text-white shadow-xl shadow-cyan-500/20">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-10 h-10 rounded-xl bg-white/20 flex items-center justify-center">
                    <Sparkles className="h-5 w-5" />
                  </div>
                  <h3 className="font-semibold">Pro Tips</h3>
                </div>
                <ul className="space-y-3 text-sm text-teal-50">
                  <li className="flex items-start gap-2">
                    <span className="text-white/80">•</span>
                    Use clear, descriptive filenames for better organization
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-white/80">•</span>
                    Upload related documents together for context
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-white/80">•</span>
                    For images, ensure text is clear and readable for best results
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-white/80">•</span>
                    High-resolution images yield better text extraction
                  </li>
                </ul>
              </div>

              {/* How it Works */}
              <div className="bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm rounded-2xl border border-cyan-200/60 dark:border-slate-700 p-6">
                <h3 className="font-semibold text-slate-900 dark:text-white mb-4">How it Works</h3>
                <div className="space-y-4">
                  <div className="flex items-start gap-3">
                    <div className="w-8 h-8 rounded-full bg-cyan-100 dark:bg-cyan-900/30 flex items-center justify-center text-cyan-600 dark:text-cyan-400 font-semibold text-sm">1</div>
                    <div>
                      <p className="font-medium text-slate-900 dark:text-white text-sm">Upload</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Drop or select your files</p>
                    </div>
                  </div>
                  <div className="flex items-start gap-3">
                    <div className="w-8 h-8 rounded-full bg-cyan-100 dark:bg-cyan-900/30 flex items-center justify-center text-cyan-600 dark:text-cyan-400 font-semibold text-sm">2</div>
                    <div>
                      <p className="font-medium text-slate-900 dark:text-white text-sm">Process</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">AI extracts and chunks content</p>
                    </div>
                  </div>
                  <div className="flex items-start gap-3">
                    <div className="w-8 h-8 rounded-full bg-cyan-100 dark:bg-cyan-900/30 flex items-center justify-center text-cyan-600 dark:text-cyan-400 font-semibold text-sm">3</div>
                    <div>
                      <p className="font-medium text-slate-900 dark:text-white text-sm">Index</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Content is indexed for search</p>
                    </div>
                  </div>
                  <div className="flex items-start gap-3">
                    <div className="w-8 h-8 rounded-full bg-gradient-to-br from-teal-400 to-cyan-400 flex items-center justify-center text-white font-semibold text-sm shadow-md shadow-cyan-500/30">4</div>
                    <div>
                      <p className="font-medium text-slate-900 dark:text-white text-sm">Ready!</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Ask questions about your docs</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  );
}
