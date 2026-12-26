"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Pencil, Plus, Power, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import {
  ApiError,
  api,
  type JSONTestResult,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

function MappingRow({
  sourcePath,
  targetField,
  required,
  transform,
  remove,
  idx,
}: {
  sourcePath: string;
  targetField: string;
  required: boolean;
  transform: string | null;
  remove: () => void;
  idx: number;
}) {
  const transforms = [
    { value: "iso8601", label: "ISO 8601 date" },
    { value: "float", label: "Float" },
    { value: "int", label: "Integer" },
    { value: "strip", label: "Strip whitespace" },
    { value: "null", label: "Passthrough" },
  ];

  return (
    <Card key={idx} className="p-3 space-y-2">
      <div className="flex gap-2">
        <input
          className="flex-1 h-10 rounded-md border border-input px-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          value={sourcePath}
          placeholder="$.items[0]"
          dir="ltr"
          readOnly
        />
        <select
          className="h-10 rounded-md border border-input px-2"
          value={transform ?? "null"}
        >
          {transforms.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
        <Button variant="ghost" onClick={remove}>
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </Card>
  );
}

type FormState = {
  name: string;
  category: string;
  endpoint: string;
  method: "GET" | "POST";
  headersText: string;
  auth_type: "none" | "bearer" | "basic" | "api_key";
  auth_token: string;
  auth_username: string;
  auth_password: string;
  auth_header_name: string;
  auth_header_value: string;
  record_path: string;
  field_mappings: { source_path: string; target_field: string; required: boolean; transform: string | null }[];
  refresh_interval: number;
  max_records: number;
  max_depth: number;
  max_bytes: number;
  enabled: boolean;
};

const emptyForm: FormState = {
  name: "",
  category: "news",
  endpoint: "",
  method: "GET",
  headersText: "",
  auth_type: "none",
  auth_token: "",
  auth_username: "",
  auth_password: "",
  auth_header_name: "",
  auth_header_value: "",
  record_path: "",
  field_mappings: [],
  refresh_interval: 3600,
  max_records: 100,
  max_depth: 5,
  max_bytes: 10485760,
  enabled: true,
};

const categoryOptions = [
  { value: "news", label: "News" },
  { value: "events", label: "Events" },
  { value: "social", label: "Social" },
  { value: "geolocation", label: "Geolocation" },
  { value: "cameras", label: "Cameras" },
  { value: "satellites", label: "Satellites" },
  { value: "maritime", label: "Maritime" },
  { value: "aviation", label: "Aviation" },
  { value: "disasters", label: "Disasters" },
  { value: "weather", label: "Weather" },
  { value: "environment", label: "Environment" },
  { value: "other", label: "Other" },
];

export default function JsonSourcesPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  // Auth type of the source being edited, so an edit that doesn't touch
  // the (never-returned) secret fields keeps the stored credential.
  const [editingAuthType, setEditingAuthType] = useState<FormState["auth_type"] | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [testResult, setTestResult] = useState<JSONTestResult | null>(null);
  const [deleteConfirming, setDeleteConfirming] = useState<number | null>(null);

  const sources = useQuery({
    queryKey: ["json-sources"],
    queryFn: () => api.getJsonSources(),
    staleTime: 30000,
  });

  const me = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    retry: false,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["json-sources"] });
  };

  const handleError = (err: unknown) => {
    if (err instanceof ApiError && err.status === 403) {
      setNotice({ ok: false, text: t("js_permissionDenied") });
    } else if (err instanceof ApiError && err.status === 401) {
      setNotice({ ok: false, text: t("js_authRequired") });
    } else if (err instanceof ApiError) {
      setNotice({ ok: false, text: err.message });
    } else {
      setNotice({ ok: false, text: String(err) });
    }
  };

  const saveMut = useMutation({
    mutationFn: (input: any) =>
      editingId
        ? api.updateJsonSource(editingId, input)
        : api.createJsonSource(input),
    onSuccess: () => {
      setForm(emptyForm);
      setEditingId(null);
      setEditingAuthType(null);
      setFormOpen(false);
      setNotice(null);
      invalidate();
    },
    onError: handleError,
  });

  const toggleMut = useMutation({
    mutationFn: (id: number) => api.updateJsonSource(id, { enabled: true }),
    onSuccess: invalidate,
    onError: handleError,
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteJsonSource(id),
    onSuccess: invalidate,
    onError: handleError,
  });

  const testMut = useMutation({
    mutationFn: (id: number) => api.testJsonSource(id),
    onSuccess: (result) => {
      setTestResult(result);
      setNotice({
        ok: result.connected,
        text: result.error || (result.connected ? t("js_testOk") : t("js_testFail")),
      });
    },
    onError: (err) => {
      setNotice({ ok: false, text: err instanceof ApiError ? err.message : t("js_testFail") });
    },
  });

  const previewMut = useMutation({
    mutationFn: (id: number) => api.previewJsonSource(id, 10),
    onSuccess: (result) => {
      setTestResult(result);
    },
    onError: (err) => {
      setNotice({ ok: false, text: err instanceof ApiError ? err.message : t("js_testFail") });
    },
  });

  const buildFormInput = () => {
    const auth_config: Record<string, string> = {};
    if (form.auth_type === "bearer" && form.auth_token) auth_config.token = form.auth_token;
    if (form.auth_type === "basic" && form.auth_username && form.auth_password) {
      auth_config.username = form.auth_username;
      auth_config.password = form.auth_password;
    }
    if (form.auth_type === "api_key" && form.auth_header_name && form.auth_header_value) {
      // Canonical backend contract: {header, value} — the header NAME is
      // a field, never a dynamic config key (legacy shape is normalized
      // server-side for old clients, but new writes are canonical).
      auth_config.header = form.auth_header_name.trim();
      auth_config.value = form.auth_header_value;
    }

    let headers: Record<string, string> = {};
    if (form.headersText.trim()) {
      try {
        headers = JSON.parse(form.headersText);
      } catch {
        setNotice({ ok: false, text: t("js_invalidJson") });
        return null;
      }
    }

    // When editing and the auth section was not changed (same type and
    // no credential typed), omit the auth fields entirely so the stored
    // secret — which the API never returns — survives the PATCH.
    // (Renaming the header also requires re-entering the value.)
    const authUntouched =
      editingId !== null &&
      editingAuthType !== null &&
      form.auth_type === editingAuthType &&
      !form.auth_token &&
      !form.auth_username &&
      !form.auth_password &&
      !form.auth_header_value;

    return {
      name: form.name,
      category: form.category,
      endpoint: form.endpoint,
      method: form.method,
      headers,
      ...(authUntouched
        ? {}
        : {
            auth_type: form.auth_type === "none" ? null : form.auth_type,
            auth_config,
          }),
      record_path: form.record_path,
      field_mappings: form.field_mappings.map((fm) => ({
        source_path: fm.source_path,
        target_field: fm.target_field,
        required: fm.required,
        transform: fm.transform,
      })),
      refresh_interval_seconds: form.refresh_interval,
      max_records_per_fetch: form.max_records,
      max_nesting_depth: form.max_depth,
      max_response_bytes: form.max_bytes,
      enabled: form.enabled,
    };
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const input = buildFormInput();
    if (input) saveMut.mutate(input);
  };

  const startEdit = (s: any) => {
    setEditingId(s.id);
    // Backend now returns the canonical contract, but map the legacy
    // "apikey" defensively for any cached/older payload.
    const normalizedAuthType = (
      s.auth_type === "apikey" ? "api_key" : s.auth_type
    ) as FormState["auth_type"] | null;
    setEditingAuthType(normalizedAuthType || "none");
    setFormOpen(true);
    setForm({
      name: s.name,
      category: s.category,
      endpoint: s.endpoint,
      method: s.method,
      headersText: s.headers ? JSON.stringify(s.headers, null, 2) : "",
      auth_type: normalizedAuthType || "none",
      auth_token: "",
      auth_username: "",
      auth_password: "",
      // Header NAME is returned by the API; the secret value never is.
      auth_header_name: s.auth_header_name || "",
      auth_header_value: "",
      record_path: s.record_path,
      field_mappings: s.field_mappings || [],
      refresh_interval: s.refresh_interval_seconds,
      max_records: s.max_records_per_fetch,
      max_depth: s.max_nesting_depth,
      max_bytes: s.max_response_bytes,
      enabled: s.enabled,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const startNew = () => {
    setEditingId(null);
    setEditingAuthType(null);
    setForm(emptyForm);
    setFormOpen(!formOpen);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold tracking-tight">{t("js_title")}</h1>
        <div className="flex items-center gap-2 text-sm">
          {me.data ? (
            <span className="text-muted-foreground">
              <bdi className="font-medium text-foreground">{me.data.email}</bdi>
            </span>
          ) : (
            <Badge variant="outline">{t("js_authRequired")}</Badge>
          )}
        </div>
      </div>

      {notice && (
        <Card className={cn("p-3 text-sm", notice.ok ? "border-emerald-500/50 text-emerald-400" : "border-destructive/60 text-destructive")}>
          {notice.text}
        </Card>
      )}

      {me.isPending ? (
        <LoadingState rows={3} />
      ) : me.isError ? (
        <ErrorState onRetry={() => void me.refetch()} />
      ) : (
        <div className="space-y-4">
          <Card className="p-4 space-y-3">
            <button
              type="button"
              className="flex w-full items-center gap-2 font-semibold text-start"
              aria-expanded={formOpen}
              onClick={() => setFormOpen((v) => !v)}
            >
              {editingId ? <Pencil className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
              {editingId ? t("js_edit") : t("js_newSource")}
              <ChevronDown className={`ms-auto h-4 w-4 transition-transform ${formOpen ? "rotate-180" : ""}`} />
            </button>
            {formOpen && (
              <form className="grid gap-4" onSubmit={submit}>
                <div className="space-y-2">
                  <label className="text-sm font-medium text-muted-foreground">{t("js_name")}</label>
                  <input
                    className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    required
                    dir="ltr"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_category")}</label>
                    <select
                      className="h-10 rounded-md border border-input px-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.category}
                      onChange={(e) => setForm({ ...form, category: e.target.value })}
                    >
                      {categoryOptions.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_endpoint")}</label>
                    <input
                      className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.endpoint}
                      onChange={(e) => setForm({ ...form, endpoint: e.target.value })}
                      required
                      placeholder="https://example.com/api/..."
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_method")}</label>
                    <select
                      className="h-10 rounded-md border border-input px-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.method}
                      onChange={(e) => setForm({ ...form, method: e.target.value as any })}
                    >
                      <option value="GET">GET</option>
                      <option value="POST">POST</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="text-sm font-medium text-muted-foreground">{t("js_recordPath")}</label>
                  <input
                    className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                    value={form.record_path}
                    onChange={(e) => setForm({ ...form, record_path: e.target.value })}
                    placeholder="$.items"
                    dir="ltr"
                  />
                </div>

                <div>
                  <label className="text-sm font-medium text-muted-foreground">{t("js_fieldMappings")}</label>
                  {form.field_mappings.length > 0 ? (
                    <div className="space-y-2">
                      {form.field_mappings.map((fm, idx) => (
                        <MappingRow
                          key={idx}
                          idx={idx}
                          sourcePath={fm.source_path}
                          targetField={fm.target_field}
                          required={fm.required}
                          transform={fm.transform}
                          remove={() => setForm((f) => ({ ...f, field_mappings: f.field_mappings.filter((_, i) => i !== idx) }))}
                        />
                      ))}
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setForm((f) => ({ ...f, field_mappings: [...f.field_mappings, { source_path: "", target_field: "", required: false, transform: null }] }))}
                      >
                        <Plus className="h-3.5 w-3.5" />
                        {t("js_mappingAdd")}
                      </Button>
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">{t("js_mappingNoMappings")}</p>
                  )}
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium text-muted-foreground">{t("js_authType")}</label>
                  <select
                    className="h-10 rounded-md border border-input px-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                    value={form.auth_type}
                    onChange={(e) => setForm({ ...form, auth_type: e.target.value as any })}
                  >
                    <option value="none">{t("js_authTypeNone")}</option>
                    <option value="bearer">{t("js_authTypeBearer")}</option>
                    <option value="basic">{t("js_authTypeBasic")}</option>
                    <option value="api_key">{t("js_authTypeApiKey")}</option>
                  </select>

                  {form.auth_type === "bearer" && (
                    <div className="mt-2">
                      <label className="text-xs text-muted-foreground">{t("js_authToken")}</label>
                      <input
                        className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        value={form.auth_token}
                        onChange={(e) => setForm({ ...form, auth_token: e.target.value })}
                        placeholder="Bearer token"
                        dir="ltr"
                      />
                    </div>
                  )}

                  {form.auth_type === "basic" && (
                    <div className="mt-2 space-y-1">
                      <label className="text-xs text-muted-foreground">{t("js_authUsername")}</label>
                      <input
                        className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        value={form.auth_username}
                        onChange={(e) => setForm({ ...form, auth_username: e.target.value })}
                        dir="ltr"
                      />
                      <label className="text-xs text-muted-foreground">{t("js_authPassword")}</label>
                      <input
                        className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        value={form.auth_password}
                        onChange={(e) => setForm({ ...form, auth_password: e.target.value })}
                        type="password"
                        dir="ltr"
                      />
                    </div>
                  )}

                  {form.auth_type === "api_key" && (
                    <div className="mt-2 space-y-1">
                      <label className="text-xs text-muted-foreground">{t("js_authHeaderName")}</label>
                      <input
                        className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        value={form.auth_header_name}
                        onChange={(e) => setForm({ ...form, auth_header_name: e.target.value })}
                        dir="ltr"
                      />
                      <label className="text-xs text-muted-foreground">{t("js_authHeaderValue")}</label>
                      <input
                        className="w-full rounded-md border border-input px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        value={form.auth_header_value}
                        onChange={(e) => setForm({ ...form, auth_header_value: e.target.value })}
                        dir="ltr"
                      />
                    </div>
                  )}

                  {form.auth_type !== "none" && (
                    <p className="text-xs text-muted-foreground mt-1">{t("js_authHint")}</p>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_refreshInterval")}</label>
                    <input
                      type="number"
                      className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.refresh_interval}
                      onChange={(e) => setForm({ ...form, refresh_interval: Math.max(60, Math.min(86400, Number(e.target.value) || 3600)) })}
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_maxRecords")}</label>
                    <input
                      type="number"
                      className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.max_records}
                      onChange={(e) => setForm({ ...form, max_records: Math.max(1, Math.min(1000, Number(e.target.value) || 100)) })}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_maxDepth")}</label>
                    <input
                      type="number"
                      className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.max_depth}
                      onChange={(e) => setForm({ ...form, max_depth: Math.max(1, Math.min(20, Number(e.target.value) || 5)) })}
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-muted-foreground">{t("js_maxBytes")}</label>
                    <input
                      type="number"
                      className="h-10 rounded-md border border-input px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      value={form.max_bytes}
                      onChange={(e) => setForm({ ...form, max_bytes: Math.max(1024, Math.min(10485760, Number(e.target.value) || 10485760)) })}
                    />
                  </div>
                </div>

                <div className="flex gap-3">
                  <Button type="submit" disabled={saveMut.isPending}>
                    {editingId ? t("js_updated") : t("js_created")}
                  </Button>
                  <Button variant="outline" onClick={() => {
                    setFormOpen(false);
                    setEditingId(null);
                    setForm(emptyForm);
                  }}>
                    {t("js_cancel")}
                  </Button>
                </div>
              </form>
            )}
          </Card>

          {testResult && (
            <Card className="p-3" style={{ borderColor: testResult.connected ? "var(--primary)" : "destructive" }}>
              <div className="flex items-center gap-2">
                <Badge variant={testResult.connected ? "accent" : "destructive"}>
                  {testResult.connected ? t("js_testOk") : t("js_testFail")}
                </Badge>
                {testResult.error && <span className="text-sm text-destructive">{testResult.error}</span>}
              </div>
              {testResult.sample_records && testResult.sample_records.length > 0 && (
                <div className="mt-2 text-xs">
                  <strong>{t("js_sampleRecords")}:</strong> {testResult.sample_records.length}
                </div>
              )}
              {testResult.connected && testResult.status_code && (
                <div className="mt-2 text-xs">
                  <strong>{t("js_connected")}:</strong> {t("js_tested")} · Status: {testResult.status_code}
                </div>
              )}
            </Card>
          )}

          {sources.isPending ? (
            <LoadingState rows={3} />
          ) : sources.isError ? (
            <ErrorState onRetry={() => void sources.refetch()} />
          ) : sources.data.length === 0 ? (
            <EmptyState />
          ) : (
            <div className="space-y-3">
              {sources.data.map((s) => (
                <Card key={s.id} className="p-4 border-t">
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                    <div className="flex flex-col sm:flex-row gap-1">
                      <span className="font-semibold">{s.name}</span>
                      <Badge variant="outline" className="text-xs">
                        {s.category}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="secondary" className="text-xs">
                        {s.method} {s.endpoint}
                      </Badge>
                      <Badge variant={s.enabled ? "default" : "secondary"} className="text-xs">
                        {s.enabled ? t("js_enabled") : t("js_disabled")}
                      </Badge>
                    </div>
                  </div>
                  <p className="mt-1 truncate text-xs text-muted-foreground" dir="ltr">{s.endpoint}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {t("js_lastSync")}: {s.last_sync_at ?? t("js_never")}
                    {s.error_count > 0 && " · " + t("js_errors") + ": " + s.error_count}
                  </p>
                  <div className="mt-2 flex gap-1">
                    <Button size="sm" variant="outline" onClick={() => startEdit(s)} title={t("js_edit")}>
                      <Pencil className="h-3.5 w-3.5" />
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => toggleMut.mutate(s.id)}>
                      <Power className="h-3.5 w-3.5" />
                      {s.enabled ? t("js_disable") : t("js_enable")}
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => testMut.mutate(s.id)}>
                      <Power className="h-3.5 w-3.5" />
                      {t("js_test")}
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => previewMut.mutate(s.id)}>
                      <ChevronDown className="h-3.5 w-3.5" />
                      {t("js_preview")}
                    </Button>
                    <Button size="sm" variant="outline" className="text-destructive hover:text-destructive" onClick={() => setDeleteConfirming(s.id)} title={t("js_delete")}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}

          {deleteConfirming && (
            <Card className="p-6 max-w-sm mx-auto">
              <h3 className="text-semibold mb-2">{t("js_deleteConfirm")}</h3>
              <p className="text-muted-foreground mb-4">{t("js_deleteBody")}</p>
              <div className="flex gap-3">
                <Button variant="destructive" onClick={() => {
                  deleteMut.mutate(deleteConfirming);
                  setDeleteConfirming(null);
                }}>{t("js_delete")}</Button>
                <Button variant="outline" onClick={() => setDeleteConfirming(null)}>{t("js_cancel")}</Button>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}