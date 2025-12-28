"use client";

import * as React from "react";
import { Layout } from "@/components/layout/layout";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { CheckCircle, XCircle } from "lucide-react";
import { apiService } from "@/services/api";
import { useToast } from "@/components/ui/toast";
import Image from "next/image";

export default function ConnectionsPage() {
  const [connected, setConnected] = React.useState<boolean>(true);
  const [reingesting, setReingesting] = React.useState<boolean>(false);
  const { show, dismiss } = useToast();
  const currentToastId = React.useRef<string | null>(null);

  const handleReingest = async () => {
    // Ask for confirmation
    const confirmed = window.confirm(
      "Are you sure you want to reingest the data?"
    );
    if (!confirmed) return;

    setReingesting(true);

    // show sticky in-progress toast
    if (!currentToastId.current) {
      currentToastId.current = show({
        title: "Reingesting...",
        description: "This may take a few minutes. Please wait.",
        type: "info",
        duration: 0,
      });
    }

    try {
      console.log("Calling reingestNotion API...");
      const resp = await apiService.reingestNotion();
      console.log("notion reingest response:", resp);

      // dismiss the in-progress toast
      if (currentToastId.current) {
        dismiss(currentToastId.current);
        currentToastId.current = null;
      }

      // Normalize different backend response shapes and field names.
      // Backend may return: { deleted_chunks, reingested_chunks, message, status: 'success' }
      const anyResp = resp as any;

      // Prefer multiple possible keys (camelCase or snake_case)
      const deleted =
        (anyResp.deleted as number) ??
        (anyResp.deleted_chunks as number) ??
        (anyResp.deletedChunks as number) ??
        0;

      const reingestedCount =
        (anyResp.reingested as number) ??
        (anyResp.reingested_chunks as number) ??
        (anyResp.reingestedChunks as number) ??
        0;

      const statusSuccess =
        anyResp.success === true ||
        (typeof anyResp.status === "string" &&
          anyResp.status.toLowerCase() === "success");

      if (statusSuccess || deleted > 0 || reingestedCount > 0) {
        const msg = anyResp.message ? ` ${anyResp.message}` : "";
        show({
          title: "Reingest complete",
          description: `Deleted ${deleted} chunks and reingested ${reingestedCount} chunks successfully.${msg}`,
          type: "success",
        });
      } else {
        const msg = anyResp.message || "Reingest failed";
        show({ title: "Reingest failed", description: msg, type: "error" });
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to reingest";
      console.error(err);

      // Dismiss the in-progress toast if it's still visible so it doesn't linger
      if (currentToastId.current) {
        dismiss(currentToastId.current);
        currentToastId.current = null;
      }

      show({ title: "Reingest failed", description: message, type: "error" });
    } finally {
      setReingesting(false);
    }
  };

  return (
    <Layout>
      <div className="container mx-auto p-6 max-w-4xl">
        <div className="mb-8 animate-fadeIn">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-slate-900 to-slate-600 bg-clip-text text-transparent">
            Connections
          </h1>
          <p className="text-slate-600 dark:text-slate-400 mt-2">
            Manage your integrations and data sources
          </p>
        </div>

        <Card className="p-6 bg-white/90 dark:bg-slate-800/90 backdrop-blur-sm border-slate-200/70 dark:border-slate-700/60 hover:shadow-xl transition-all duration-300 animate-slideUp">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-4">
              <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-slate-200 to-slate-100 dark:from-slate-800 dark:to-slate-700 flex items-center justify-center animate-pulse shadow-lg shadow-slate-900/20">
                {/* Project-provided Notion icon */}
                <Image src="/notion.svg" alt="Notion" width={28} height={28} />
              </div>

              <div>
                <div className="text-lg font-semibold">Notion</div>
                <div className="text-sm text-slate-600 dark:text-slate-400">
                  Notion workspace integration
                </div>
              </div>
            </div>

            <div className="flex items-center space-x-4">
              <div className="flex items-center space-x-2">
                {connected ? (
                  <Badge className="bg-gradient-to-r from-teal-100 to-green-100 text-teal-800 dark:from-teal-900/30 dark:to-green-900/30 dark:text-teal-300 font-semibold animate-pulse">
                    <CheckCircle className="h-4 w-4 mr-1" />
                    Connected
                  </Badge>
                ) : (
                  <Badge className="bg-red-50 text-red-700 dark:bg-red-900/20 dark:text-red-300">
                    <XCircle className="h-4 w-4 mr-1" />
                    Not Connected
                  </Badge>
                )}
              </div>

              <Button
                variant="nexus"
                size="sm"
                onClick={handleReingest}
                loading={reingesting}
              >
                Reingest
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </Layout>
  );
}
