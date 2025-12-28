"use client";

import React, { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { useIsAdmin, useAuth } from "@/contexts/AuthContext";
import { apiService } from "@/services/api";
import { Layout } from "@/components/layout/layout";
import { LogsStatsCards } from "@/components/logs/LogsStatsCards";
import { LogsFilters } from "@/components/logs/LogsFilters";
import { LogsTable } from "@/components/logs/LogsTable";
import { LogDetailModal } from "@/components/logs/LogDetailModal";
import { ChevronLeft, ChevronRight, FileText, Database } from "lucide-react";
import { Button } from "@/components/ui/button";
import type {
  QueryLog,
  QueryLogsStats,
  QueryLogPagination,
  AuthUser,
} from "@/types";

export default function QueryLogsPage() {
  const isAdmin = useIsAdmin();
  const { user } = useAuth();
  const router = useRouter();

  // State
  const [logs, setLogs] = useState<QueryLog[]>([]);
  const [stats, setStats] = useState<QueryLogsStats | null>(null);
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [selectedLog, setSelectedLog] = useState<QueryLog | null>(null);
  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [error, setError] = useState("");
  const [relDb, setRelDb] = useState<{ name?: string | null; status?: string | null; type?: string | null } | null>(null);
  
  // Refs to prevent duplicate calls
  const statsFetchedRef = useRef(false);
  const logsFetchedRef = useRef<string>("");
  const isFetchingRef = useRef(false);

  // Pagination state
  const [pagination, setPagination] = useState<QueryLogPagination>({
    page: 1,
    per_page: 20,
    total_count: 0,
    total_pages: 0,
    has_next: false,
    has_prev: false,
  });

  // Filter state
  const [filters, setFilters] = useState({
    user_id: null as number | null,
    question_type: "",
    search: "",
    start_date: null as string | null,
    end_date: null as string | null,
  });

  // Sorting state
  const [sorting, setSorting] = useState({
    sort_by: "created_at",
    sort_order: "desc" as "asc" | "desc",
  });

  // Redirect if not admin
  useEffect(() => {
    if (!isAdmin) {
      router.push("/dashboard");
    }
  }, [isAdmin, router]);

  // Fetch users for filter dropdown
  useEffect(() => {
    if (isAdmin) {
      fetchUsers();
    }
  }, [isAdmin]);

  // Fetch relational DB info for display (non-sensitive)
  useEffect(() => {
    const fetchRelDb = async () => {
      try {
        const result = await apiService.getSystemConfiguration();
        if (result.success && (result.data?.config?.database as any)?.relational) {
          const r = (result.data as any).config.database.relational;
          setRelDb({ name: r.database_name, status: r.status, type: r.type });
        }
      } catch (e) {
        // non-blocking
      }
    };
    if (isAdmin) fetchRelDb();
  }, [isAdmin]);

  // Fetch stats on mount - only when user is loaded and is admin (only once)
  useEffect(() => {
    if (isAdmin && user && apiService.getAccessToken() && !statsFetchedRef.current) {
      statsFetchedRef.current = true;
      fetchStats();
    }
  }, [isAdmin, user?.id]); // Use user.id instead of user object to avoid reference changes

  // Fetch logs when filters, sorting, or pagination changes - only when user is loaded and is admin
  useEffect(() => {
    if (isAdmin && user && apiService.getAccessToken() && !isFetchingRef.current) {
      // Create a unique key for this combination of parameters
      const logsKey = `${pagination.page}-${pagination.per_page}-${sorting.sort_by}-${sorting.sort_order}-${filters.user_id}-${filters.question_type}-${filters.search}-${filters.start_date}-${filters.end_date}`;
      
      // Only fetch if this combination hasn't been fetched yet and we're not already fetching
      if (logsFetchedRef.current !== logsKey) {
        logsFetchedRef.current = logsKey;
        fetchLogs();
      }
    }
  }, [pagination.page, pagination.per_page, sorting.sort_by, sorting.sort_order, filters.user_id, filters.question_type, filters.search, filters.start_date, filters.end_date, isAdmin, user?.id]); // Use user.id instead of user object

  const fetchUsers = async () => {
    try {
      const result = await apiService.listUsers(1, 100); // Get all users for filter
      if (result.success && result.data) {
        setUsers(result.data.users);
      }
    } catch (err) {
      console.error("Failed to fetch users:", err);
    }
  };

  const fetchStats = async () => {
    setStatsLoading(true);
    try {
      const result = await apiService.getQueryLogsStats();
      if (result.success && result.data) {
        setStats(result.data);
        setError(""); // Clear error on success
      } else {
        setError(result.error || "Failed to load stats");
      }
    } catch (err) {
      setError("Failed to load stats");
    } finally {
      setStatsLoading(false);
    }
  };

  const fetchLogs = async () => {
    // Prevent multiple simultaneous calls
    if (isFetchingRef.current) {
      return;
    }
    
    isFetchingRef.current = true;
    setLoading(true);
    setError("");

    try {
      const params: any = {
        page: pagination.page,
        per_page: pagination.per_page,
        sort_by: sorting.sort_by,
        sort_order: sorting.sort_order,
      };

      // Add filters if present
      if (filters.user_id) params.user_id = filters.user_id;
      if (filters.question_type) params.question_type = filters.question_type;
      if (filters.search) params.search = filters.search;
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;

      const result = await apiService.getQueryLogs(params);

      if (result.success && result.data) {
        setLogs(result.data.logs);
        setPagination(result.data.pagination);
        setError(""); // Clear error on success
      } else {
        setError(result.error || "Failed to load query logs");
      }
    } catch (err) {
      setError("Failed to load query logs");
    } finally {
      setLoading(false);
      isFetchingRef.current = false;
    }
  };

  const handleApplyFilters = () => {
    // Reset to page 1 and clear the fetch cache to trigger useEffect
    setPagination(prev => ({ ...prev, page: 1 }));
    logsFetchedRef.current = ""; // Clear cache to allow useEffect to run
    // Don't call fetchLogs() directly - let useEffect handle it to avoid race condition
  };

  const handleClearFilters = () => {
    setFilters({
      user_id: null,
      question_type: "",
      search: "",
      start_date: null,
      end_date: null,
    });
    setPagination(prev => ({ ...prev, page: 1 }));
    logsFetchedRef.current = ""; // Clear cache to allow useEffect to run
    // Don't call fetchLogs() directly - let useEffect handle it to avoid race condition
  };

  const handleViewDetails = (log: QueryLog) => {
    setSelectedLog(log);
    setDetailModalOpen(true);
  };

  const handlePageChange = (newPage: number) => {
    setPagination({ ...pagination, page: newPage });
  };

  const handlePerPageChange = (newPerPage: number) => {
    setPagination({ ...pagination, per_page: newPerPage, page: 1 });
  };

  if (!isAdmin) return null;

  return (
    <Layout>
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          {/* Header */}
          <div className="mb-8">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center">
                <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-teal-400 via-cyan-400 to-sky-400 flex items-center justify-center mr-4 shadow-lg shadow-cyan-500/30">
                  <FileText className="h-6 w-6 text-white" />
                </div>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Query Logs</h1>
              </div>
              {relDb && (
                <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm ring-1 ring-cyan-200/60 dark:ring-slate-700">
                  <Database className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
                  <span className="text-sm text-slate-800 dark:text-slate-200 font-medium">
                    {relDb.name || "database"}
                  </span>
                  <span className={`text-xs px-2 py-0.5 rounded-full ${relDb.status === 'connected' ? 'bg-gradient-to-r from-teal-400 to-cyan-400 text-white shadow-md shadow-cyan-500/30' : 'bg-slate-500 text-white'}`}>
                    {relDb.status || 'unknown'}
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* Error Message */}
          {error && (
            <div className="mb-6 p-4 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800">
              <p className="text-sm text-red-600 dark:text-red-400">{error}</p>
            </div>
          )}

          {/* Stats Cards */}
          <LogsStatsCards stats={stats} loading={statsLoading} />

          {/* Filters */}
          <LogsFilters
            users={users}
            filters={filters}
            sorting={sorting}
            onFilterChange={setFilters}
            onSortingChange={setSorting}
            onApply={handleApplyFilters}
            onClear={handleClearFilters}
          />

          {/* Results Info */}
          <div className="mb-4 flex justify-between items-center">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Showing{" "}
              {logs.length > 0
                ? (pagination.page - 1) * pagination.per_page + 1
                : 0}{" "}
              -{" "}
              {Math.min(
                pagination.page * pagination.per_page,
                pagination.total_count
              )}{" "}
              of {pagination.total_count} results
            </p>
          </div>

          {/* Table */}
          <LogsTable
            logs={logs}
            loading={loading}
            onViewDetails={handleViewDetails}
          />

          {/* Pagination */}
          <div className="mt-6 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Button
                onClick={() => handlePageChange(pagination.page - 1)}
                disabled={!pagination.has_prev || loading}
                variant="outline"
                size="sm"
              >
                <ChevronLeft className="h-4 w-4 mr-1" />
                Previous
              </Button>
              <span className="text-sm text-slate-600 dark:text-slate-400 px-4">
                Page {pagination.page} of {pagination.total_pages}
              </span>
              <Button
                onClick={() => handlePageChange(pagination.page + 1)}
                disabled={!pagination.has_next || loading}
                variant="outline"
                size="sm"
              >
                Next
                <ChevronRight className="h-4 w-4 ml-1" />
              </Button>
            </div>
            <select
              value={pagination.per_page}
              onChange={(e) => handlePerPageChange(Number(e.target.value))}
              className="h-9 px-3 rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="10">10 per page</option>
              <option value="20">20 per page</option>
              <option value="50">50 per page</option>
              <option value="100">100 per page</option>
            </select>
          </div>
        </div>
      </div>

      {/* Detail Modal */}
      <LogDetailModal
        log={selectedLog}
        open={detailModalOpen}
        onClose={() => setDetailModalOpen(false)}
      />
    </Layout>
  );
}
