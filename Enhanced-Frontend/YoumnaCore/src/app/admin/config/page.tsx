"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useIsAdmin } from "@/contexts/AuthContext";
import { apiService } from "@/services/api";
import { Layout } from "@/components/layout/layout";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Loader2,
  Settings,
  Database,
  Mail,
  Server,
  RefreshCw,
  AlertCircle,
  CheckCircle,
  Eye,
  EyeOff,
  Copy,
  Key,
  Search,
} from "lucide-react";
import type { SystemConfiguration } from "@/types";
import {
  decryptConfigValue,
  isEncryptedValue,
  getEncryptedDisplayValue,
} from "@/utils/decryptConfig";

interface ConfigItem {
  key: string;
  label: string;
  value: string | number | boolean | object;
  section: string;
  sensitive?: boolean;
  copyable?: boolean;
  encrypted?: boolean;
}

const ConfigField: React.FC<{
  item: ConfigItem;
  decryptionKey: string;
}> = ({ item, decryptionKey }) => {
  const [showValue, setShowValue] = useState(!item.sensitive);
  const [copied, setCopied] = useState(false);
  const [decryptedValue, setDecryptedValue] = useState<string | null>(null);
  const [isDecrypting, setIsDecrypting] = useState(false);

  const isEncrypted =
    item.encrypted ||
    (typeof item.value === "string" && isEncryptedValue(item.value));

  const handleCopy = async () => {
    const textToCopy =
      decryptedValue ||
      (typeof item.value === "object"
        ? JSON.stringify(item.value, null, 2)
        : String(item.value));
    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error("Failed to copy:", err);
    }
  };

  const handleDecrypt = async () => {
    if (typeof item.value !== "string" || !isEncryptedValue(item.value)) return;
    setIsDecrypting(true);
    try {
      const result = decryptConfigValue(item.value, decryptionKey);
      if (result.success) {
        setDecryptedValue(result.value || "");
        setShowValue(true);
      }
    } catch (error) {
      console.error("Decryption error:", error);
    } finally {
      setIsDecrypting(false);
    }
  };

  const displayValue = () => {
    if (isEncrypted && decryptedValue) return decryptedValue;
    if (typeof item.value === "object")
      return JSON.stringify(item.value, null, 2);
    if (typeof item.value === "boolean") return item.value ? "Yes" : "No";
    if (isEncrypted && typeof item.value === "string")
      return getEncryptedDisplayValue(item.value);
    return String(item.value);
  };

  return (
    <div className="flex items-center justify-between p-4 bg-gradient-to-r from-slate-50 to-blue-50/40 dark:from-slate-800 dark:to-blue-900/10 rounded-xl hover:shadow-md transition-all duration-300 border border-blue-100/60 dark:border-blue-800/40">
      <div className="flex-1 min-w-0">
        <div className="text-sm font-semibold text-slate-900 dark:text-white truncate">
          {item.label}
        </div>
      </div>
      <div className="flex items-center gap-2 ml-4">
        <div className="text-sm font-mono text-slate-700 dark:text-slate-300 max-w-xs truncate">
          {showValue
            ? displayValue()
            : isEncrypted
            ? "ENCRYPTED:••••••••"
            : "••••••••"}
        </div>
        <div className="flex items-center gap-1">
          {isEncrypted && !decryptedValue && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleDecrypt}
              disabled={isDecrypting}
              className="h-6 w-6 p-0"
            >
              {isDecrypting ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Key className="h-3 w-3" />
              )}
            </Button>
          )}
          {item.sensitive && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowValue(!showValue)}
              className="h-6 w-6 p-0"
            >
              {showValue ? (
                <EyeOff className="h-3 w-3" />
              ) : (
                <Eye className="h-3 w-3" />
              )}
            </Button>
          )}
          {item.copyable && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleCopy}
              className="h-6 w-6 p-0"
            >
              {copied ? (
                <CheckCircle className="h-3 w-3 text-green-600" />
              ) : (
                <Copy className="h-3 w-3" />
              )}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};

