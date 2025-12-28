"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { useIsAdmin } from "@/contexts/AuthContext";
import { apiService } from "@/services/api";
import { Layout } from "@/components/layout/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  Loader2,
  Search,
  Users,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
  Ban,
  CheckCircle,
  RotateCcw,
  Mail,
  Plus,
  X,
  Trash2,
} from "lucide-react";
import type { AuthUser, Invitation } from "@/types";

type Tab = "users" | "invitations";

interface ConfirmDialogState {
  open: boolean;
  title: string;
  description: string;
  variant: "default" | "danger" | "warning" | "success";
  requiresInput?: { placeholder: string; expectedValue: string };
  onConfirm: () => void;
}

// Tab Button Component
const TabButton = React.forwardRef<
  HTMLButtonElement,
  {
    tab: Tab;
    activeTab: Tab;
    icon: any;
    label: string;
    count: number;
    onClick: () => void;
  }
>(({ tab, activeTab, icon: Icon, label, count, onClick }, ref) => (
  <button
    ref={ref}
    onClick={onClick}
    className={`px-6 py-3 font-medium text-sm transition-colors duration-200 relative ${
      activeTab === tab
        ? "text-cyan-600 dark:text-cyan-400"
        : "text-slate-600 dark:text-slate-400 hover:text-cyan-500 dark:hover:text-cyan-300"
    }`}
  >
    <div className="flex items-center gap-2">
      <Icon className="h-4 w-4" />
      {label}
      <Badge
        variant="secondary"
        className={`ml-1 ${
          activeTab === tab
            ? 'bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 text-white font-bold shadow-md shadow-cyan-500/30'
            : 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-200 font-semibold'
        } transition-all duration-300`}
      >
        {count}
      </Badge>
    </div>
  </button>
));
TabButton.displayName = "TabButton";

// Tab Content Wrapper
const TabContent = React.memo(
  ({
    children,
    isTransitioning,
  }: {
    children: React.ReactNode;
    isTransitioning: boolean;
  }) => (
    <div
      className={`transition-all duration-300 ease-out ${
        isTransitioning
          ? "opacity-0 translate-y-2 scale-[0.98]"
          : "opacity-100 translate-y-0 scale-100"
      }`}
      style={{ transformOrigin: "top center" }}
    >
      {children}
    </div>
  )
);
TabContent.displayName = "TabContent";

// Pagination Component
const Pagination = React.memo(
  ({
    page,
    totalPages,
    onPageChange,
    perPage,
    onPerPageChange,
    loading,
  }: {
    page: number;
    totalPages: number;
    onPageChange: (page: number) => void;
    perPage: number;
    onPerPageChange: (perPage: number) => void;
    loading: boolean;
  }) => (
    <div className="mt-6 flex items-center justify-between">
      <div className="flex items-center gap-2">
        <Button
          onClick={() => onPageChange(page - 1)}
          disabled={page === 1 || loading}
          variant="outline"
          size="sm"
        >
          <ChevronLeft className="h-4 w-4 mr-1" />
          Previous
        </Button>
        <span className="text-sm text-slate-600 dark:text-slate-400 px-4">
          Page {page} of {totalPages}
        </span>
        <Button
          onClick={() => onPageChange(page + 1)}
          disabled={page === totalPages || loading}
          variant="outline"
          size="sm"
        >
          Next
          <ChevronRight className="h-4 w-4 ml-1" />
        </Button>
      </div>
      <select
        value={perPage}
        onChange={(e) => {
          onPerPageChange(Number(e.target.value));
          onPageChange(1);
        }}
        className="h-9 px-3 rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
      >
        <option value="10">10 per page</option>
        <option value="20">20 per page</option>
        <option value="50">50 per page</option>
        <option value="100">100 per page</option>
      </select>
    </div>
  )
);
Pagination.displayName = "Pagination";

