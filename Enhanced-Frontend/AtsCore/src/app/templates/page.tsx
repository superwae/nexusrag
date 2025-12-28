"use client";

import * as React from "react";
import { Layout } from "@/components/layout/layout";
import { apiService } from "@/services/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { useToast } from "@/components/ui/toast";
import {
  FileText,
  Loader2,
  Trash2,
  Download,
  Eye,
  Search,
  FileStack,
  Calendar,
  FileType,
  RefreshCw,
} from "lucide-react";
import { Template } from "@/types";

export default function TemplatesPage() {
  const toast = useToast();
  const [templates, setTemplates] = React.useState<Template[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [searchQuery, setSearchQuery] = React.useState("");
  const [currentPage, setCurrentPage] = React.useState(1);
  const [itemsPerPage, setItemsPerPage] = React.useState(10);
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = React.useState(false);
  const [isViewDialogOpen, setIsViewDialogOpen] = React.useState(false);
  const [templateContent, setTemplateContent] = React.useState<string>("");
  const [selectedTemplate, setSelectedTemplate] =
    React.useState<Template | null>(null);
  const [isImporting, setIsImporting] = React.useState(() => {
    // Check if import is in progress from localStorage
    if (typeof window !== "undefined") {
      return localStorage.getItem("template_import_in_progress") === "true";
    }
    return false;
  });
  const shadowHostRef = React.useRef<HTMLDivElement>(null);
  const paginationRef = React.useRef<HTMLDivElement>(null);

  const loadTemplates = React.useCallback(async () => {
    setIsLoading(true);
    try {
      // Log current user info
      const user = await apiService.getCurrentUser();
      console.log("Current logged in user:", user);

      const response = await apiService.listTemplates(0, 100);
      console.log("Templates API Response:", response);
      console.log("Response data:", response.data);
      console.log("Total count from backend:", response.data?.count);

      if (response.success && response.data) {
        // Check if response.data is an array or has a templates property
        const templatesList = Array.isArray(response.data)
          ? response.data
          : response.data.templates || [];

        console.log("Parsed templates:", templatesList);
        console.log("First template:", templatesList[0]);

        // Map backend fields to frontend interface
        const validTemplates = templatesList
          .map((t: any) => {
            // Map backend field names to frontend interface
            const mapped: Template = {
              id: t.id || t.template_id,
              template_name: t.template_name,
              file_name: t.file_name || t.template_name + ".html",
              blob_url: t.blob_url || t.url,
              description: t.description,
              version: t.version,
              file_size: t.file_size || 0,
              content_type: t.content_type || "text/html",
              created_at: t.created_at,
              updated_at: t.updated_at,
              created_by: t.created_by || 0,
            };
            return mapped;
          })
          .filter((t: Template) => {
            if (!t.id) {
              console.error("Template missing ID:", t);
              return false;
            }
            return true;
          });

        if (validTemplates.length !== templatesList.length) {
          console.warn(
            `Filtered out ${
              templatesList.length - validTemplates.length
            } templates with missing IDs`
          );
        }

        console.log("Valid templates with mapped IDs:", validTemplates);
        setTemplates(validTemplates);

        // Show info if count is 0
        if (response.data.count === 0 || validTemplates.length === 0) {
          console.warn(
            "Backend returned 0 templates or all templates are invalid. Check if templates exist in the database."
          );
        }
      } else {
        toast.show({
          type: "error",
          title: "Error",
          description: response.error || "Failed to load templates",
        });
      }
    } catch (error) {
      console.error("Error loading templates:", error);
      toast.show({
        type: "error",
        title: "Error",
        description: "Failed to load templates",
      });
    } finally {
      setIsLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  React.useEffect(() => {
    loadTemplates();

    // Check if there's an ongoing import and poll for completion
    if (
      typeof window !== "undefined" &&
      localStorage.getItem("template_import_in_progress") === "true"
    ) {
      checkImportStatus();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Poll to check if import is complete
  const checkImportStatus = React.useCallback(async () => {
    try {
      const response = await apiService.importFromNotion();

      if (response.success) {
        // Import completed successfully
        setIsImporting(false);
        if (typeof window !== "undefined") {
          localStorage.removeItem("template_import_in_progress");
        }

        const stats = response.data?.statistics;
        const pagesScanned = stats?.pages_scanned || 0;
        const templatesCreated = stats?.templates_created || 0;
        const templatesUpdated = stats?.templates_updated || 0;
        const templatesDeleted = stats?.templates_deleted || 0;
        const templatesSkippedDuplicate =
          stats?.templates_skipped_duplicate || 0;
        const templatesSkippedOther = stats?.templates_skipped_other || 0;
        const uploadErrors = stats?.upload_errors || 0;

        // Build success message with all statistics
        let successMessage = `Scanned ${pagesScanned} page(s). `;

        const actions = [];
        if (templatesCreated > 0) actions.push(`Created ${templatesCreated}`);
        if (templatesUpdated > 0) actions.push(`Updated ${templatesUpdated}`);
        if (templatesDeleted > 0) actions.push(`Deleted ${templatesDeleted}`);

        if (actions.length > 0) {
          successMessage += actions.join(", ") + " template(s). ";
        }

        if (templatesSkippedDuplicate > 0 || templatesSkippedOther > 0) {
          const totalSkipped =
            templatesSkippedDuplicate + templatesSkippedOther;
          successMessage += `Skipped ${totalSkipped} template(s). `;
        }

        if (uploadErrors > 0) {
          successMessage += `${uploadErrors} error(s) occurred.`;
        }

        toast.show({
          type: "success",
          title: "Import Completed",
          description: successMessage.trim(),
        });

        await loadTemplates();
      }
    } catch (error) {
      // If error, assume import failed and clear the flag
      setIsImporting(false);
      if (typeof window !== "undefined") {
        localStorage.removeItem("template_import_in_progress");
      }
    }
  }, [toast, loadTemplates]);

  const handleDeleteTemplate = async () => {
    if (!selectedTemplate) return;

    if (!selectedTemplate.id) {
      toast.show({
        type: "error",
        title: "Error",
        description: "Cannot delete template: Invalid template ID",
      });
      throw new Error("Invalid template ID");
    }

    try {
      const response = await apiService.deleteTemplate(selectedTemplate.id);
      if (response.success) {
        toast.show({
          type: "success",
          title: "Success",
          description: "Template deleted successfully",
        });
        setSelectedTemplate(null);
        await loadTemplates();
      } else {
        toast.show({
          type: "error",
          title: "Error",
          description: response.error || "Failed to delete template",
        });
        throw new Error(response.error || "Failed to delete template");
      }
    } catch (error) {
      console.error("Error deleting template:", error);
      toast.show({
        type: "error",
        title: "Error",
        description: "Failed to delete template",
      });
      throw error;
    }
  };

  const handleImportFromNotion = async () => {
    setIsImporting(true);

    // Set flag in localStorage to persist state across navigation
    if (typeof window !== "undefined") {
      localStorage.setItem("template_import_in_progress", "true");
    }

    // Show initial toast
    const importToastId = toast.show({
      type: "info",
      title: "Importing Templates",
      description: "This process may take a few minutes. Please wait...",
      duration: 0, // Don't auto-dismiss
    });

    try {
      const response = await apiService.importFromNotion();

      // Dismiss the progress toast
      toast.dismiss(importToastId);

      if (response.success && response.data) {
        const stats = response.data.statistics;
        const pagesScanned = stats?.pages_scanned || 0;
        const templatesCreated = stats?.templates_created || 0;
        const templatesUpdated = stats?.templates_updated || 0;
        const templatesDeleted = stats?.templates_deleted || 0;
        const templatesSkippedDuplicate =
          stats?.templates_skipped_duplicate || 0;
        const templatesSkippedOther = stats?.templates_skipped_other || 0;
        const uploadErrors = stats?.upload_errors || 0;

        // Build success message with all statistics
        let successMessage = `Scanned ${pagesScanned} page(s). `;

        const actions = [];
        if (templatesCreated > 0) actions.push(`Created ${templatesCreated}`);
        if (templatesUpdated > 0) actions.push(`Updated ${templatesUpdated}`);
        if (templatesDeleted > 0) actions.push(`Deleted ${templatesDeleted}`);

        if (actions.length > 0) {
          successMessage += actions.join(", ") + " template(s). ";
        }

        if (templatesSkippedDuplicate > 0 || templatesSkippedOther > 0) {
          const totalSkipped =
            templatesSkippedDuplicate + templatesSkippedOther;
          successMessage += `Skipped ${totalSkipped} template(s). `;
        }

        if (uploadErrors > 0) {
          successMessage += `${uploadErrors} error(s) occurred.`;
        }

        toast.show({
          type: "success",
          title: "Import Completed",
          description: successMessage.trim(),
        });

        // Reload templates to show new ones
        await loadTemplates();

        // Clear the flag on success
        if (typeof window !== "undefined") {
          localStorage.removeItem("template_import_in_progress");
        }
        setIsImporting(false);
      } else {
        toast.show({
          type: "error",
          title: "Import Failed",
          description:
            response.error || "Failed to import templates from Notion",
        });

        // Clear the flag on error
        if (typeof window !== "undefined") {
          localStorage.removeItem("template_import_in_progress");
        }
        setIsImporting(false);
      }
    } catch (error) {
      // Dismiss the progress toast
      toast.dismiss(importToastId);

      console.error("Error importing from Notion:", error);
      toast.show({
        type: "error",
        title: "Import Failed",
        description: "Failed to import templates from Notion",
      });

      // Clear the flag on error
      if (typeof window !== "undefined") {
        localStorage.removeItem("template_import_in_progress");
      }
      setIsImporting(false);
    }
  };

  const handleDownloadTemplate = async (template: Template) => {
    if (!template.id) {
      toast.show({
        type: "error",
        title: "Error",
        description: "Cannot download template: Invalid template ID",
      });
      console.error("Template missing ID:", template);
      return;
    }

    try {
      const response = await apiService.getTemplateContent(template.id);
      if (response.success && response.data) {
        // Create a blob from the string content
        const blob = new Blob([response.data], { type: "text/html" });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = template.file_name;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        toast.show({
          type: "success",
          title: "Success",
          description: "Template downloaded successfully",
        });
      } else {
        toast.show({
          type: "error",
          title: "Error",
          description: response.error || "Failed to download template",
        });
      }
    } catch (error) {
      console.error("Error downloading template:", error);
      toast.show({
        type: "error",
        title: "Error",
        description: "Failed to download template",
      });
    }
  };

  const handleViewTemplate = async (template: Template) => {
    if (!template.id) {
      toast.show({
        type: "error",
        title: "Error",
        description: "Cannot view template: Invalid template ID",
      });
      console.error("Template missing ID:", template);
      return;
    }

    try {
      setSelectedTemplate(template);
      const response = await apiService.getTemplateContent(template.id);
      if (response.success && response.data) {
        // The response.data is now a string containing the HTML content
        setTemplateContent(response.data);
        setIsViewDialogOpen(true);
      } else {
        toast.show({
          type: "error",
          title: "Error",
          description: response.error || "Failed to view template",
        });
      }
    } catch (error) {
      console.error("Error viewing template:", error);
      toast.show({
        type: "error",
        title: "Error",
        description: "Failed to view template",
      });
    }
  };

  // Effect to render content in Shadow DOM when template content changes
  React.useEffect(() => {
    if (shadowHostRef.current && templateContent && isViewDialogOpen) {
      // Clear any existing shadow root
      if (shadowHostRef.current.shadowRoot) {
        shadowHostRef.current.shadowRoot.innerHTML = templateContent;
      } else {
        const shadowRoot = shadowHostRef.current.attachShadow({ mode: "open" });
        shadowRoot.innerHTML = templateContent;
      }
    }
  }, [templateContent, isViewDialogOpen]);

  const openDeleteDialog = (template: Template) => {
    setSelectedTemplate(template);
    setIsDeleteDialogOpen(true);
  };

  const formatDate = (dateString: string): string => {
    return new Date(dateString).toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const filteredTemplates = templates.filter(
    (template) =>
      template.template_name
        .toLowerCase()
        .includes(searchQuery.toLowerCase()) ||
      template.description?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      template.file_name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Pagination calculations
  const totalPages = Math.ceil(filteredTemplates.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const endIndex = startIndex + itemsPerPage;
  const paginatedTemplates = filteredTemplates.slice(startIndex, endIndex);

  // Reset to page 1 when search query or items per page changes
  React.useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, itemsPerPage]);

  // Scroll pagination into view when page changes
  React.useEffect(() => {
    if (paginationRef.current) {
      paginationRef.current.scrollIntoView({
        behavior: "smooth",
        block: "end",
      });
    }
  }, [currentPage]);

  return (
    <Layout>
      <div className="container mx-auto p-6 max-w-7xl">
        {/* Header */}
        <div className="mb-8 animate-fade-in-up">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                Templates
              </h1>
            </div>
            <div className="flex gap-3">
              <Button
                onClick={handleImportFromNotion}
                disabled={isImporting}
                className="h-12 px-6 bg-green-600 hover:bg-green-700 text-white"
              >
                {isImporting ? (
                  <>
                    <Loader2 className="h-5 w-5 mr-2 animate-spin" />
                    In Progress...
                  </>
                ) : (
                  <>
                    <RefreshCw className="h-5 w-5 mr-2" />
                    Sync templates from source
                  </>
                )}
              </Button>
            </div>
          </div>
        </div>

        {/* Search Bar */}
        <div
          className="mb-6 animate-fade-in-up"
          style={{ animationDelay: "0.1s" }}
        >
          <div className="relative">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-slate-400" />
            <Input
              type="text"
              placeholder="Search templates by name, description, or file name..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10 h-12"
            />
          </div>
        </div>

        {/* Stats Cards */}
        <div
          className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6 animate-fade-in-up"
          style={{ animationDelay: "0.2s" }}
        >
          <Card className="p-4 border-blue-200 dark:border-blue-800 bg-gradient-to-r from-blue-50 to-cyan-50 dark:from-blue-950/30 dark:to-cyan-950/30 hover:shadow-xl transition-all duration-300 animate-fadeIn">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Total Templates
                </p>
                <p className="text-2xl font-bold bg-gradient-to-r from-blue-700 to-cyan-500 bg-clip-text text-transparent">
                  {templates.length}
                </p>
              </div>
              <FileStack className="h-8 w-8 text-blue-600 dark:text-blue-400 animate-pulse" />
            </div>
          </Card>
          <Card className="p-4 border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/30">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Filtered Results
                </p>
                <p className="text-2xl font-bold text-blue-700 dark:text-blue-300">
                  {filteredTemplates.length}
                </p>
              </div>
              <Search className="h-8 w-8 text-blue-600 dark:text-blue-400" />
            </div>
          </Card>
        </div>

        {/* Templates Table */}
        {isLoading ? (
          <div className="flex justify-center items-center py-20">
            <Loader2 className="h-10 w-10 animate-spin text-primary" />
          </div>
        ) : filteredTemplates.length === 0 ? (
          <Card
            className="p-12 text-center animate-fade-in-up"
            style={{ animationDelay: "0.3s" }}
          >
            <FileStack className="h-16 w-16 mx-auto text-slate-400 mb-4" />
            <h3 className="text-xl font-semibold text-slate-900 dark:text-slate-100 mb-2">
              {searchQuery ? "No templates found" : "No templates yet"}
            </h3>
            <p className="text-slate-600 dark:text-slate-400 mb-6">
              {searchQuery
                ? "Try adjusting your search query"
                : "Use 'Sync templates from source' to import templates"}
            </p>
          </Card>
        ) : (
          <Card
            className="animate-fade-in-up overflow-hidden"
            style={{ animationDelay: "0.3s" }}
          >
            <div className="overflow-x-auto">
              <table className="w-full table-fixed">
                <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
                  <tr>
                    <th className="px-6 py-4 text-left text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider w-64">
                      Template Name
                    </th>
                    <th className="px-6 py-4 text-left text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider w-48">
                      Description
                    </th>
                    <th className="px-6 py-4 text-left text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
                      File Name
                    </th>
                    <th className="px-6 py-4 text-left text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
                      Last Updated
                    </th>
                    <th className="px-6 py-4 text-center text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider w-40">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                  {paginatedTemplates.map((template) => (
                    <tr
                      key={template.id}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
                    >
                      <td className="px-6 py-4 w-64 max-w-64">
                        <div className="flex items-center min-w-0">
                          <div className="flex-shrink-0 w-10 h-10 rounded-lg bg-gradient-to-br from-blue-100 to-cyan-100 dark:from-blue-950/30 dark:to-cyan-950/30 flex items-center justify-center mr-3 animate-pulse">
                            <FileText className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                          </div>
                          <span className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate block min-w-0">
                            {template.template_name}
                          </span>
                        </div>
                      </td>
                      <td className="px-6 py-4 w-48 max-w-48">
                        <p className="text-sm text-slate-600 dark:text-slate-400 truncate block">
                          {template.description || "-"}
                        </p>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center text-sm text-slate-600 dark:text-slate-400">
                          <FileType className="h-4 w-4 mr-2 flex-shrink-0" />
                          <span className="truncate max-w-[200px]">
                            {template.file_name}
                          </span>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center text-sm text-slate-600 dark:text-slate-400">
                          <Calendar className="h-4 w-4 mr-2 flex-shrink-0" />
                          <span className="whitespace-nowrap">
                            {formatDate(template.updated_at)}
                          </span>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center justify-center gap-2">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleViewTemplate(template)}
                            title="View template"
                          >
                            <Eye className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleDownloadTemplate(template)}
                            title="Download template"
                          >
                            <Download className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => openDeleteDialog(template)}
                            className="hover:bg-red-100 dark:hover:bg-red-950/30 hover:border-red-300 dark:hover:border-red-800"
                            title="Delete template"
                          >
                            <Trash2 className="h-4 w-4 text-red-600 dark:text-red-400" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Controls */}
            {filteredTemplates.length > 0 && (
              <div
                ref={paginationRef}
                className="px-6 py-4 border-t border-slate-200 dark:border-slate-700 flex items-center justify-between"
              >
                <div className="flex items-center gap-4">
                  <div className="text-sm text-slate-600 dark:text-slate-400">
                    Showing {startIndex + 1} to{" "}
                    {Math.min(endIndex, filteredTemplates.length)} of{" "}
                    {filteredTemplates.length} templates
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm text-slate-600 dark:text-slate-400">
                      Rows per page:
                    </span>
                    <select
                      value={itemsPerPage}
                      onChange={(e) => setItemsPerPage(Number(e.target.value))}
                      className="px-3 py-1 text-sm border border-slate-300 dark:border-slate-600 rounded-md bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-primary"
                    >
                      <option value={10}>10</option>
                      <option value={20}>20</option>
                      <option value={30}>30</option>
                      <option value={50}>50</option>
                      <option value={100}>100</option>
                    </select>
                  </div>
                </div>
                {totalPages > 1 && (
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage(1)}
                      disabled={currentPage === 1}
                    >
                      First
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage(currentPage - 1)}
                      disabled={currentPage === 1}
                    >
                      Previous
                    </Button>
                    <div className="flex items-center gap-1">
                      {Array.from({ length: totalPages }, (_, i) => i + 1).map(
                        (page) => {
                          // Show first page, last page, current page, and pages around current
                          if (
                            page === 1 ||
                            page === totalPages ||
                            (page >= currentPage - 1 && page <= currentPage + 1)
                          ) {
                            return (
                              <Button
                                key={page}
                                variant={
                                  currentPage === page ? "default" : "outline"
                                }
                                size="sm"
                                onClick={() => setCurrentPage(page)}
                                className="min-w-[2.5rem]"
                              >
                                {page}
                              </Button>
                            );
                          } else if (
                            page === currentPage - 2 ||
                            page === currentPage + 2
                          ) {
                            return (
                              <span
                                key={`ellipsis-${page}`}
                                className="px-2 text-slate-400"
                              >
                                ...
                              </span>
                            );
                          }
                          return null;
                        }
                      )}
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage(currentPage + 1)}
                      disabled={currentPage === totalPages}
                    >
                      Next
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage(totalPages)}
                      disabled={currentPage === totalPages}
                    >
                      Last
                    </Button>
                  </div>
                )}
              </div>
            )}
          </Card>
        )}

        {/* Delete Confirmation Dialog */}
        <ConfirmDialog
          open={isDeleteDialogOpen}
          onOpenChange={setIsDeleteDialogOpen}
          onConfirm={handleDeleteTemplate}
          title="Delete Template"
          description={`This will permanently delete the template "${selectedTemplate?.template_name}". This action cannot be undone.`}
          confirmText="Delete Template"
          cancelText="Cancel"
          variant="danger"
        />

        {/* View Template Dialog */}
        <Dialog open={isViewDialogOpen} onOpenChange={setIsViewDialogOpen}>
          <DialogContent className="max-w-6xl max-h-[90vh]">
            <DialogHeader>
              <DialogTitle>
                View Template: {selectedTemplate?.template_name}
              </DialogTitle>
              <DialogDescription>
                Template file: {selectedTemplate?.file_name}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    // Create a new window with the HTML content
                    const newWindow = window.open("", "_blank");
                    if (newWindow) {
                      newWindow.document.write(templateContent);
                      newWindow.document.close();
                    }
                  }}
                >
                  <Eye className="h-4 w-4 mr-2" />
                  Preview in New Tab
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (selectedTemplate) {
                      handleDownloadTemplate(selectedTemplate);
                    }
                  }}
                >
                  <Download className="h-4 w-4 mr-2" />
                  Download
                </Button>
              </div>
              <div className="border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden">
                <div className="bg-slate-100 dark:bg-slate-800 px-4 py-2 border-b border-slate-200 dark:border-slate-700">
                  <span className="text-sm font-medium text-slate-600 dark:text-slate-400">
                    HTML Preview
                  </span>
                </div>
                <div className="overflow-auto max-h-[60vh] bg-white dark:bg-slate-900">
                  <div ref={shadowHostRef} className="w-full min-h-[60vh]" />
                </div>
              </div>
            </div>
            <DialogFooter>
              <Button
                variant="outline"
                onClick={() => {
                  setIsViewDialogOpen(false);
                  setTemplateContent("");
                  setSelectedTemplate(null);
                }}
              >
                Close
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </Layout>
  );
}
