"use client";

import * as React from "react";
import { Layout } from "@/components/layout/layout";
import { apiService, DatabaseStatus } from "@/services/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Database,
  RefreshCw,
  CheckCircle,
  XCircle,
  Loader2,
  Activity,
  HardDrive,
  Layers,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useToast } from "@/components/ui/toast";
import { SUPPORTED_DATABASES, type DatabaseType } from "@/config/api";

const DATABASE_INFO = {
  pinecone: {
    name: "Pinecone",
    description: "Serverless vector database with high performance",
    color: "blue",
  },
  qdrant: {
    name: "Qdrant",
    description: "Open-source vector database for similarity search",
    color: "green",
  },
  azure: {
    name: "Azure Cognitive Search",
    description: "Microsoft's AI-powered search service",
    color: "indigo",
  },
};

export default function DatabasePage() {
  const [status, setStatus] = React.useState<DatabaseStatus | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [switching, setSwitching] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const loadStatus = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiService.getDatabaseStatus();
      console.log("Database status loaded:", {
        current_database: data.current_database,
        index_name: data.index_name,
        available: data.available_databases,
        vector_count: data.stats.total_vector_count,
      });
      setStatus(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load database status"
      );
      console.error("Failed to load database status:", err);
    } finally {
      setLoading(false);
    }
  };

  React.useEffect(() => {
    loadStatus();
  }, []);

  const handleSwitchDatabase = async (database: DatabaseType) => {
    // Don't switch if already on this database
    if (status?.current_database === database) {
      console.log("Already using this database");
      return;
    }

    setSwitching(true);
    setError(null);
    try {
      const response = await apiService.switchDatabase(database);
      console.log("Switch response:", response);

      // Reload status to get updated database info
      await loadStatus();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to switch database"
      );
      console.error("Failed to switch database:", err);
    } finally {
      setSwitching(false);
    }
  };

  // Delete chunks (clear index) handling
  const [confirmingDb, setConfirmingDb] = React.useState<string | null>(null);
  const [confirmText, setConfirmText] = React.useState<string>("");
  const [deletingDb, setDeletingDb] = React.useState<string | null>(null);
  const { show } = useToast();

  // Show errors as toasts instead of rendering an error card
  React.useEffect(() => {
    if (error) {
      show({ title: "Error", description: error, type: "error" });
      // Clear the error after showing it so it doesn't re-trigger the toast or render anywhere
      setError(null);
    }
  }, [error, show]);

  const handleDeleteChunks = async (database: DatabaseType) => {
    // Expect the user to type the exact database name to confirm
    if (confirmText.trim().toLowerCase() !== database.toLowerCase()) {
      setError(`Confirmation text must exactly match '${database}'`);
      return;
    }

    setDeletingDb(database);
    setError(null);
    try {
      const resp = await apiService.clearIndex(database, confirmText);
      // Show a toast notification with the deleted count
      show({
        title: "Chunks deleted",
        description: `Deleted ${resp.deleted} records from ${database}`,
        type: "success",
      });
      // Reload status to reflect changes
      await loadStatus();
      // Reset confirmation UI
      setConfirmingDb(null);
      setConfirmText("");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to delete chunks";
      setError(message);
      console.error("Failed to clear index:", err);
      show({
        title: "Failed to delete chunks",
        description: message,
        type: "error",
      });
    } finally {
      setDeletingDb(null);
    }
  };

  return (
    <Layout>
      <div className="container mx-auto p-6 max-w-6xl">
        {/* Header */}
        <div className="mb-8 animate-fade-in-up">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                Database Management
              </h1>
              <p className="text-slate-600 dark:text-slate-400 mt-2">
                Monitor and switch between vector databases
              </p>
            </div>
            <Button onClick={loadStatus} disabled={loading} variant="outline">
              {loading ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <RefreshCw className="h-4 w-4 mr-2" />
              )}
              Refresh
            </Button>
          </div>
        </div>

        {/* Errors are shown as toasts via useToast(); no inline error card */}

        {/* Current Database Status */}
        {status && (
          <Card
            className="p-6 mb-6 animate-fade-in-up"
            style={{ animationDelay: "0.1s" }}
          >
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100 flex items-center">
                <Activity className="h-5 w-5 mr-2 text-primary" />
                Current Database
              </h2>
              <Badge className="bg-green-100 text-green-700 dark:bg-green-950/30 dark:text-green-300">
                <CheckCircle className="h-3 w-3 mr-1" />
                Active
              </Badge>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Active Database
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-slate-100 capitalize">
                  {status.current_database}
                </p>
              </div>
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Index Name
                </p>
                <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {status.index_name}
                </p>
              </div>
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Vector Count
                </p>
                <p className="text-2xl font-bold text-primary">
                  {status.stats.total_vector_count.toLocaleString()}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mt-6 pt-6 border-t border-slate-200 dark:border-slate-700">
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-blue-100 to-cyan-100 dark:from-blue-950/30 dark:to-cyan-950/30 flex items-center justify-center animate-pulse">
                  <Layers className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                </div>
                <div>
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    Dimensions
                  </p>
                  <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                    {status.stats.dimension}
                  </p>
                </div>
              </div>
              {status.stats.index_fullness !== undefined && (
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 rounded-lg bg-blue-100 dark:bg-blue-950/30 flex items-center justify-center">
                    <HardDrive className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                  </div>
                  <div>
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                      Index Fullness
                    </p>
                    <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                      {(status.stats.index_fullness * 100).toFixed(2)}%
                    </p>
                  </div>
                </div>
              )}
            </div>
          </Card>
        )}

        {/* Available Databases */}
        <div
          className="mb-6 animate-fade-in-up"
          style={{ animationDelay: "0.2s" }}
        >
          <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100 mb-4">
            Available Databases
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {SUPPORTED_DATABASES.map((db) => {
              const info = DATABASE_INFO[db];
              // Use current_database to check which database is active (from Flask API)
              const isCurrent = status?.current_database === db;
              const isAvailable = status?.available_databases.includes(db);

              return (
                <Card
                  key={db}
                  className={cn(
                    "p-6 transition-all duration-200 cursor-pointer hover:shadow-lg",
                    isCurrent && "border-primary border-2 bg-primary/5",
                    !isCurrent && "hover:border-primary/50"
                  )}
                  onClick={() => !isCurrent && handleSwitchDatabase(db)}
                >
                  <div className="flex items-start justify-between mb-4">
                    <div
                      className={cn(
                        "w-12 h-12 rounded-lg flex items-center justify-center",
                        info.color === "blue" &&
                          "bg-blue-100 dark:bg-blue-950/30",
                        info.color === "green" &&
                          "bg-green-100 dark:bg-green-950/30",
                        info.color === "indigo" &&
                          "bg-indigo-100 dark:bg-indigo-950/30"
                      )}
                    >
                      <Database
                        className={cn(
                          "h-6 w-6",
                          info.color === "blue" &&
                            "text-blue-600 dark:text-blue-400",
                          info.color === "green" &&
                            "text-green-600 dark:text-green-400",
                          info.color === "indigo" &&
                            "text-indigo-600 dark:text-indigo-400"
                        )}
                      />
                    </div>
                    {isCurrent && (
                      <Badge className="bg-primary text-white">
                        <CheckCircle className="h-3 w-3 mr-1" />
                        Active
                      </Badge>
                    )}
                  </div>

                  <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100 mb-2">
                    {info.name}
                  </h3>
                  <p className="text-sm text-slate-600 dark:text-slate-400 mb-4">
                    {info.description}
                  </p>

                  {!isCurrent && (
                    <Button
                      className="w-full"
                      variant={isAvailable ? "default" : "outline"}
                      disabled={switching || !isAvailable}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleSwitchDatabase(db);
                      }}
                    >
                      {switching ? (
                        <>
                          <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                          Switching...
                        </>
                      ) : (
                        <>Switch to {info.name}</>
                      )}
                    </Button>
                  )}

                  {/* Delete Chunks - show only on the currently active database card */}
                  {isCurrent && (
                    <div className="mt-3">
                      <Button
                        variant="destructive"
                        className="w-full mt-2"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmingDb(db);
                          setConfirmText("");
                        }}
                        disabled={!isAvailable}
                      >
                        Delete Chunks
                      </Button>
                    </div>
                  )}

                  {isCurrent && (
                    <div className="flex items-center justify-center py-2 text-sm text-primary font-medium">
                      <CheckCircle className="h-4 w-4 mr-2" />
                      Currently Active
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        </div>

        {/* Confirmation Card (separate) */}
        {confirmingDb && (
          <Card className="p-6 mb-6 animate-fade-in-up max-w-3xl mx-auto" style={{ animationDelay: "0.25s" }}>
            <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100 mb-2">Confirm Delete Chunks</h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 mb-4">To permanently delete all chunks for <span className="font-mono">{confirmingDb}</span>, type the database name below and click <span className="font-medium">Delete Chunks</span>. This action cannot be undone.</p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
              <input
                className="col-span-2 rounded-md border px-3 py-2 bg-background"
                placeholder={`Type ${confirmingDb} to confirm`}
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
              />

              <div className="flex space-x-2">
                <Button
                  variant="destructive"
                  onClick={() => handleDeleteChunks(confirmingDb as DatabaseType)}
                  disabled={deletingDb !== null}
                  loading={deletingDb === confirmingDb}
                >
                  {deletingDb === confirmingDb ? "Deleting..." : "Delete Chunks"}
                </Button>
                <Button
                  variant="outline"
                  onClick={() => {
                    setConfirmingDb(null);
                    setConfirmText("");
                  }}
                >
                  Cancel
                </Button>
              </div>
            </div>
          </Card>
        )}

        {/* Info Card */}
        <Card
          className="p-6 bg-gradient-to-r from-blue-50 to-cyan-50 dark:from-blue-950/30 dark:to-cyan-950/30 border-blue-200 dark:border-blue-800 animate-fade-in-up hover:shadow-xl transition-all duration-300"
          style={{ animationDelay: "0.3s" }}
        >
          <div className="flex items-start space-x-3">
            <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-blue-100 to-cyan-100 dark:from-blue-900/30 dark:to-cyan-900/30 flex items-center justify-center flex-shrink-0 animate-pulse">
              <Activity className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            </div>
            <div>
              <h3 className="font-semibold text-blue-900 dark:text-blue-100 mb-2">
                About Database Switching
              </h3>
              <p className="text-sm text-blue-800 dark:text-blue-200">
                You can switch between different vector databases at runtime
                without restarting the server. Each database maintains its own
                indexes and vectors. Make sure to ingest documents into each
                database before switching for optimal performance.
              </p>
            </div>
          </div>
        </Card>
      </div>
    </Layout>
  );
}
