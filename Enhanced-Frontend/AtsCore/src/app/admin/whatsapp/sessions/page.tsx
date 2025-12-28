"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useIsAdmin } from "@/contexts/AuthContext";
import { apiService } from "@/services/api";
import { Layout } from "@/components/layout/layout";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Loader2, RefreshCcw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface WhatsAppSession {
  id: number;
  phone_number: string;
  current_flow_id: number | null;
  current_node_id: number | null;
  language: string | null;
  last_activity_at: string | null;
  created_at: string;
  flow?: {
    id: number;
    name: string;
    slug: string;
    is_default: boolean;
  } | null;
  current_node?: {
    id: number;
    key: string;
    title: string | null;
    node_type: string;
  } | null;
}

export default function WhatsAppSessionsPage() {
  const router = useRouter();
  const isAdmin = useIsAdmin();
  const [sessions, setSessions] = useState<WhatsAppSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isAdmin) {
      router.push("/dashboard");
      return;
    }
    loadSessions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin]);

  const loadSessions = async () => {
    try {
      setLoading(true);
      const response: any = await apiService.get("/api/admin/whatsapp/sessions");
      if (response.success) {
        setSessions(response.sessions);
      }
    } catch (error) {
      console.error("Failed to load sessions", error);
    } finally {
      setLoading(false);
    }
  };

  if (!isAdmin) {
    return null;
  }

  return (
    <Layout>
      <div className="container mx-auto p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold">WhatsApp Sessions</h1>
            <p className="text-muted-foreground mt-1">
              Track where each phone number is in the flow and spot drop-off
              points quickly.
            </p>
          </div>
          <Button variant="outline" onClick={loadSessions} disabled={loading}>
            <RefreshCcw className="w-4 h-4 mr-2" />
            Refresh
          </Button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="h-8 w-8 animate-spin" />
          </div>
        ) : (
          <Card className="p-0 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-border text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="px-4 py-2 text-left font-medium">Phone</th>
                    <th className="px-4 py-2 text-left font-medium">Flow</th>
                    <th className="px-4 py-2 text-left font-medium">Current Node</th>
                    <th className="px-4 py-2 text-left font-medium">Node Type</th>
                    <th className="px-4 py-2 text-left font-medium">Last Activity</th>
                    <th className="px-4 py-2 text-left font-medium">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {sessions.length === 0 ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-4 py-6 text-center text-muted-foreground"
                      >
                        No sessions yet. They will appear as soon as someone messages
                        your WhatsApp number.
                      </td>
                    </tr>
                  ) : (
                    sessions.map((session) => (
                      <tr key={session.id}>
                        <td className="px-4 py-3 font-mono">
                          {session.phone_number}
                        </td>
                        <td className="px-4 py-3">
                          {session.flow ? (
                            <div className="flex items-center gap-2">
                              <span>{session.flow.name}</span>
                              {session.flow.is_default && (
                                <Badge variant="secondary">Default</Badge>
                              )}
                            </div>
                          ) : (
                            <span className="text-muted-foreground">Unassigned</span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {session.current_node ? (
                            <>
                              <div className="font-medium">
                                {session.current_node.title ||
                                  session.current_node.key}
                              </div>
                              <div className="text-xs text-muted-foreground">
                                {session.current_node.key}
                              </div>
                            </>
                          ) : (
                            <span className="text-muted-foreground">Not set</span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {session.current_node ? (
                            <Badge variant="outline">
                              {session.current_node.node_type}
                            </Badge>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {session.last_activity_at
                            ? new Date(session.last_activity_at).toLocaleString()
                            : "—"}
                        </td>
                        <td className="px-4 py-3 text-muted-foreground">
                          {new Date(session.created_at).toLocaleDateString()}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </Layout>
  );
}