export default function AdminConfigPage() {
  const isAdmin = useIsAdmin();
  const router = useRouter();
  const [config, setConfig] = useState<SystemConfiguration | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  // Read decryption key from env, fallback to default (same as backend)
  const decryptionKey = process.env.NEXT_PUBLIC_ADMIN_CONFIG_SECRET || "admin-config-secret-key-2024";

  useEffect(() => {
    if (!isAdmin) router.push("/dashboard");
  }, [isAdmin, router]);

  useEffect(() => {
    if (isAdmin) fetchConfiguration();
  }, [isAdmin]);

  const fetchConfiguration = async () => {
    setLoading(true);
    setError("");
    try {
      const result = await apiService.getSystemConfiguration();
      if (result.success && result.data) {
        setConfig(result.data.config);
      } else {
        setError(result.error || "Failed to load system configuration");
      }
    } catch (err) {
      setError("Failed to load system configuration");
    } finally {
      setLoading(false);
    }
  };

  const configItems: ConfigItem[] = useMemo(() => {
    if (!config) return [];
    const items: ConfigItem[] = [];

    if (config.environment) {
      items.push(
        {
          key: "python_version",
          label: "Python Version",
          value: config.environment.python_version || "Not available",
          section: "Environment",
        },
        {
          key: "flask_debug",
          label: "Debug Mode",
          value: config.environment.flask_debug || false,
          section: "Environment",
        },
        {
          key: "working_directory",
          label: "Working Directory",
          value:
            config.environment.current_working_directory || "Not available",
          section: "Environment",
        },
        {
          key: "env_vars_count",
          label: "Environment Variables",
          value: config.environment.environment_variables_count || 0,
          section: "Environment",
        }
      );
    }

    if (config.database) {
      // Relational DB summary items (non-sensitive + encrypted connection string)
      if ((config.database as any).relational) {
        const r: any = (config.database as any).relational;
        items.push(
          {
            key: "rel_db_type",
            label: "Relational DB Type",
            value: r.type || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_name",
            label: "Database Name",
            value: r.database_name || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_host",
            label: "Host",
            value: r.host || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_port",
            label: "Port",
            value: r.port || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_user",
            label: "User",
            value: r.user || "unknown",
            section: "Relational Database",
            sensitive: true,
          },
          {
            key: "rel_db_status",
            label: "Status",
            value: r.status || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_version",
            label: "Server Version",
            value: r.server_version || "unknown",
            section: "Relational Database",
          },
          {
            key: "rel_db_connection_string",
            label: "Connection String",
            value: r.connection_string || "Not configured",
            section: "Relational Database",
            sensitive: true,
            copyable: true,
            encrypted: typeof r.connection_string === "string" && r.connection_string.startsWith("ENCRYPTED:")
          },
        );
      }
      items.push({
        key: "current_database",
        label: "Current Database",
        value: config.database.current_database || "Not configured",
        section: "Database",
      });
      if (config.database.database_configs) {
        Object.entries(config.database.database_configs).forEach(
          ([dbType, dbConfig]) => {
            if (dbConfig) {
              Object.entries(dbConfig).forEach(([key, value]) => {
                items.push({
                  key: `${dbType}_${key}`,
                  label: `${
                    dbType.charAt(0).toUpperCase() + dbType.slice(1)
                  } ${key.replace(/_/g, " ")}`,
                  value: value as string | number | boolean | object,
                  section: "Database",
                  sensitive: key.includes("key") || key.includes("token"),
                  copyable: true,
                  encrypted: key.includes("key") || key.includes("token"),
                });
              });
            }
          }
        );
      }
    }

    if (config.llm_providers) {
      Object.entries(config.llm_providers).forEach(
        ([provider, providerConfig]) => {
          if (providerConfig) {
            Object.entries(providerConfig).forEach(([key, value]) => {
              items.push({
                key: `${provider}_${key}`,
                label: `${
                  provider.charAt(0).toUpperCase() + provider.slice(1)
                } ${key.replace(/_/g, " ")}`,
                value: value as string | number | boolean | object,
                section: "LLM Providers",
                sensitive: key.includes("key"),
                copyable: true,
                encrypted: key.includes("key"),
              });
            });
          }
        }
      );
    }

    if (config.email_service) {
      items.push(
        {
          key: "email_configured",
          label: "Email Configured",
          value: config.email_service.is_configured || false,
          section: "Email Service",
        },
        {
          key: "from_email",
          label: "From Email",
          value: config.email_service.from_email || "Not configured",
          section: "Email Service",
        },
        {
          key: "from_name",
          label: "From Name",
          value: config.email_service.from_name || "Not configured",
          section: "Email Service",
        },
        {
          key: "frontend_url",
          label: "Frontend URL",
          value: config.email_service.frontend_url || "Not configured",
          section: "Email Service",
        },
        {
          key: "email_api_key",
          label: "API Key",
          value: config.email_service.api_key || "Not configured",
          section: "Email Service",
          sensitive: true,
          copyable: true,
          encrypted: config.email_service.api_key?.startsWith("ENCRYPTED:"),
        }
      );
    }

    if (config.application_settings) {
      items.push(
        {
          key: "flask_host",
          label: "Flask Host",
          value: config.application_settings.flask_host || "Not configured",
          section: "Application",
        },
        {
          key: "flask_port",
          label: "Flask Port",
          value: config.application_settings.flask_port || "Not configured",
          section: "Application",
        },
        {
          key: "debug_mode",
          label: "Debug Mode",
          value: config.application_settings.debug_mode || false,
          section: "Application",
        },
        {
          key: "cors_origins",
          label: "CORS Origins",
          value: config.application_settings.cors_origins || [],
          section: "Application",
        }
      );
    }

    if (config.rag_settings) {
      items.push(
        {
          key: "embedding_model",
          label: "Embedding Model",
          value: config.rag_settings.embedding_model || "Not configured",
          section: "RAG Settings",
        },
        {
          key: "chunk_size",
          label: "Chunk Size",
          value: config.rag_settings.chunk_size || "Not configured",
          section: "RAG Settings",
        },
        {
          key: "chunk_overlap",
          label: "Chunk Overlap",
          value: config.rag_settings.chunk_overlap || "Not configured",
          section: "RAG Settings",
        },
        {
          key: "top_k",
          label: "Top K",
          value: config.rag_settings.top_k || "Not configured",
          section: "RAG Settings",
        },
        {
          key: "index_name",
          label: "Index Name",
          value: config.rag_settings.index_name || "Not configured",
          section: "RAG Settings",
        }
      );
    }

    if (config.environment_variables) {
      Object.entries(config.environment_variables).forEach(([key, value]) => {
        items.push({
          key: `env_${key}`,
          label: key,
          value: value,
          section: "Environment Variables",
          sensitive:
            key.toLowerCase().includes("key") ||
            key.toLowerCase().includes("secret"),
          copyable: true,
          encrypted:
            key.toLowerCase().includes("key") ||
            key.toLowerCase().includes("secret"),
        });
      });
    }

    return items;
  }, [config]);

  const filteredItems = useMemo(() => {
    if (!searchQuery) return configItems;
    return configItems.filter(
      (item) =>
        item.label.toLowerCase().includes(searchQuery.toLowerCase()) ||
        item.key.toLowerCase().includes(searchQuery.toLowerCase()) ||
        item.section.toLowerCase().includes(searchQuery.toLowerCase())
    );
  }, [configItems, searchQuery]);

  const groupedItems = useMemo(() => {
    const groups: Record<string, ConfigItem[]> = {};
    filteredItems.forEach((item) => {
      if (!groups[item.section]) groups[item.section] = [];
      groups[item.section].push(item);
    });
    return groups;
  }, [filteredItems]);

  if (!isAdmin) return null;

  return (
    <Layout>
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 p-6 transition-all duration-500">
        <div className="max-w-6xl mx-auto">
          <div className="mb-8">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center">
                <div className="w-10 h-10 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center mr-3 ring-1 ring-slate-200 dark:ring-slate-700">
                  <Settings className="h-5 w-5 text-slate-800 dark:text-slate-200" />
                </div>
                <div>
                  <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
                    System Configuration
                  </h1>
                  <p className="text-slate-600 dark:text-slate-400">
                    Monitor and manage system settings
                  </p>
                </div>
              </div>
              <Button
                onClick={fetchConfiguration}
                disabled={loading}
                variant="outline"
                className="flex items-center gap-2"
              >
                {loading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw className="h-4 w-4" />
                )}
                Refresh
              </Button>
            </div>

            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search configuration..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10 bg-white dark:bg-slate-800"
              />
            </div>
          </div>

          {/* Relational Database Summary */}
          {config?.database && (config.database as any).relational && (
            <div className="mb-6 grid grid-cols-1 md:grid-cols-2 gap-4">
              <Card className="p-4 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-700 flex items-center justify-center">
                      <Database className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-slate-900 dark:text-white">Relational Database</div>
                      <div className="text-xs text-slate-600 dark:text-slate-400">Postgres connection</div>
                    </div>
                  </div>
                  <div className="text-xs px-2 py-0.5 rounded-full bg-green-600 text-white">
                    {((config.database as any).relational?.status) || "unknown"}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <div className="text-slate-500 dark:text-slate-400">DB Name</div>
                    <div className="font-medium text-slate-900 dark:text-white">{(config.database as any).relational?.database_name || "-"}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 dark:text-slate-400">Type</div>
                    <div className="font-medium text-slate-900 dark:text-white">{(config.database as any).relational?.type || "-"}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 dark:text-slate-400">Host</div>
                    <div className="font-medium text-slate-900 dark:text-white">{(config.database as any).relational?.host || "-"}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 dark:text-slate-400">Port</div>
                    <div className="font-medium text-slate-900 dark:text-white">{(config.database as any).relational?.port || "-"}</div>
                  </div>
                  <div className="col-span-2">
                    <ConfigField
                      item={{
                        key: "rel_db_connection_string",
                        label: "Connection String",
                        value: (config.database as any).relational?.connection_string || "Not configured",
                        section: "Relational Database",
                        sensitive: true,
                        copyable: true,
                        encrypted: typeof (config.database as any).relational?.connection_string === "string" && (config.database as any).relational?.connection_string.startsWith("ENCRYPTED:"),
                      }}
                      decryptionKey={decryptionKey}
                    />
                  </div>
                </div>
              </Card>
              <Card className="p-4 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                <div className="text-sm font-semibold text-slate-900 dark:text-white mb-2">Server Version</div>
                <div className="text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap">{(config.database as any).relational?.server_version || "-"}</div>
              </Card>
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

          {loading && !config && (
            <div className="flex justify-center items-center py-12">
              <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
            </div>
          )}

          {config && (
            <div className="space-y-4">
              {Object.entries(groupedItems).map(([section, items]) => (
                <Card key={section} className="p-4 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                  <div className="flex items-center mb-3">
                    <div className="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-700 flex items-center justify-center mr-3">
                      {section === "Environment" && (
                        <Server className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "Database" && (
                        <Database className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "LLM Providers" && (
                        <Settings className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "Email Service" && (
                        <Mail className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "Application" && (
                        <Settings className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "RAG Settings" && (
                        <Database className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                      {section === "Environment Variables" && (
                        <Server className="h-4 w-4 text-slate-700 dark:text-slate-300" />
                      )}
                    </div>
                    <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                      {section}
                    </h3>
                    <div className="ml-auto text-xs text-slate-500 dark:text-slate-400">
                      {items.length} items
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {items.map((item) => (
                      <ConfigField key={item.key} item={item} decryptionKey={decryptionKey} />
                    ))}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
