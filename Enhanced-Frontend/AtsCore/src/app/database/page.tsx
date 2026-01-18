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
  Loader2,
  Activity,
  HardDrive,
  Layers,
  Trash2,
} from "lucide-react";
import { useToast } from "@/components/ui/toast";

export default function DatabasePage() {
  const [status, setStatus] = React.useState<DatabaseStatus | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = React.useState(false);
  const [confirmText, setConfirmText] = React.useState("");
  const [deleting, setDeleting] = React.useState(false);
  const { show } = useToast();

  const loadStatus = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiService.getDatabaseStatus();
      console.log("Database status loaded:", {
        current_database: data.current_database,
        index_name: data.index_name,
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

  React.useEffect(() => {
    if (error) {
      show({ title: "Error", description: error, type: "error" });
      setError(null);
    }
  }, [error, show]);

  const handleDeleteChunks = async () => {
    if (confirmText.trim().toLowerCase() !== "qdrant") {
      setError("Type 'qdrant' to confirm deletion");
      return;
    }

    setDeleting(true);
    setError(null);
    try {
      const resp = await apiService.clearIndex("qdrant", confirmText);
      show({
        title: "Database Cleared",
        description: `Successfully deleted ${resp.deleted} vectors from the database`,
        type: "success",
      });
      await loadStatus();
      setConfirmingDelete(false);
      setConfirmText("");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to clear database";
      setError(message);
      show({
        title: "Failed to clear database",
        description: message,
        type: "error",
      });
    } finally {
      setDeleting(false);
    }
  };

  return (
    <Layout>
      <div className="container mx-auto p-6 max-w-4xl">
        {/* Header */}
        <div className="mb-8 animate-fade-in-up">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                Vector Database
              </h1>
              <p className="text-slate-600 dark:text-slate-400 mt-2">
                Manage your Qdrant vector database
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

        {/* Database Status Card */}
        {status && (
          <Card
            className="p-6 mb-6 animate-fade-in-up"
            style={{ animationDelay: "0.1s" }}
          >
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100 flex items-center">
                <Database className="h-5 w-5 mr-2 text-green-600" />
                Qdrant Database
              </h2>
              <Badge className="bg-green-100 text-green-700 dark:bg-green-950/30 dark:text-green-300">
                <CheckCircle className="h-3 w-3 mr-1" />
                Active
              </Badge>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Collection Name
                </p>
                <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {status.index_name}
                </p>
              </div>
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Total Vectors
                </p>
                <p className="text-2xl font-bold text-green-600">
                  {status.stats.total_vector_count.toLocaleString()}
                </p>
              </div>
              <div className="space-y-2">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Dimensions
                </p>
                <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {status.stats.dimension}
                </p>
              </div>
            </div>

            {status.stats.index_fullness !== undefined && (
              <div className="mt-6 pt-6 border-t border-slate-200 dark:border-slate-700">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 rounded-lg bg-blue-100 dark:bg-blue-950/30 flex items-center justify-center">
                    <HardDrive className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                  </div>
                  <div>
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                      Storage Usage
                    </p>
                    <p className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                      {(status.stats.index_fullness * 100).toFixed(2)}%
                    </p>
                  </div>
                </div>
              </div>
            )}
          </Card>
        )}

        {/* Delete Database Card */}
        <Card
          className="p-6 mb-6 border-red-200 dark:border-red-800 animate-fade-in-up"
          style={{ animationDelay: "0.2s" }}
        >
          <div className="flex items-start space-x-4">
            <div className="w-12 h-12 rounded-lg bg-red-100 dark:bg-red-950/30 flex items-center justify-center flex-shrink-0">
              <Trash2 className="h-6 w-6 text-red-600 dark:text-red-400" />
            </div>
            <div className="flex-1">
              <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100 mb-2">
                Clear Database
              </h3>
              <p className="text-sm text-slate-600 dark:text-slate-400 mb-4">
                Delete all vectors from the database. This will remove all uploaded documents and their embeddings. This action cannot be undone.
              </p>

              {!confirmingDelete ? (
                <Button
                  variant="destructive"
                  onClick={() => setConfirmingDelete(true)}
                  disabled={loading || !status}
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  Clear All Data
                </Button>
              ) : (
                <div className="space-y-4">
                  <div className="p-4 bg-red-50 dark:bg-red-950/20 rounded-lg border border-red-200 dark:border-red-800">
                    <p className="text-sm text-red-700 dark:text-red-300 font-medium mb-2">
                      Are you sure? This will permanently delete {status?.stats.total_vector_count.toLocaleString()} vectors.
                    </p>
                    <p className="text-sm text-red-600 dark:text-red-400">
                      Type <span className="font-mono font-bold">qdrant</span> to confirm:
                    </p>
                  </div>
                  <input
                    type="text"
                    className="w-full rounded-md border border-red-300 dark:border-red-700 px-3 py-2 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-red-500"
                    placeholder="Type 'qdrant' to confirm"
                    value={confirmText}
                    onChange={(e) => setConfirmText(e.target.value)}
                  />
                  <div className="flex space-x-3">
                    <Button
                      variant="destructive"
                      onClick={handleDeleteChunks}
                      disabled={deleting || confirmText.toLowerCase() !== "qdrant"}
                    >
                      {deleting ? (
                        <>
                          <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                          Deleting...
                        </>
                      ) : (
                        <>
                          <Trash2 className="h-4 w-4 mr-2" />
                          Confirm Delete
                        </>
                      )}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => {
                        setConfirmingDelete(false);
                        setConfirmText("");
                      }}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </Card>

        {/* Info Card */}
        <Card
          className="p-6 bg-gradient-to-r from-green-50 to-emerald-50 dark:from-green-950/30 dark:to-emerald-950/30 border-green-200 dark:border-green-800 animate-fade-in-up"
          style={{ animationDelay: "0.3s" }}
        >
          <div className="flex items-start space-x-3">
            <div className="w-10 h-10 rounded-lg bg-green-100 dark:bg-green-900/30 flex items-center justify-center flex-shrink-0">
              <Activity className="h-5 w-5 text-green-600 dark:text-green-400" />
            </div>
            <div>
              <h3 className="font-semibold text-green-900 dark:text-green-100 mb-2">
                About Qdrant
              </h3>
              <p className="text-sm text-green-800 dark:text-green-200">
                Qdrant is a high-performance vector database that stores document embeddings for semantic search.
                When you upload documents, they are converted to vectors and stored here.
                The chatbot uses these vectors to find relevant information when answering questions.
              </p>
            </div>
          </div>
        </Card>
      </div>
    </Layout>
  );
}
