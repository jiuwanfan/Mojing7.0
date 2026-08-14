import type { NodeSchema } from './types';

const serviceUnavailableMessage = 'Runtime service is not ready. Please reopen MoJing or wait for the backend to finish starting.';
export let MAX_IMAGE_UPLOAD_BYTES = 50 * 1024 * 1024;
export let MAX_IMAGE_UPLOAD_LABEL = '50MB';

type RuntimeConfig = {
  max_image_upload_bytes?: number;
  max_image_upload_label?: string;
};

export function applyRuntimeConfig(config: RuntimeConfig) {
  if (typeof config.max_image_upload_bytes === 'number' && config.max_image_upload_bytes > 0) {
    MAX_IMAGE_UPLOAD_BYTES = config.max_image_upload_bytes;
  }
  if (typeof config.max_image_upload_label === 'string' && config.max_image_upload_label.trim()) {
    MAX_IMAGE_UPLOAD_LABEL = config.max_image_upload_label;
  }
}

export async function fetchRuntimeConfig(): Promise<RuntimeConfig> {
  try {
    const response = await fetch('/api/app-config');
    if (!response.ok) return {};
    return response.json();
  } catch {
    return {};
  }
}

export async function fetchNodeSchemas(): Promise<NodeSchema[]> {
  let response: Response;
  try {
    response = await fetch('/api/nodes');
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  const payload = await response.json();
  if (!Array.isArray(payload.nodes) || payload.nodes.length === 0) {
    throw new Error('Runtime service returned no node schemas.');
  }
  return payload.nodes;
}

export async function runWorkflow(workflow: object): Promise<{ job_id: string; status: string }> {
  let response: Response;
  try {
    response = await fetch('/api/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(workflow)
    });
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

export type WorkflowJob = {
  id: string;
  status: 'pending' | 'running' | 'success' | 'failed' | 'cancelled';
  payload?: string;
  result?: string | null;
  error?: string | null;
  created_at?: string;
  updated_at?: string;
};

export type OutputImage = {
  url: string;
  nodeId: string;
  metadata: Record<string, unknown>;
};

export type GalleryApiImage = {
  id: string;
  url: string;
  node_id: string;
  node_type?: string;
  job_id: string;
  job_name: string;
  status: WorkflowJob['status'];
  created_at?: string;
  metadata: Record<string, unknown>;
  node_params: Record<string, unknown>;
  favorite?: boolean;
  tags?: string[];
  note?: string;
  deleted?: boolean;
  deleted_at?: string;
  delete_mode?: string;
  file_deleted?: boolean;
  purged?: boolean;
  thumbnail_url?: string;
  thumbnail_path?: string;
  file_exists?: boolean;
  size_bytes?: number;
};

export function collectOutputImages(result: unknown): OutputImage[] {
  const images: OutputImage[] = [];
  if (!result || typeof result !== 'object') return images;
  const obj = result as Record<string, unknown>;
  const outputs = obj.outputs;
  if (outputs && typeof outputs === 'object') {
    for (const [nodeId, nodeOutput] of Object.entries(outputs as Record<string, unknown>)) {
      const image = (nodeOutput as Record<string, unknown>)?.image;
      if (image && typeof image === 'object') {
        const url = (image as Record<string, unknown>).url;
        if (typeof url === 'string') {
          images.push({ url, nodeId, metadata: image as Record<string, unknown> });
        }
      }
    }
  }
  return images;
}

export function parseJobName(payload?: string): string {
  if (!payload) return 'Untitled';
  try {
    const obj = JSON.parse(payload);
    return obj.name || 'Untitled';
  } catch {
    return 'Untitled';
  }
}

export async function fetchJob(jobId: string): Promise<WorkflowJob> {
  let response: Response;
  try {
    response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  const payload = await response.json();
  return payload.job;
}

export async function fetchJobs(options: { status?: WorkflowJob['status']; limit?: number; offset?: number; date?: string } = {}): Promise<WorkflowJob[]> {
  let response: Response;
  try {
    const params = new URLSearchParams();
    if (options.status) params.set('status', options.status);
    if (options.limit) params.set('limit', String(options.limit));
    if (options.offset) params.set('offset', String(options.offset));
    if (options.date) params.set('date', options.date);
    const query = params.toString();
    response = await fetch(`/api/jobs${query ? `?${query}` : ''}`);
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  const payload = await response.json();
  return payload.jobs;
}

export async function fetchGalleryImages(options: { limit?: number; offset?: number; months?: number; favorite?: boolean; model?: string; workflow?: string; node_type?: string; tag?: string; search?: string; include_deleted?: boolean; all_history?: boolean } = {}): Promise<GalleryApiImage[]> {
  let response: Response;
  try {
    const params = new URLSearchParams();
    if (options.limit) params.set('limit', String(options.limit));
    if (options.offset) params.set('offset', String(options.offset));
    if (options.months) params.set('months', String(options.months));
    if (options.favorite !== undefined) params.set('favorite', String(options.favorite));
    if (options.model) params.set('model', options.model);
    if (options.workflow) params.set('workflow', options.workflow);
    if (options.node_type) params.set('node_type', options.node_type);
    if (options.tag) params.set('tag', options.tag);
    if (options.search) params.set('search', options.search);
    if (options.include_deleted) params.set('include_deleted', 'true');
    if (options.all_history) params.set('all_history', 'true');
    const query = params.toString();
    response = await fetch(`/api/gallery/images${query ? `?${query}` : ''}`);
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  const payload = await response.json();
  return Array.isArray(payload.images) ? payload.images : [];
}

export async function updateGalleryImageMetadata(
  assetId: string,
  payload: { favorite?: boolean; tags?: string[]; note?: string; deleted?: boolean }
): Promise<void> {
  const response = await fetch(`/api/gallery/images/${encodeURIComponent(assetId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error(await response.text());
}

export async function deleteGalleryImage(assetId: string, mode: 'hide_only' | 'move_to_trash' = 'hide_only'): Promise<void> {
  const response = await fetch(`/api/gallery/images/${encodeURIComponent(assetId)}?mode=${encodeURIComponent(mode)}`, { method: 'DELETE' });
  if (!response.ok) throw new Error(await response.text());
}

export async function restoreGalleryImage(assetId: string): Promise<void> {
  const response = await fetch(`/api/gallery/images/${encodeURIComponent(assetId)}/restore`, { method: 'POST' });
  if (!response.ok) throw new Error(await response.text());
}

export async function purgeGalleryImage(assetId: string): Promise<void> {
  const response = await fetch(`/api/gallery/images/${encodeURIComponent(assetId)}/purge`, { method: 'DELETE' });
  if (!response.ok) throw new Error(await response.text());
}

export async function restoreGalleryImages(assetIds: string[]): Promise<void> {
  const response = await fetch('/api/gallery/images/batch/restore', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ asset_ids: assetIds })
  });
  if (!response.ok) throw new Error(await response.text());
}

export async function purgeGalleryImages(assetIds: string[]): Promise<void> {
  const response = await fetch('/api/gallery/images/batch/purge', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ asset_ids: assetIds })
  });
  if (!response.ok) throw new Error(await response.text());
}

export async function cancelJob(jobId: string): Promise<{ ok: boolean; status: WorkflowJob['status'] }> {
  let response: Response;
  try {
    response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' });
  } catch {
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

export async function uploadImageAsset(file: File): Promise<{ type: string; path: string; name: string; mime: string; size: number }> {
  if (file.size > MAX_IMAGE_UPLOAD_BYTES) {
    throw new Error(`图片过大，请选择 ${MAX_IMAGE_UPLOAD_LABEL} 以内的图片。`);
  }
  const formData = new FormData();
  formData.append('file', file);
  const response = await fetch('/api/assets/images', {
    method: 'POST',
    body: formData
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

export type WorkflowWorkspacePayload = {
  version: number;
  revision?: number;
  updatedAt?: string | null;
  activeWorkflowId: string;
  collapsed: boolean;
  favoriteIds: string[];
  rootWorkflows: unknown[];
  groups: unknown[];
};

export async function fetchWorkflowWorkspace(): Promise<WorkflowWorkspacePayload | null> {
  let response: Response;
  try {
    response = await fetch('/api/workflow-workspace');
  } catch {
    return null;
  }
  if (!response.ok) {
    return null;
  }
  const payload = await response.json();
  return payload.workspace ?? null;
}

export async function saveWorkflowWorkspace(workspace: WorkflowWorkspacePayload): Promise<WorkflowWorkspacePayload> {
  let response: Response;
  try {
    response = await fetch('/api/workflow-workspace', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(workspace)
    });
  } catch (error) {
    console.warn('Workflow workspace request failed', error);
    throw new Error(serviceUnavailableMessage);
  }
  if (!response.ok) {
    throw new Error(await response.text());
  }
  const payload = await response.json();
  return payload.workspace as WorkflowWorkspacePayload;
}

export async function fetchAllGalleryImages(
  options: Omit<Parameters<typeof fetchGalleryImages>[0], 'limit' | 'offset'> = {}
): Promise<GalleryApiImage[]> {
  const images: GalleryApiImage[] = [];
  for (let offset = 0; offset < 6000; offset += 300) {
    const page = await fetchGalleryImages({ ...options, limit: 300, offset });
    images.push(...page);
    if (page.length < 300) break;
  }
  return images;
}

export type ApiModelConfig = {
  gpt_image?: string;
  gemini?: string;
  nanobanana?: string;
  nanobanana_pro?: string;
  vision?: string;
  image_endpoint?: string;
  gpt_image_edit_endpoint?: string;
};

type ApiConfig = { api_key?: string; base_url?: string; models?: ApiModelConfig };

export async function fetchApiConfig(): Promise<ApiConfig> {
  const response = await fetch('/api/config');
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export async function updateApiConfig(payload: ApiConfig): Promise<void> {
  const response = await fetch('/api/config', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error(await response.text());
}

type ApiTestResult = { ok: boolean; latency_ms?: number; model_count?: number; error?: string };

export async function testApiConfig(): Promise<ApiTestResult> {
  const response = await fetch('/api/config/test');
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export type CanvasSummary = {
  id: string;
  title: string;
  createdAt?: string;
  updatedAt?: string;
  shapeCount: number;
  imageCount?: number;
  previewUrl?: string | null;
  previewRevision?: number;
  galleryHidden?: boolean;
  favorite?: boolean;
  deleted?: boolean;
  deletedAt?: string | null;
};

export type CanvasDocument = CanvasSummary & {
  version: 1;
  snapshot: Record<string, unknown> | null;
  metadata: Record<string, unknown>;
};

function normalizeCanvasDocument(document: CanvasDocument): CanvasDocument {
  const metadata = document.metadata && typeof document.metadata === 'object' ? document.metadata : {};
  const numberValue = (key: string) => typeof metadata[key] === 'number' ? metadata[key] as number : 0;
  const stringValue = (key: string) => typeof metadata[key] === 'string' ? metadata[key] as string : null;
  return {
    ...document,
    shapeCount: numberValue('shapeCount'),
    imageCount: numberValue('imageCount'),
    previewUrl: stringValue('previewUrl'),
    previewRevision: numberValue('previewRevision'),
    galleryHidden: Boolean(metadata.galleryHidden),
    favorite: Boolean(metadata.favorite),
    deleted: Boolean(metadata.deleted),
    deletedAt: stringValue('deletedAt')
  };
}

export async function fetchCanvases(): Promise<CanvasSummary[]> {
  const response = await fetch('/api/canvases');
  if (!response.ok) throw new Error(await response.text());
  const payload = await response.json();
  const canvases = Array.isArray(payload.canvases) ? payload.canvases as CanvasSummary[] : [];
  const isLegacySummary = canvases.length > 0 && canvases.every((canvas) => !Object.prototype.hasOwnProperty.call(canvas, 'deleted'));
  if (!isLegacySummary) return canvases;

  // Older running backends omit library state from canvas summaries. Read each
  // document once so hidden/deleted canvases remain discoverable after refresh.
  return Promise.all(canvases.map(async (summary) => {
    try {
      const document = await fetchCanvas(summary.id);
      return { ...summary, ...normalizeCanvasDocument(document) };
    } catch {
      return summary;
    }
  }));
}

export async function createCanvas(
  title = '未命名画布',
  options?: { snapshot?: Record<string, unknown> | null; metadata?: Record<string, unknown> }
): Promise<CanvasDocument> {
  const response = await fetch('/api/canvases', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      title,
      snapshot: options?.snapshot ?? null,
      metadata: options?.metadata ?? {}
    })
  });
  if (!response.ok) throw new Error(await response.text());
  const payload = await response.json();
  return payload.canvas;
}

export async function fetchCanvas(canvasId: string): Promise<CanvasDocument> {
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}`);
  if (!response.ok) throw new Error(await response.text());
  const payload = await response.json();
  return payload.canvas;
}

export async function saveCanvas(
  canvasId: string,
  payload: { title: string; snapshot: Record<string, unknown>; metadata: Record<string, unknown> }
): Promise<CanvasDocument> {
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error(await response.text());
  const body = await response.json();
  return body.canvas;
}

export async function updateCanvasLibraryEntry(
  canvasId: string,
  payload: { title?: string; favorite?: boolean; galleryHidden?: boolean; deleted?: boolean }
): Promise<CanvasDocument> {
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (response.ok) {
    const body = await response.json();
    return normalizeCanvasDocument(body.canvas);
  }
  if (response.status !== 405) throw new Error(await response.text());

  // Compatibility with a backend process started before canvas-library routes were added.
  const current = await fetchCanvas(canvasId);
  const metadata = {
    ...current.metadata,
    ...(payload.galleryHidden === undefined ? {} : { galleryHidden: payload.galleryHidden }),
    ...(payload.favorite === undefined ? {} : { favorite: payload.favorite }),
    ...(payload.deleted === undefined ? {} : {
      deleted: payload.deleted,
      deletedAt: payload.deleted ? new Date().toISOString() : null,
      ...(payload.deleted ? { galleryHidden: false } : {})
    })
  };
  const saved = await saveCanvas(canvasId, {
    title: payload.title?.trim() || current.title,
    snapshot: current.snapshot || {},
    metadata
  });
  return normalizeCanvasDocument(saved);
}

export async function duplicateCanvas(canvasId: string): Promise<CanvasDocument> {
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}/duplicate`, { method: 'POST' });
  if (response.ok) {
    const body = await response.json();
    return normalizeCanvasDocument(body.canvas);
  }
  if (response.status !== 405) throw new Error(await response.text());

  const source = await fetchCanvas(canvasId);
  const duplicate = await createCanvas(`${source.title} 副本`, {
    snapshot: source.snapshot,
    metadata: {
      ...source.metadata,
      favorite: false,
      galleryHidden: false,
      deleted: false,
      deletedAt: null
    }
  });
  return normalizeCanvasDocument(duplicate);
}

export async function purgeCanvas(canvasId: string): Promise<void> {
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}`, { method: 'DELETE' });
  if (response.ok) return;
  if (response.status === 405) {
    throw new Error('永久删除需要重新启动 MoJing 后再使用；画布仍安全保留在回收站中。');
  }
  const message = await response.text();
  throw new Error(message || '永久删除画布失败');
}

export async function uploadCanvasPreview(
  canvasId: string,
  blob: Blob
): Promise<{ previewUrl: string; previewRevision: number }> {
  const formData = new FormData();
  formData.append('file', blob, 'preview.webp');
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}/preview`, {
    method: 'POST',
    body: formData
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export type CanvasAsset = {
  name: string;
  path: string;
  url: string;
  mime: string;
  size: number;
};

export async function uploadCanvasAsset(canvasId: string, file: File): Promise<CanvasAsset> {
  if (file.size > MAX_IMAGE_UPLOAD_BYTES) {
    throw new Error(`图片过大，请选择 ${MAX_IMAGE_UPLOAD_LABEL} 以内的图片。`);
  }
  const formData = new FormData();
  formData.append('file', file);
  const response = await fetch(`/api/canvases/${encodeURIComponent(canvasId)}/assets`, {
    method: 'POST',
    body: formData
  });
  if (!response.ok) throw new Error(await response.text());
  const payload = await response.json();
  return payload.asset;
}
