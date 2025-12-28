"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useIsAdmin } from "@/contexts/AuthContext";
import { apiService } from "@/services/api";
import { Layout } from "@/components/layout/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Loader2, Plus, Edit, Trash2, MessageSquare, Languages } from "lucide-react";

interface WhatsAppFlow {
  id: number;
  name: string;
  slug: string;
  is_default: boolean;
  language: string;
  created_at: string;
  updated_at: string;
  nodes?: WhatsAppFlowNode[];
}

interface WhatsAppFlowNode {
  id: number;
  flow_id: number;
  key: string;
  title: string | null;
  message_template: string;
  is_start: boolean;
  node_type: string;
  metadata: any;
  options?: WhatsAppFlowOption[];
}

interface WhatsAppFlowOption {
  id: number;
  node_id: number;
  label: string;
  command_key?: string;
  display_order: number;
  next_node_id: number | null;
  metadata: any;
}

export default function WhatsAppFlowsPage() {
  const router = useRouter();
  const isAdmin = useIsAdmin();
  const [flows, setFlows] = useState<WhatsAppFlow[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedFlow, setSelectedFlow] = useState<WhatsAppFlow | null>(null);
  const [showFlowForm, setShowFlowForm] = useState(false);
  const [showNodeForm, setShowNodeForm] = useState(false);
  const [showOptionForm, setShowOptionForm] = useState(false);
  const [editingFlow, setEditingFlow] = useState<WhatsAppFlow | null>(null);
  const [editingNode, setEditingNode] = useState<WhatsAppFlowNode | null>(null);
  const [editingOption, setEditingOption] = useState<WhatsAppFlowOption | null>(null);
  const [selectedNode, setSelectedNode] = useState<WhatsAppFlowNode | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<{
    open: boolean;
    type: "flow" | "node" | "option";
    id: number;
    name: string;
  }>({ open: false, type: "flow", id: 0, name: "" });

  // Form states
  const [flowForm, setFlowForm] = useState({
    name: "",
    slug: "",
    is_default: false,
    language: "en",
  });

  const [nodeForm, setNodeForm] = useState({
    title: "",
    message_template: { en: "", ar: "" } as { en: string; ar: string },
    is_start: false,
    node_type: "MENU",
    metadata: null as any,
  });

  const [optionForm, setOptionForm] = useState({
    label: { en: "", ar: "" } as { en: string; ar: string },
    display_order: 0,
    next_node_id: null as number | null,
    metadata: null as any,
    action_code: "" as string, // Action code for this option
  });

  // Language switcher state
  const [activeLanguage, setActiveLanguage] = useState<"en" | "ar">("en");

  const slugifyName = (value: string) =>
    value
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/(^-|-$)+/g, "");
  const NODE_TYPE_INFO: Record<string, string> = {
    MENU: "Sends a message and waits for the user to choose from the listed options.",
    ACTION: "Call a backend action (coming soon) before moving to another node.",
    RAG_QUESTION:
      "Treat the next user reply as a natural-language question and answer it with the knowledge base.",
    END: "Send a closing message and end the conversation.",
  };

  const deriveNodeKey = (title?: string, fallback?: string) => {
    const fromTitle = title ? slugifyName(title) : "";
    if (fromTitle) return fromTitle;
    if (fallback) return fallback;
    return `node-${Date.now()}`;
  };

  const handleFlowNameChange = (value: string) => {
    const slug = slugifyName(value);
    setFlowForm((prev) => ({
      ...prev,
      name: value,
      slug: slug || (editingFlow ? prev.slug : ""),
    }));
  };

  useEffect(() => {
    if (!isAdmin) {
      router.push("/dashboard");
      return;
    }
    loadFlows();
  }, [isAdmin, router]);

  const nodeKeyPreview = useMemo(
    () => deriveNodeKey(nodeForm.title, editingNode?.key),
    [nodeForm.title, editingNode]
  );

  const selectedFlowNodes = selectedFlow?.nodes ?? [];

  const getNodeNameById = (id: number | null) => {
    if (!id) return "Stay on this node";
    const target = selectedFlowNodes.find((n) => n.id === id);
    if (!target) return "Next node not set";
    return target.title || target.key;
  };

  const loadFlows = async () => {
    try {
      setLoading(true);
      const response: any = await apiService.get("/api/admin/whatsapp/flows");
      if (response.success) {
        setFlows(response.flows);
      }
    } catch (error: any) {
      console.error("Error loading flows:", error);
    } finally {
      setLoading(false);
    }
  };

  const loadFlowDetails = async (flowId: number) => {
    try {
      const response: any = await apiService.get(`/api/admin/whatsapp/flows/${flowId}`);
      if (response.success) {
        setSelectedFlow(response.flow);
      }
    } catch (error: any) {
      console.error("Error loading flow details:", error);
    }
  };

  const handleCreateFlow = async () => {
    try {
      const response: any = await apiService.post("/api/admin/whatsapp/flows", flowForm);
      if (response.success) {
        await loadFlows();
        setShowFlowForm(false);
        setFlowForm({ name: "", slug: "", is_default: false, language: "en" });
      }
    } catch (error: any) {
      console.error("Error creating flow:", error);
      const message =
        error?.message?.toLowerCase().includes("slug") && flowForm.name
          ? "That flow name generates a slug that's already in use. Try a different name."
          : error?.message || "Failed to create flow";
      alert(message);
    }
  };

  const handleUpdateFlow = async () => {
    if (!editingFlow) return;
    try {
      const response: any = await apiService.put(
        `/api/admin/whatsapp/flows/${editingFlow.id}`,
        flowForm
      );
      if (response.success) {
        await loadFlows();
        if (selectedFlow?.id === editingFlow.id) {
          await loadFlowDetails(editingFlow.id);
        }
        setShowFlowForm(false);
        setEditingFlow(null);
        setFlowForm({ name: "", slug: "", is_default: false, language: "en" });
      }
    } catch (error: any) {
      console.error("Error updating flow:", error);
      const message =
        error?.message?.toLowerCase().includes("slug")
          ? "Another flow already uses the generated identifier. Please adjust the name."
          : error?.message || "Failed to update flow";
      alert(message);
    }
  };

  const handleDeleteFlow = async () => {
    try {
      const response: any = await apiService.delete(
        `/api/admin/whatsapp/flows/${deleteConfirm.id}`
      );
      if (response.success) {
        await loadFlows();
        if (selectedFlow?.id === deleteConfirm.id) {
          setSelectedFlow(null);
        }
        setDeleteConfirm({ open: false, type: "flow", id: 0, name: "" });
      }
    } catch (error: any) {
      console.error("Error deleting flow:", error);
      alert(error.message || "Failed to delete flow");
    }
  };

  const handleCreateNode = async () => {
    if (!selectedFlow) return;
    try {
      // Build metadata with message_template in both languages
      const metadata = {
        ...(nodeForm.metadata || {}),
        message_template: {
          en: nodeForm.message_template.en || "",
          ar: nodeForm.message_template.ar || "",
        },
      };
      
      // Use English message_template as the primary one (for backward compatibility)
      const primaryMessage = nodeForm.message_template.en || nodeForm.message_template.ar || "";
      
      const payload = {
        title: nodeForm.title,
        message_template: primaryMessage,
        is_start: nodeForm.is_start,
        node_type: nodeForm.node_type,
        metadata: metadata,
        key: deriveNodeKey(nodeForm.title),
      };
      
      const response: any = await apiService.post(
        `/api/admin/whatsapp/flows/${selectedFlow.id}/nodes`,
        payload
      );
      if (response.success) {
        await loadFlowDetails(selectedFlow.id);
        setShowNodeForm(false);
        setNodeForm({
          title: "",
          message_template: { en: "", ar: "" },
          is_start: false,
          node_type: "MENU",
          metadata: null,
        });
        setActiveLanguage("en");
      }
    } catch (error: any) {
      console.error("Error creating node:", error);
      alert(error.message || "Failed to create node");
    }
  };

  const handleUpdateNode = async () => {
    if (!editingNode) return;
    try {
      // Build metadata with message_template in both languages
      const metadata = {
        ...(nodeForm.metadata || {}),
        message_template: {
          en: nodeForm.message_template.en || "",
          ar: nodeForm.message_template.ar || "",
        },
      };
      
      // Use English message_template as the primary one (for backward compatibility)
      const primaryMessage = nodeForm.message_template.en || nodeForm.message_template.ar || "";
      
      const payload = {
        title: nodeForm.title,
        message_template: primaryMessage,
        is_start: nodeForm.is_start,
        node_type: nodeForm.node_type,
        metadata: metadata,
        key: deriveNodeKey(nodeForm.title, editingNode.key),
      };
      
      const response: any = await apiService.put(
        `/api/admin/whatsapp/nodes/${editingNode.id}`,
        payload
      );
      if (response.success) {
        await loadFlowDetails(editingNode.flow_id);
        setShowNodeForm(false);
        setEditingNode(null);
        setNodeForm({
          title: "",
          message_template: { en: "", ar: "" },
          is_start: false,
          node_type: "MENU",
          metadata: null,
        });
        setActiveLanguage("en");
      }
    } catch (error: any) {
      console.error("Error updating node:", error);
      alert(error.message || "Failed to update node");
    }
  };

  const handleDeleteNode = async () => {
    try {
      const response: any = await apiService.delete(
        `/api/admin/whatsapp/nodes/${deleteConfirm.id}`
      );
      if (response.success && selectedFlow) {
        await loadFlowDetails(selectedFlow.id);
        setDeleteConfirm({ open: false, type: "node", id: 0, name: "" });
      }
    } catch (error: any) {
      console.error("Error deleting node:", error);
      alert(error.message || "Failed to delete node");
    }
  };

  const handleCreateOption = async () => {
    if (!selectedNode) return;
    try {
      // Build metadata with label in both languages and action_code
      const metadata: any = {
        ...(optionForm.metadata || {}),
        label: {
          en: optionForm.label.en || "",
          ar: optionForm.label.ar || "",
        },
      };
      
      // Add action_code to metadata if provided
      if (optionForm.action_code) {
        metadata.action_code = optionForm.action_code;
      }
      
      // Use English label as the primary one (for backward compatibility)
      const primaryLabel = optionForm.label.en || optionForm.label.ar || "";
      
      const payload = {
        label: primaryLabel,
        display_order: optionForm.display_order,
        next_node_id: optionForm.next_node_id,
        metadata: metadata,
      };
      
      const response: any = await apiService.post(
        `/api/admin/whatsapp/nodes/${selectedNode.id}/options`,
        payload
      );
      if (response.success && selectedFlow) {
        await loadFlowDetails(selectedFlow.id);
        setShowOptionForm(false);
        setOptionForm({
          label: { en: "", ar: "" },
          display_order: 0,
          next_node_id: null,
          metadata: null,
          action_code: "",
        });
        setActiveLanguage("en");
      }
    } catch (error: any) {
      console.error("Error creating option:", error);
      alert(error.message || "Failed to create option");
    }
  };

  const handleUpdateOption = async () => {
    if (!editingOption) return;
    try {
      // Build metadata with label in both languages and action_code
      const metadata: any = {
        ...(optionForm.metadata || {}),
        label: {
          en: optionForm.label.en || "",
          ar: optionForm.label.ar || "",
        },
      };
      
      // Add or remove action_code from metadata
      if (optionForm.action_code) {
        metadata.action_code = optionForm.action_code;
      } else {
        // Remove action_code if empty
        delete metadata.action_code;
      }
      
      // Use English label as the primary one (for backward compatibility)
      const primaryLabel = optionForm.label.en || optionForm.label.ar || "";
      
      const payload = {
        label: primaryLabel,
        display_order: optionForm.display_order,
        next_node_id: optionForm.next_node_id,
        metadata: metadata,
      };
      
      const response: any = await apiService.put(
        `/api/admin/whatsapp/options/${editingOption.id}`,
        payload
      );
      if (response.success && selectedFlow) {
        await loadFlowDetails(selectedFlow.id);
        setShowOptionForm(false);
        setEditingOption(null);
        setOptionForm({
          label: { en: "", ar: "" },
          display_order: 0,
          next_node_id: null,
          metadata: null,
          action_code: "",
        });
        setActiveLanguage("en");
      }
    } catch (error: any) {
      console.error("Error updating option:", error);
      alert(error.message || "Failed to update option");
    }
  };

  const handleDeleteOption = async () => {
    try {
      const response: any = await apiService.delete(
        `/api/admin/whatsapp/options/${deleteConfirm.id}`
      );
      if (response.success && selectedFlow) {
        await loadFlowDetails(selectedFlow.id);
        setDeleteConfirm({ open: false, type: "option", id: 0, name: "" });
      }
    } catch (error: any) {
      console.error("Error deleting option:", error);
      alert(error.message || "Failed to delete option");
    }
  };

  const openFlowForm = (flow?: WhatsAppFlow) => {
    if (flow) {
      setEditingFlow(flow);
      setFlowForm({
        name: flow.name,
        slug: flow.slug,
        is_default: flow.is_default,
        language: flow.language,
      });
    } else {
      setEditingFlow(null);
      setFlowForm({ name: "", slug: "", is_default: false, language: "en" });
    }
    setShowFlowForm(true);
  };

  const openNodeForm = (node?: WhatsAppFlowNode) => {
    if (node) {
      setEditingNode(node);
      // Extract message_template from metadata or use the primary one
      const metadata = node.metadata || {};
      const messageTemplate = metadata.message_template || {};
      setNodeForm({
        title: node.title || "",
        message_template: {
          en: messageTemplate.en || node.message_template || "",
          ar: messageTemplate.ar || "",
        },
        is_start: node.is_start,
        node_type: node.node_type,
        metadata: metadata,
      });
    } else {
      setEditingNode(null);
      setNodeForm({
        title: "",
        message_template: { en: "", ar: "" },
        is_start: false,
        node_type: "MENU",
        metadata: null,
      });
    }
    setActiveLanguage("en");
    setShowNodeForm(true);
  };

  const openOptionForm = (option?: WhatsAppFlowOption) => {
    if (option) {
      setEditingOption(option);
      const parentNode =
        selectedFlowNodes.find((n) => n.id === option.node_id) || selectedNode;
      if (parentNode) {
        setSelectedNode(parentNode);
      }
      // Extract label from metadata or use the primary one
      const metadata = option.metadata || {};
      const label = metadata.label || {};
      setOptionForm({
        label: {
          en: label.en || option.label || "",
          ar: label.ar || "",
        },
        display_order: option.display_order,
        next_node_id: option.next_node_id,
        metadata: metadata,
        action_code: metadata.action_code || "", // Extract existing action_code
      });
    } else {
      setEditingOption(null);
      setOptionForm({
        label: { en: "", ar: "" },
        display_order: 0,
        next_node_id: null,
        metadata: null,
        action_code: "",
      });
    }
    setActiveLanguage("en");
    setShowOptionForm(true);
  };

  if (!isAdmin) {
    return null;
  }

  return (
    <Layout>
      <div className="container mx-auto p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center">
            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-teal-400 via-cyan-400 to-sky-400 flex items-center justify-center mr-4 shadow-lg shadow-cyan-500/30">
              <MessageSquare className="h-6 w-6 text-white" />
            </div>
            <div>
              <h1 className="text-3xl font-bold text-slate-900 dark:text-white">WhatsApp Flows</h1>
              <p className="text-slate-600 dark:text-slate-400 mt-1">
                Manage conversation flows for WhatsApp Business
              </p>
            </div>
          </div>
          <Button onClick={() => openFlowForm()} className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30">
            <Plus className="mr-2 h-4 w-4" />
            Create Flow
          </Button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="h-8 w-8 animate-spin" />
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Flows List */}
            <div className="lg:col-span-1">
              <Card className="p-4 bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                <h2 className="text-lg font-semibold mb-4 text-slate-900 dark:text-white">Flows</h2>
                <div className="space-y-2">
                  {flows.map((flow) => (
                    <div
                      key={flow.id}
                      className={`p-3 rounded-lg border cursor-pointer transition-all duration-200 ${
                        selectedFlow?.id === flow.id
                          ? "bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 text-white shadow-lg shadow-cyan-500/30 border-transparent"
                          : "hover:bg-cyan-50 dark:hover:bg-slate-700 border-cyan-200/60 dark:border-slate-700"
                      }`}
                      onClick={() => {
                        setSelectedFlow(flow);
                        loadFlowDetails(flow.id);
                      }}
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-medium">{flow.name}</div>
                          <div className="text-sm opacity-80">{flow.slug}</div>
                        </div>
                        {flow.is_default && (
                          <Badge variant="secondary">Default</Badge>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>

            {/* Flow Details */}
            <div className="lg:col-span-2">
              {selectedFlow ? (
                <Card className="p-6 bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                  <div className="flex items-center justify-between mb-6">
                    <div>
                      <h2 className="text-2xl font-bold">{selectedFlow.name}</h2>
                      <p className="text-muted-foreground">{selectedFlow.slug}</p>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openFlowForm(selectedFlow)}
                      >
                        <Edit className="mr-2 h-4 w-4" />
                        Edit Flow
                      </Button>
                      <Button
                        variant="destructive"
                        size="sm"
                        onClick={() =>
                          setDeleteConfirm({
                            open: true,
                            type: "flow",
                            id: selectedFlow.id,
                            name: selectedFlow.name,
                          })
                        }
                      >
                        <Trash2 className="mr-2 h-4 w-4" />
                        Delete
                      </Button>
                    </div>
                  </div>

                  <div className="mb-6">
                    <Button onClick={() => openNodeForm()} className="bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-400 hover:from-teal-500 hover:via-cyan-500 hover:to-sky-500 text-white shadow-lg shadow-cyan-500/30">
                      <Plus className="mr-2 h-4 w-4" />
                      Add Node
                    </Button>
                  </div>

                  <div className="space-y-4">
                    {selectedFlow.nodes?.map((node) => (
                      <Card key={node.id} className="p-4 bg-white/60 dark:bg-slate-900/60 border-cyan-100 dark:border-slate-700">
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <div className="flex items-center gap-2 flex-wrap">
                              <h3 className="font-semibold">
                                {node.title || node.key}
                              </h3>
                              {node.is_start && (
                                <Badge variant="default">Start</Badge>
                              )}
                              <Badge variant="outline">{node.node_type}</Badge>
                            </div>
                            <p className="text-xs text-muted-foreground mt-1">
                              Identifier: {node.key}
                            </p>
                          </div>
                          <div className="flex gap-2">
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setSelectedNode(node);
                                openNodeForm(node);
                              }}
                            >
                              <Edit className="h-4 w-4" />
                            </Button>
                            <Button
                              variant="destructive"
                              size="sm"
                              onClick={() =>
                                setDeleteConfirm({
                                  open: true,
                                  type: "node",
                                  id: node.id,
                                  name: node.key,
                                })
                              }
                            >
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          </div>
                        </div>

                        <div className="mb-3">
                          <p className="text-sm whitespace-pre-wrap">
                            {node.message_template}
                          </p>
                        </div>

                        <div>
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-sm font-medium">Options:</span>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setSelectedNode(node);
                                openOptionForm();
                              }}
                            >
                              <Plus className="mr-1 h-3 w-3" />
                              Add Option
                            </Button>
                          </div>
                          {node.options && node.options.length > 0 ? (
                            <div className="space-y-2">
                              {node.options.map((option) => (
                                <div
                                  key={option.id}
                                  className="flex items-center justify-between p-2 bg-muted rounded"
                                >
                                  <div>
                                    <span className="font-medium">
                                      {option.label}
                                    </span>
                                    <div className="text-xs text-muted-foreground flex items-center gap-2 flex-wrap">
                                      <span>Next: {getNodeNameById(option.next_node_id)}</span>
                                      {option.metadata?.action_code && (
                                        <Badge variant="info" className="text-xs">
                                          Action: {option.metadata.action_code}
                                        </Badge>
                                      )}
                                    </div>
                                  </div>
                                  <div className="flex gap-2">
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => openOptionForm(option)}
                                    >
                                      <Edit className="h-3 w-3" />
                                    </Button>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() =>
                                        setDeleteConfirm({
                                          open: true,
                                          type: "option",
                                          id: option.id,
                                          name: option.label,
                                        })
                                      }
                                    >
                                      <Trash2 className="h-3 w-3" />
                                    </Button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-sm text-muted-foreground">
                              No options defined
                            </p>
                          )}
                        </div>
                      </Card>
                    ))}
                  </div>
                </Card>
              ) : (
                <Card className="p-12 text-center bg-white/80 dark:bg-slate-800/80 backdrop-blur-sm border-cyan-200/60 dark:border-slate-700">
                  <MessageSquare className="h-12 w-12 mx-auto mb-4 text-cyan-400" />
                  <p className="text-muted-foreground">
                    Select a flow to view and edit its nodes
                  </p>
                </Card>
              )}
            </div>
          </div>
        )}

        {/* Flow Form Dialog */}
        {showFlowForm && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <Card className="w-full max-w-md p-6">
              <h2 className="text-xl font-bold mb-4">
                {editingFlow ? "Edit Flow" : "Create Flow"}
              </h2>
              <div className="space-y-4">
                <div>
                  <Label>Name</Label>
                  <Input
                    value={flowForm.name}
                    onChange={(e) => handleFlowNameChange(e.target.value)}
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    We’ll generate a unique identifier automatically based on the name.
                  </p>
                </div>
                <div>
                  <Label>Identifier</Label>
                  <div className="text-sm text-muted-foreground bg-muted/50 rounded-md px-3 py-2">
                    {flowForm.slug || "Will be generated from the name"}
                  </div>
                </div>
                <div>
                  <Label>Language</Label>
                  <Input
                    value={flowForm.language}
                    onChange={(e) =>
                      setFlowForm({ ...flowForm, language: e.target.value })
                    }
                  />
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={flowForm.is_default}
                    onChange={(e) =>
                      setFlowForm({ ...flowForm, is_default: e.target.checked })
                    }
                  />
                  <Label>Set as default flow</Label>
                </div>
                <div className="flex gap-2 justify-end">
                  <Button
                    variant="outline"
                    onClick={() => {
                      setShowFlowForm(false);
                      setEditingFlow(null);
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    onClick={editingFlow ? handleUpdateFlow : handleCreateFlow}
                  >
                    {editingFlow ? "Update" : "Create"}
                  </Button>
                </div>
              </div>
            </Card>
          </div>
        )}

        {/* Node Form Dialog */}
        {showNodeForm && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <Card className="w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto">
              <h2 className="text-xl font-bold mb-4">
                {editingNode ? "Edit Node" : "Create Node"}
              </h2>
              <div className="space-y-4">
                <div>
                  <Label>Title</Label>
                  <Input
                    value={nodeForm.title}
                    onChange={(e) =>
                      setNodeForm({ ...nodeForm, title: e.target.value })
                    }
                    placeholder="e.g. Main Menu"
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    Titles are shown in the builder and we’ll generate the node
                    identifier from them automatically.
                  </p>
                </div>
                <div>
                  <Label>Identifier (auto)</Label>
                  <div className="text-sm text-muted-foreground bg-muted/50 rounded-md px-3 py-2">
                    {nodeKeyPreview || "Will be generated from the title"}
                  </div>
                </div>
                <div>
                  <Label>Node Type</Label>
                  <select
                    className="w-full p-2 border rounded"
                    value={nodeForm.node_type}
                    onChange={(e) =>
                      setNodeForm({ ...nodeForm, node_type: e.target.value })
                    }
                  >
                    <option value="MENU">MENU</option>
                    <option value="ACTION">ACTION</option>
                    <option value="RAG_QUESTION">RAG_QUESTION</option>
                    <option value="END">END</option>
                  </select>
                  <p className="text-xs text-muted-foreground mt-1">
                    {NODE_TYPE_INFO[nodeForm.node_type] ||
                      "Choose how this step behaves."}
                  </p>
                </div>
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <Label className="flex items-center gap-2">
                      Message Template
                      <Languages className="h-4 w-4 text-muted-foreground" />
                    </Label>
                    <div className="flex items-center gap-2 bg-muted/50 rounded-lg p-1">
                      <button
                        type="button"
                        onClick={() => setActiveLanguage("en")}
                        className={`px-3 py-1.5 rounded-md text-sm font-medium transition-all relative ${
                          activeLanguage === "en"
                            ? "bg-background text-foreground shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                        title="English"
                      >
                        🇺🇸 English
                        {nodeForm.message_template.en && (
                          <span className="absolute -top-1 -right-1 h-2 w-2 bg-green-500 rounded-full"></span>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => setActiveLanguage("ar")}
                        className={`px-3 py-1.5 rounded-md text-sm font-medium transition-all relative ${
                          activeLanguage === "ar"
                            ? "bg-background text-foreground shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                        title="Arabic"
                      >
                        🇸🇦 العربية
                        {nodeForm.message_template.ar && (
                          <span className="absolute -top-1 -right-1 h-2 w-2 bg-green-500 rounded-full"></span>
                        )}
                      </button>
                    </div>
                  </div>
                  <Textarea
                    value={nodeForm.message_template[activeLanguage]}
                    onChange={(e) =>
                      setNodeForm({
                        ...nodeForm,
                        message_template: {
                          ...nodeForm.message_template,
                          [activeLanguage]: e.target.value,
                        },
                      })
                    }
                    rows={6}
                    placeholder={
                      activeLanguage === "en"
                        ? "Enter message in English..."
                        : "أدخل الرسالة بالعربية..."
                    }
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    Provide the main message for this step in {activeLanguage === "en" ? "English" : "Arabic"}. We will append the
                    option list automatically underneath.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={nodeForm.is_start}
                    onChange={(e) =>
                      setNodeForm({ ...nodeForm, is_start: e.target.checked })
                    }
                  />
                  <Label>Set as start node</Label>
                </div>
                <div className="flex gap-2 justify-end">
                  <Button
                    variant="outline"
                    onClick={() => {
                      setShowNodeForm(false);
                      setEditingNode(null);
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    onClick={editingNode ? handleUpdateNode : handleCreateNode}
                  >
                    {editingNode ? "Update" : "Create"}
                  </Button>
                </div>
              </div>
            </Card>
          </div>
        )}

        {/* Option Form Dialog */}
        {showOptionForm && selectedNode && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <Card className="w-full max-w-md p-6">
              <h2 className="text-xl font-bold mb-4">
                {editingOption ? "Edit Option" : "Create Option"}
              </h2>
              <div className="space-y-4">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <Label className="flex items-center gap-2">
                      Label
                      <Languages className="h-4 w-4 text-muted-foreground" />
                    </Label>
                    <div className="flex items-center gap-2 bg-muted/50 rounded-lg p-1">
                      <button
                        type="button"
                        onClick={() => setActiveLanguage("en")}
                        className={`px-3 py-1.5 rounded-md text-sm font-medium transition-all relative ${
                          activeLanguage === "en"
                            ? "bg-background text-foreground shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                        title="English"
                      >
                        🇺🇸 English
                        {optionForm.label.en && (
                          <span className="absolute -top-1 -right-1 h-2 w-2 bg-green-500 rounded-full"></span>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => setActiveLanguage("ar")}
                        className={`px-3 py-1.5 rounded-md text-sm font-medium transition-all relative ${
                          activeLanguage === "ar"
                            ? "bg-background text-foreground shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                        title="Arabic"
                      >
                        🇸🇦 العربية
                        {optionForm.label.ar && (
                          <span className="absolute -top-1 -right-1 bg-green-500 rounded-full h-2 w-2"></span>
                        )}
                      </button>
                    </div>
                  </div>
                  <Input
                    value={optionForm.label[activeLanguage]}
                    onChange={(e) =>
                      setOptionForm({
                        ...optionForm,
                        label: {
                          ...optionForm.label,
                          [activeLanguage]: e.target.value,
                        },
                      })
                    }
                    placeholder={
                      activeLanguage === "en"
                        ? "Enter label in English..."
                        : "أدخل التسمية بالعربية..."
                    }
                  />
                </div>
                <div>
                  <Label>Display Order</Label>
                  <Input
                    type="number"
                    value={optionForm.display_order}
                    onChange={(e) =>
                      setOptionForm({
                        ...optionForm,
                        display_order: Number(e.target.value),
                      })
                    }
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    Options are shown in ascending order.
                  </p>
                </div>
                <div>
                  <Label>Next Node</Label>
                  <select
                    className="w-full p-2 border rounded"
                    value={optionForm.next_node_id ?? ""}
                    onChange={(e) =>
                      setOptionForm({
                        ...optionForm,
                        next_node_id: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  >
                    <option value="">Stay on this node</option>
                    {selectedFlowNodes.map((node) => (
                      <option key={node.id} value={node.id}>
                        {node.title || node.key}
                      </option>
                    ))}
                  </select>
                  <p className="text-xs text-muted-foreground mt-1">
                    Choose where the conversation should go when someone selects
                    this option.
                  </p>
                </div>
                <div>
                  <Label>Action Code (Optional)</Label>
                  <select
                    className="w-full p-2 border rounded"
                    value={optionForm.action_code || ""}
                    onChange={(e) =>
                      setOptionForm({
                        ...optionForm,
                        action_code: e.target.value || "",
                      })
                    }
                  >
                    <option value="">No Action</option>
                    <option value="ADD_TO_CART">ADD_TO_CART - Add item to cart</option>
                    <option value="SHOW_CART">SHOW_CART - Show cart contents</option>
                    <option value="REMOVE_FROM_CART">REMOVE_FROM_CART - Remove item from cart</option>
                    <option value="CHECKOUT">CHECKOUT - Start checkout process</option>
                    <option value="FINALIZE_CHECKOUT">FINALIZE_CHECKOUT - Create order and post to CRM</option>
                    <option value="CLEAR_CART">CLEAR_CART - Clear all cart items</option>
                    <option value="POST_CART_TO_CRM">POST_CART_TO_CRM - Post order to CRM</option>
                  </select>
                  <p className="text-xs text-muted-foreground mt-1">
                    Select an action to execute when this option is selected. Actions trigger backend operations like creating orders or managing the cart.
                  </p>
                </div>
                <div className="flex gap-2 justify-end">
                  <Button
                    variant="outline"
                    onClick={() => {
                      setShowOptionForm(false);
                      setEditingOption(null);
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    onClick={editingOption ? handleUpdateOption : handleCreateOption}
                  >
                    {editingOption ? "Update" : "Create"}
                  </Button>
                </div>
              </div>
            </Card>
          </div>
        )}

        {/* Delete Confirmation Dialog */}
        <ConfirmDialog
          open={deleteConfirm.open}
          title={`Delete ${deleteConfirm.type}`}
          description={`Are you sure you want to delete "${deleteConfirm.name}"? This action cannot be undone.`}
          variant="danger"
          onConfirm={() => {
            if (deleteConfirm.type === "flow") {
              handleDeleteFlow();
            } else if (deleteConfirm.type === "node") {
              handleDeleteNode();
            } else if (deleteConfirm.type === "option") {
              handleDeleteOption();
            }
          }}
          onCancel={() =>
            setDeleteConfirm({ open: false, type: "flow", id: 0, name: "" })
          }
        />
      </div>
    </Layout>
  );
}


