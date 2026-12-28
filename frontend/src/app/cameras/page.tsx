"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Plus, Power, Trash2, Video } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { AuthedImg } from "@/components/feed/authed-img";
import { CameraViewer } from "@/components/feed/camera-viewer";
import {
  api,
  type CameraItem,
  type CameraListResponse,
  type CameraSourceItem,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";

interface SourceForm {
  name: string;
  provider: string;
  base_url: string;
}
interface CameraForm {
  source_id: string;
  provider_camera_id: string;
  name: string;
  source_url: string;
  content_type: string;
  camera_type: string;
}

export default function CamerasPage() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();

  const [sourceForm, setSourceForm] = useState<SourceForm>({
    name: "", provider: "", base_url: "",
  });
  const [cameraForm, setCameraForm] = useState<CameraForm>({
    source_id: "", provider_camera_id: "", name: "", source_url: "",
    content_type: "snapshot", camera_type: "traffic",
  });
  const [openSource, setOpenSource] = useState(false);
  const [openCamera, setOpenCamera] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [viewing, setViewing] = useState<CameraItem | null>(null);  // Batch 42 live viewer
  const [camPage, setCamPage] = useState(1);  // Batch 47 pagination (ARGUS bulk)

  const sources = useQuery({ queryKey: ["camera-sources"], queryFn: () => api.getCameraSources({ active_only: true }) });
  const cameras = useQuery({ queryKey: ["cameras", camPage], queryFn: () => api.getCameras({ enabled_only: true, page: camPage, size: 100 }) });  // Batch 47

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["cameras"] });
    void queryClient.invalidateQueries({ queryKey: ["camera-sources"] });
  };

  const createSourceMut = useMutation({
    mutationFn: (p: { name: string; provider: string; base_url?: string | null }) =>
      api.createCameraSource(p),
    onSuccess: () => { setSourceForm({ name: "", provider: "", base_url: "" }); setOpenSource(false); invalidate(); setNotice({ ok: true, text: t("cam_sourceCreated") }); },
    onError: (e: any) => setNotice({ ok: false, text: e?.message ?? String(e) }),
  });
  const createCameraMut = useMutation({
    mutationFn: (p: {
      source_id: number; provider_camera_id: string; name: string; source_url?: string | null;
      content_type: string; camera_type: string;
    }) => api.createCamera(p),
    onSuccess: () => { setCameraForm({ source_id: "", provider_camera_id: "", name: "", source_url: "", content_type: "snapshot", camera_type: "traffic" }); setOpenCamera(false); invalidate(); setNotice({ ok: true, text: t("cam_cameraCreated") }); },
    onError: (e: any) => setNotice({ ok: false, text: e?.message ?? String(e) }),
  });

  const toggleMut = useMutation({
    mutationFn: (c: CameraItem) => api.updateCamera(c.id, { is_enabled: !c.is_enabled }),
    onSuccess: invalidate,
    onError: (e: any) => setNotice({ ok: false, text: e?.message ?? String(e) }),
  });
  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteCamera(id),
    onSuccess: invalidate,
    onError: (e: any) => setNotice({ ok: false, text: e?.message ?? String(e) }),
  });

  const srcItems = sources.data ?? [];
  const camItems = cameras.data?.items ?? [];
  const camMeta = cameras.data?.meta;  // Batch 47: server pagination totals
  const camTotal = camMeta?.total ?? camItems.length;
  const camPages = camMeta?.pages ?? 1;

  return (
    <div className="space-y-4">
      <PageHeader
        icon={Video}
        title={t("nav_cameras")}
        subtitle={t("page_cameras_subtitle")}
        actions={(
          <>
            <Button size="sm" onClick={() => setOpenSource((v) => !v)}><Plus className="me-1 h-3.5 w-3.5" />{t("cam_addSource")}</Button>
            <Button size="sm" disabled={srcItems.length === 0} onClick={() => setOpenCamera((v) => !v)}><Video className="me-1 h-3.5 w-3.5" />{t("cam_addCamera")}</Button>
          </>
        )}
      />

      {(camItems.length > 0 || srcItems.length > 0) && (
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { label: t("nav_cameras"), value: camTotal },
            { label: t("src_stateActive"), value: camTotal },  // enabled_only query: total == active
            { label: t("nav_sources"), value: srcItems.length },
          ].map((stat) => (
            <Card key={stat.label} className="surface-card p-4">
              <p className="text-xs text-muted-foreground">{stat.label}</p>
              <p className="num mt-1 font-mono text-2xl font-bold">{stat.value}</p>
            </Card>
          ))}
        </div>
      )}

      {notice && (
        <Card className={cn("p-3 text-sm", notice.ok ? "border-emerald-500/50 text-emerald-400" : "border-destructive/60 text-destructive")}>
          {notice.text}
        </Card>
      )}

      {/* Add camera source */}
      {openSource && (
        <Card className="surface-card p-4 space-y-3">
          <h3 className="text-sm font-semibold">{t("cam_addSource")}</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("name")}</label>
              <input className={inputCls} value={sourceForm.name} onChange={(e) => setSourceForm({ ...sourceForm, name: e.target.value })} />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("provider")}</label>
              <input className={inputCls} value={sourceForm.provider} onChange={(e) => setSourceForm({ ...sourceForm, provider: e.target.value })} placeholder="public-traffic-cams" />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_baseUrl")}</label>
              <input className={inputCls} value={sourceForm.base_url} onChange={(e) => setSourceForm({ ...sourceForm, base_url: e.target.value })} placeholder="https://example.com/cams" />
            </div>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => {
              if (!sourceForm.name || !sourceForm.provider) return;
              createSourceMut.mutate({ name: sourceForm.name, provider: sourceForm.provider, base_url: sourceForm.base_url || null });
            }} disabled={createSourceMut.isPending}>{t("src_create")}</Button>
            <Button variant="outline" onClick={() => setOpenSource(false)}>{t("src_cancel")}</Button>
          </div>
          <p className="text-[10px] text-muted-foreground">{t("cam_sourceNote")}</p>
        </Card>
      )}

      {/* Add camera */}
      {openCamera && (
        <Card className="surface-card p-4 space-y-3">
          <h3 className="text-sm font-semibold">{t("cam_addCamera")}</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_source")}</label>
              <select className={inputCls} value={cameraForm.source_id} onChange={(e) => setCameraForm({ ...cameraForm, source_id: e.target.value })}>
                <option value="">{t("all")}</option>
                {srcItems.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_providerCameraId")}</label>
              <input className={inputCls} value={cameraForm.provider_camera_id} onChange={(e) => setCameraForm({ ...cameraForm, provider_camera_id: e.target.value })} dir="ltr" />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("name")}</label>
              <input className={inputCls} value={cameraForm.name} onChange={(e) => setCameraForm({ ...cameraForm, name: e.target.value })} />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_streamUrl")}</label>
              <input className={inputCls} value={cameraForm.source_url} onChange={(e) => setCameraForm({ ...cameraForm, source_url: e.target.value })} placeholder="https://..." />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_contentType")}</label>
              <select className={inputCls} value={cameraForm.content_type} onChange={(e) => setCameraForm({ ...cameraForm, content_type: e.target.value })}>
                <option value="snapshot">{t("cam_snapshot")}</option>
                <option value="live_stream">{t("cam_liveStream")}</option>
                <option value="metadata_only">{t("cam_metadataOnly")}</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">{t("cam_cameraType")}</label>
              <select className={inputCls} value={cameraForm.camera_type} onChange={(e) => setCameraForm({ ...cameraForm, camera_type: e.target.value })}>
                <option value="traffic">{t("cam_traffic")}</option>
                <option value="city_infrastructure">{t("cam_cityInfra")}</option>
                <option value="weather">{t("cam_weather")}</option>
                <option value="environmental">{t("cam_env")}</option>
              </select>
            </div>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => {
              if (!cameraForm.source_id || !cameraForm.provider_camera_id || !cameraForm.name) return;
              createCameraMut.mutate({
                source_id: Number(cameraForm.source_id),
                provider_camera_id: cameraForm.provider_camera_id,
                name: cameraForm.name,
                source_url: cameraForm.source_url || null,
                content_type: cameraForm.content_type,
                camera_type: cameraForm.camera_type,
              });
            }} disabled={createCameraMut.isPending || srcItems.length === 0}>{t("src_create")}</Button>
            <Button variant="outline" onClick={() => setOpenCamera(false)}>{t("src_cancel")}</Button>
          </div>
          <p className="text-[10px] text-muted-foreground">{t("cam_cameraNote")}</p>
        </Card>
      )}

      {/* List */}
      <Card className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-start text-sm">
            <thead className="bg-primary/5 text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="p-3">#{t("id")}</th>
                <th className="p-3">{t("name")}</th>
                <th className="p-3">{t("source")}</th>
                <th className="p-3">{t("type")}</th>
                <th className="p-3">{t("status")}</th>
                <th className="p-3">{t("preview")}</th>
                <th className="p-3">{t("actions")}</th>
              </tr>
            </thead>
            <tbody>
              {camItems.length === 0 && (
                <tr>
                  <td colSpan={7} className="p-12 text-center text-muted-foreground space-y-2">
                    <Video className="mx-auto h-8 w-8 opacity-20" />
                    <p>{t("cam_empty")}</p>
                    <p className="text-[11px]">{t("cam_emptyHint")}</p>
                  </td>
                </tr>
              )}
              {camItems.map((c) => (
                <tr key={c.id} className="group border-b transition-colors last:border-b-0 hover:bg-accent/40">
                  <td className="p-3 font-mono">{c.id}</td>
                  <td className="p-3" dir="auto"><button type="button" onClick={() => setViewing(c)} className="font-bold text-primary hover:underline">{c.name}</button></td>
                  <td className="p-3 text-[11px] text-muted-foreground" dir="auto">{srcItems.find((x) => x.id === c.source_id)?.name ?? c.source_id}</td>
                  <td className="p-3 text-[11px] text-muted-foreground">{c.content_type}</td>
                  <td className="p-3">
                    <Badge variant={c.is_enabled ? "default" : "outline"}>
                      {c.is_enabled ? t("src_stateActive") : t("src_stateDisabled")}
                    </Badge>
                  </td>
                  <td className="p-3">
                    {c.source_url ? (
                      <button type="button" onClick={() => setViewing(c)} title={t("cam_watchLive")} className="block transition-opacity hover:opacity-80">
                        <AuthedImg cameraId={c.id} alt="" title={c.name} className="h-12 w-16 rounded-lg object-cover border" />
                      </button>
                    ) : (
                      <div className="h-12 w-16 rounded bg-muted flex items-center justify-center text-[10px] text-muted-foreground">{t("noPreview")}</div>
                    )}
                  </td>
                  <td className="p-3">
                    <Button size="sm" variant="ghost" onClick={() => {
                      if (!c.is_enabled) return;
                      toggleMut.mutate(c);
                    }} disabled={!c.is_enabled || toggleMut.isPending}>
                      {c.is_enabled ? <Power className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => { if (confirm(t("confirmDelete"))) deleteMut.mutate(c.id); }}><Trash2 className="h-3 w-3" /></Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      {camPages > 1 && (
        <div className="flex items-center justify-between">
          <Button size="sm" variant="outline" disabled={camPage <= 1} onClick={() => { setCamPage((p) => Math.max(1, p - 1)); window.scrollTo({ top: 0, behavior: "smooth" }); }}>{t("previous")}</Button>
          <span className="font-mono text-xs text-muted-foreground" dir="ltr">{camPage} / {camPages} · {camTotal}</span>
          <Button size="sm" variant="outline" disabled={camPage >= camPages} onClick={() => { setCamPage((p) => Math.min(camPages, p + 1)); window.scrollTo({ top: 0, behavior: "smooth" }); }}>{t("next")}</Button>
        </div>
      )}
      <CameraViewer camera={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