export default function UserManagementPage() {
  const isAdmin = useIsAdmin();
  const router = useRouter();

  const [activeTab, setActiveTab] = useState<Tab>("users");
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [invitationsLoading, setInvitationsLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [actionLoading, setActionLoading] = useState<number | null>(null);

  // Refs for tab indicator animation
  const usersTabRef = React.useRef<HTMLButtonElement>(null);
  const invitationsTabRef = React.useRef<HTMLButtonElement>(null);
  const [indicatorStyle, setIndicatorStyle] = React.useState({
    left: 0,
    width: 0,
  });

  // Confirmation dialog
  const [confirmDialog, setConfirmDialog] = useState<ConfirmDialogState>({
    open: false,
    title: "",
    description: "",
    variant: "default",
    onConfirm: () => {},
  });

  // User filters and pagination
  const [userSearch, setUserSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [userPage, setUserPage] = useState(1);
  const [userPerPage, setUserPerPage] = useState(20);
  const [userTotalPages, setUserTotalPages] = useState(1);
  const [userTotal, setUserTotal] = useState(0);

  // Invitation state and pagination
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [expiryDays, setExpiryDays] = useState(7);
  const [isCreating, setIsCreating] = useState(false);
  const [invitationStatusFilter, setInvitationStatusFilter] = useState("");
  const [invitationPage, setInvitationPage] = useState(1);
  const [invitationPerPage, setInvitationPerPage] = useState(20);
  const [invitationTotalPages, setInvitationTotalPages] = useState(1);
  const [invitationTotal, setInvitationTotal] = useState(0);

  // Redirect if not admin
  useEffect(() => {
    if (!isAdmin) {
      router.push("/dashboard");
    }
  }, [isAdmin, router]);

  // Update indicator position when tab changes
  useEffect(() => {
    const updateIndicator = () => {
      const tabRef = activeTab === "users" ? usersTabRef : invitationsTabRef;
      if (tabRef.current) {
        setIndicatorStyle({
          left: tabRef.current.offsetLeft,
          width: tabRef.current.offsetWidth,
        });
      }
    };

    updateIndicator();
    // Update on window resize
    window.addEventListener("resize", updateIndicator);
    return () => window.removeEventListener("resize", updateIndicator);
  }, [activeTab]);

  // Fetch counts on mount
  useEffect(() => {
    if (isAdmin) {
      fetchUserCount();
      fetchInvitationCount();
    }
  }, [isAdmin]);

  // Fetch data when tab changes or filters change
  useEffect(() => {
    if (!isAdmin) return;

    if (activeTab === "users") {
      fetchUsers();
    } else {
      fetchInvitations();
    }
  }, [
    activeTab,
    userPage,
    userPerPage,
    invitationPage,
    invitationPerPage,
    invitationStatusFilter,
    isAdmin,
  ]);

  // Helper: Fetch just the count for users
  const fetchUserCount = async () => {
    try {
      const result = await apiService.listUsers(1, 1);
      if (result.success && result.data) {
        setUserTotal(result.data.pagination.total);
      }
    } catch (err) {
      console.error("Failed to fetch user count");
    }
  };

  // Helper: Fetch just the count for invitations
  const fetchInvitationCount = async () => {
    try {
      const result = await apiService.listInvitations(1, 1);
      if (result.success && result.data) {
        setInvitationTotal(result.data.pagination.total);
      }
    } catch (err) {
      console.error("Failed to fetch invitation count");
    }
  };

  const fetchUsers = async () => {
    setUsersLoading(true);
    setError("");

    try {
      const isActiveParam =
        activeFilter === "true"
          ? true
          : activeFilter === "false"
          ? false
          : undefined;

      const result = await apiService.listUsers(
        userPage,
        userPerPage,
        userSearch || undefined,
        roleFilter || undefined,
        isActiveParam
      );

      if (result.success && result.data) {
        setUsers(result.data.users);
        setUserTotalPages(result.data.pagination.total_pages);
        setUserTotal(result.data.pagination.total);
      } else {
        setError(result.error || "Failed to load users");
      }
    } catch (err) {
      setError("Failed to load users");
    } finally {
      setUsersLoading(false);
    }
  };

  const fetchInvitations = async () => {
    setInvitationsLoading(true);
    setError("");

    try {
      const result = await apiService.listInvitations(
        invitationPage,
        invitationPerPage,
        invitationStatusFilter || undefined
      );

      if (result.success && result.data) {
        setInvitations(result.data.invitations);
        setInvitationTotalPages(result.data.pagination.total_pages);
        setInvitationTotal(result.data.pagination.total);
      } else {
        setError(result.error || "Failed to load invitations");
      }
    } catch (err) {
      setError("Failed to load invitations");
    } finally {
      setInvitationsLoading(false);
    }
  };

  const handleUserSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setUserPage(1);
    fetchUsers();
  };

  // Helper: Show confirmation dialog
  const showConfirmDialog = (config: Omit<ConfirmDialogState, "open">) => {
    setConfirmDialog({ ...config, open: true });
  };

  // Helper: Execute user action
  const executeUserAction = async (
    userId: number,
    username: string,
    action: () => Promise<any>,
    successMessage: string
  ) => {
    setActionLoading(userId);
    setError("");
    setSuccess("");

    try {
      const result = await action();
      if (result.success) {
        setSuccess(successMessage);
        fetchUsers();
        fetchUserCount(); // Update count
      } else {
        setError(result.error || "Action failed");
      }
    } catch (err) {
      setError("Action failed");
    } finally {
      setActionLoading(null);
    }
  };

  const handleDeactivateUser = (userId: number, username: string) => {
    showConfirmDialog({
      title: "Deactivate User",
      description: `Are you sure you want to deactivate user "${username}"? They will not be able to log in until reactivated.`,
      variant: "warning",
      onConfirm: () =>
        executeUserAction(
          userId,
          username,
          () => apiService.updateUserStatus(userId, false),
          `User "${username}" has been deactivated`
        ),
    });
  };

  const handleActivateUser = (userId: number, username: string) => {
    showConfirmDialog({
      title: "Activate User",
      description: `Are you sure you want to activate user "${username}"? They will be able to log in again.`,
      variant: "success",
      onConfirm: () =>
        executeUserAction(
          userId,
          username,
          () => apiService.updateUserStatus(userId, true),
          `User "${username}" has been activated`
        ),
    });
  };

  const createInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setIsCreating(true);

    try {
      const result = await apiService.createInvitation(newEmail, expiryDays);

      if (result.success && result.data) {
        const message = `Invitation sent to ${newEmail}!`;
        setSuccess(
          result.data.invitation_url
            ? `${message} URL copied to clipboard.`
            : message
        );
        setNewEmail("");
        setShowCreateForm(false);

        if (result.data.invitation_url) {
          await navigator.clipboard.writeText(result.data.invitation_url);
        }

        fetchInvitations();
        fetchInvitationCount(); // Update count
      } else {
        setError(result.error || "Failed to create invitation");
      }
    } catch (err) {
      setError("Failed to create invitation");
    } finally {
      setIsCreating(false);
    }
  };

  const cancelInvitation = (invitationId: number, email: string) => {
    showConfirmDialog({
      title: "Cancel Invitation",
      description: `Are you sure you want to cancel the invitation for "${email}"? The invitation link will no longer work.`,
      variant: "warning",
      onConfirm: async () => {
        try {
          const result = await apiService.cancelInvitation(invitationId);
          if (result.success) {
            setSuccess("Invitation cancelled successfully");
            fetchInvitations();
            fetchInvitationCount();
          } else {
            setError(result.error || "Failed to cancel invitation");
          }
        } catch (err) {
          setError("Failed to cancel invitation");
        }
      },
    });
  };

  const cleanupExpired = () => {
    showConfirmDialog({
      title: "Cleanup Expired Invitations",
      description:
        "Are you sure you want to cleanup all expired invitations? This will permanently remove all expired invitation records from the database. This action cannot be undone.",
      variant: "danger",
      onConfirm: async () => {
        try {
          const result = await apiService.cleanupInvitations();
          if (result.success) {
            setSuccess(result.message || "Expired invitations cleaned up");
            fetchInvitations();
            fetchInvitationCount();
          } else {
            setError(result.error || "Failed to cleanup invitations");
          }
        } catch (err) {
          setError("Failed to cleanup invitations");
        }
      },
    });
  };

  const getStatusColor = (status: string) => {
    const colors = {
      pending:
        "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
      accepted:
        "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
      expired: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
      cancelled:
        "bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-400",
    };
    return colors[status as keyof typeof colors] || colors.cancelled;
  };

  if (!isAdmin) return null;

  const handleTabChange = (tab: Tab) => {
    if (tab === activeTab) return;
    setIsTransitioning(true);
    setTimeout(() => {
      setActiveTab(tab);
      setTimeout(() => setIsTransitioning(false), 50);
    }, 150);
  };

  return (
    <Layout>
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          {/* Header */}
          <div className="mb-8">
            <div className="flex items-center mb-4">
              <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-teal-400 via-cyan-400 to-sky-400 flex items-center justify-center mr-4 shadow-lg shadow-cyan-500/30">
                <Users className="h-6 w-6 text-white" />
              </div>
              <div>
                <h1 className="text-3xl font-bold text-slate-900 dark:text-white">
                  User Management
                </h1>
                <p className="text-slate-600 dark:text-slate-400">
                  Manage users and invitations
                </p>
              </div>
            </div>

            {/* Tabs */}
            <div className="flex space-x-2 border-b border-slate-200 dark:border-slate-700 relative">
              <TabButton
                ref={usersTabRef}
                tab="users"
                activeTab={activeTab}
                icon={Users}
                label="Active Users"
                count={userTotal}
                onClick={() => handleTabChange("users")}
              />
              <TabButton
                ref={invitationsTabRef}
                tab="invitations"
                activeTab={activeTab}
                icon={Mail}
                label="Invitations"
                count={invitationTotal}
                onClick={() => handleTabChange("invitations")}
              />
              {/* Sliding Indicator */}
              <div
                className="absolute bottom-0 h-1 bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 rounded-full transition-all duration-300 ease-out shadow-lg shadow-cyan-500/40"
                style={{
                  left: `${indicatorStyle.left}px`,
                  width: `${indicatorStyle.width}px`,
                }}
              />
            </div>
          </div>

          {/* Messages */}
          {success && (
            <div className="mb-6 p-4 rounded-lg bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800">
              <div className="flex items-center">
                <CheckCircle className="h-5 w-5 text-green-600 dark:text-green-400 mr-2" />
                <p className="text-sm text-green-600 dark:text-green-400">
                  {success}
                </p>
              </div>
            </div>
          )}

          {error && (
            <div className="mb-6 p-4 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800">
              <div className="flex items-center">
                <AlertCircle className="h-5 w-5 text-red-600 dark:text-red-400 mr-2" />
                <p className="text-sm text-red-600 dark:text-red-400">
                  {error}
                </p>
              </div>
            </div>
          )}

          {/* Users Tab */}
          {activeTab === "users" && (
            <TabContent isTransitioning={isTransitioning}>
              {/* Filters */}
              <Card className="p-6 mb-6 bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                <form onSubmit={handleUserSearch}>
                  <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                    <div className="md:col-span-2">
                      <div className="relative">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
                        <Input
                          type="text"
                          placeholder="Search by username or email..."
                          value={userSearch}
                          onChange={(e) => setUserSearch(e.target.value)}
                          className="pl-10 bg-slate-50 dark:bg-slate-900"
                        />
                      </div>
                    </div>
                    <select
                      value={roleFilter}
                      onChange={(e) => setRoleFilter(e.target.value)}
                      className="h-10 px-3 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="">All Roles</option>
                      <option value="admin">Admin</option>
                      <option value="user">User</option>
                    </select>
                    <select
                      value={activeFilter}
                      onChange={(e) => setActiveFilter(e.target.value)}
                      className="h-10 px-3 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="">All Status</option>
                      <option value="true">Active</option>
                      <option value="false">Inactive</option>
                    </select>
                  </div>
                  <div className="mt-4 flex justify-between items-center">
                    <Button
                      type="submit"
                      className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                    >
                      <Search className="h-4 w-4 mr-2" />
                      Search
                    </Button>
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                      Showing {users.length} of {userTotal} users
                    </p>
                  </div>
                </form>
              </Card>

              {/* Table */}
              {usersLoading ? (
                <div className="flex justify-center items-center py-12">
                  <Loader2 className="h-8 w-8 animate-spin text-slate-600" />
                </div>
              ) : (
                <Card className="overflow-hidden bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead className="bg-slate-50 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-700">
                        <tr>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            ID
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Username
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Email
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Role
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Status
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Created
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Last Login
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Actions
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                        {users.map((user) => (
                          <tr
                            key={user.id}
                            className="hover:bg-slate-50 dark:hover:bg-slate-900/50 transition-colors"
                          >
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-900 dark:text-white">
                              {user.id}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-slate-900 dark:text-white">
                              {user.username}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {user.email}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap">
                              <Badge
                                className={
                                  user.role === "admin"
                                    ? "bg-slate-900 text-white dark:bg-slate-700"
                                    : "bg-slate-600 text-white dark:bg-slate-600/80"
                                }
                              >
                                {user.role === "admin" ? "Admin" : "User"}
                              </Badge>
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap">
                              <Badge
                                className={
                                  user.is_active
                                    ? "bg-green-600 text-white dark:bg-green-600/80"
                                    : "bg-slate-500 text-white dark:bg-slate-600"
                                }
                              >
                                {user.is_active ? "Active" : "Inactive"}
                              </Badge>
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {user.created_at
                                ? new Date(user.created_at).toLocaleDateString()
                                : "-"}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {user.last_login
                                ? new Date(user.last_login).toLocaleDateString()
                                : "Never"}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm">
                              {user.is_active ? (
                                <Button
                                  onClick={() =>
                                    handleDeactivateUser(user.id, user.username)
                                  }
                                  disabled={actionLoading === user.id}
                                  variant="outline"
                                  size="sm"
                                  className="border-orange-300 text-orange-600 hover:bg-orange-50 dark:border-orange-700 dark:text-orange-400"
                                >
                                  {actionLoading === user.id ? (
                                    <Loader2 className="h-3 w-3 mr-1 animate-spin" />
                                  ) : (
                                    <Ban className="h-3 w-3 mr-1" />
                                  )}
                                  Deactivate
                                </Button>
                              ) : (
                                <Button
                                  onClick={() =>
                                    handleActivateUser(user.id, user.username)
                                  }
                                  disabled={actionLoading === user.id}
                                  variant="outline"
                                  size="sm"
                                  className="border-green-300 text-green-600 hover:bg-green-50 dark:border-green-700 dark:text-green-400"
                                >
                                  {actionLoading === user.id ? (
                                    <Loader2 className="h-3 w-3 mr-1 animate-spin" />
                                  ) : (
                                    <RotateCcw className="h-3 w-3 mr-1" />
                                  )}
                                  Activate
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {users.length === 0 && (
                      <div className="text-center py-12">
                        <p className="text-slate-600 dark:text-slate-400">
                          No users found
                        </p>
                      </div>
                    )}
                  </div>
                </Card>
              )}

              <Pagination
                page={userPage}
                totalPages={userTotalPages}
                onPageChange={setUserPage}
                perPage={userPerPage}
                onPerPageChange={setUserPerPage}
                loading={usersLoading}
              />
            </TabContent>
          )}

          {/* Invitations Tab */}
          {activeTab === "invitations" && (
            <TabContent isTransitioning={isTransitioning}>
              <div className="mb-6 flex justify-between items-center">
                <Button
                  onClick={() => setShowCreateForm(!showCreateForm)}
                  className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                >
                  <Plus className="h-4 w-4 mr-2" />
                  Invite New User
                </Button>
                <Button onClick={cleanupExpired} variant="outline">
                  <Trash2 className="h-4 w-4 mr-2" />
                  Cleanup Expired
                </Button>
              </div>

              {showCreateForm && (
                <Card className="p-6 mb-6 bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
                      Invite New User
                    </h3>
                    <button
                      onClick={() => setShowCreateForm(false)}
                      className="text-slate-400 hover:text-slate-600"
                    >
                      <X className="h-5 w-5" />
                    </button>
                  </div>
                  <form onSubmit={createInvitation} className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
                        Email Address *
                      </label>
                      <Input
                        type="email"
                        value={newEmail}
                        onChange={(e) => setNewEmail(e.target.value)}
                        required
                        placeholder="user@example.com"
                        className="bg-slate-50 dark:bg-slate-900"
                        disabled={isCreating}
                      />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
                        Expires In (days)
                      </label>
                      <Input
                        type="number"
                        value={expiryDays}
                        onChange={(e) => setExpiryDays(Number(e.target.value))}
                        min="1"
                        max="30"
                        className="bg-slate-50 dark:bg-slate-900"
                        disabled={isCreating}
                      />
                    </div>
                    <div className="flex gap-3">
                      <Button
                        type="submit"
                        disabled={isCreating}
                        className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30"
                      >
                        {isCreating ? (
                          <>
                            <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                            Sending...
                          </>
                        ) : (
                          <>
                            <Mail className="h-4 w-4 mr-2" />
                            Send Invitation
                          </>
                        )}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setShowCreateForm(false)}
                        disabled={isCreating}
                      >
                        Cancel
                      </Button>
                    </div>
                  </form>
                </Card>
              )}

              <Card className="p-4 mb-6 bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-4">
                    <label className="text-sm font-medium text-slate-700 dark:text-slate-300">
                      Filter by Status:
                    </label>
                    <select
                      value={invitationStatusFilter}
                      onChange={(e) => {
                        setInvitationStatusFilter(e.target.value);
                        setInvitationPage(1);
                      }}
                      className="h-9 px-3 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-slate-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="">All Status</option>
                      <option value="pending">Pending</option>
                      <option value="accepted">Accepted</option>
                      <option value="expired">Expired</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                  </div>
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    Showing {invitations.length} of {invitationTotal}{" "}
                    invitations
                  </p>
                </div>
              </Card>

              {invitationsLoading ? (
                <div className="flex justify-center items-center py-12">
                  <Loader2 className="h-8 w-8 animate-spin text-slate-600" />
                </div>
              ) : (
                <Card className="overflow-hidden bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead className="bg-slate-50 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-700">
                        <tr>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            ID
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Email
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Status
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Created
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Expires
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Accepted
                          </th>
                          <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase">
                            Actions
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                        {invitations.map((inv) => (
                          <tr
                            key={inv.id}
                            className="hover:bg-slate-50 dark:hover:bg-slate-900/50 transition-colors"
                          >
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-900 dark:text-white">
                              {inv.id}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-slate-900 dark:text-white">
                              {inv.email}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap">
                              <Badge className={getStatusColor(inv.status)}>
                                {inv.status}
                              </Badge>
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {new Date(inv.created_at).toLocaleDateString()}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {new Date(inv.expires_at).toLocaleDateString()}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-600 dark:text-slate-400">
                              {inv.accepted_at
                                ? new Date(inv.accepted_at).toLocaleDateString()
                                : "-"}
                            </td>
                            <td className="px-6 py-4 whitespace-nowrap text-sm">
                              {inv.status === "pending" && (
                                <Button
                                  onClick={() =>
                                    cancelInvitation(inv.id, inv.email)
                                  }
                                  variant="outline"
                                  size="sm"
                                  className="border-red-300 text-red-600 hover:bg-red-50 dark:border-red-700 dark:text-red-400"
                                >
                                  <X className="h-3 w-3 mr-1" />
                                  Cancel
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {invitations.length === 0 && (
                      <div className="text-center py-12">
                        <p className="text-slate-600 dark:text-slate-400">
                          No invitations found
                        </p>
                      </div>
                    )}
                  </div>
                </Card>
              )}

              <Pagination
                page={invitationPage}
                totalPages={invitationTotalPages}
                onPageChange={setInvitationPage}
                perPage={invitationPerPage}
                onPerPageChange={setInvitationPerPage}
                loading={invitationsLoading}
              />
            </TabContent>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmDialog.open}
        onOpenChange={(open) => setConfirmDialog((prev) => ({ ...prev, open }))}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant={confirmDialog.variant}
        requiresInput={confirmDialog.requiresInput}
        confirmText="Confirm"
      />
    </Layout>
  );
}
