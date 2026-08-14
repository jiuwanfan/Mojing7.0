export type LocalDirectoryHandle = {
  name: string;
  queryPermission?: (descriptor: { mode: 'readwrite' }) => Promise<PermissionState>;
  requestPermission?: (descriptor: { mode: 'readwrite' }) => Promise<PermissionState>;
  getFileHandle: (
    name: string,
    options: { create: boolean }
  ) => Promise<{
    createWritable: () => Promise<{
      write: (data: Blob) => Promise<void>;
      close: () => Promise<void>;
    }>;
  }>;
};

type WindowWithDirectoryPicker = Window & {
  showDirectoryPicker?: (options?: { mode: 'readwrite' }) => Promise<LocalDirectoryHandle>;
};

type GeneratedImage = {
  url: string;
  fileName: string;
};

const DB_NAME = 'mojing-local-settings';
const STORE_NAME = 'directory-handles';
const OUTPUT_DIRECTORY_KEY = 'output-directory';

function openDatabase() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE_NAME);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('Failed to open settings database'));
  });
}

export function canChooseLocalDirectory() {
  return typeof indexedDB !== 'undefined' && typeof (window as WindowWithDirectoryPicker).showDirectoryPicker === 'function';
}

export async function chooseLocalDirectory() {
  const picker = (window as WindowWithDirectoryPicker).showDirectoryPicker;
  if (!picker) {
    throw new Error('当前浏览器不支持选择本地文件夹，请使用 Chrome 或 Edge 打开本地项目。');
  }

  const handle = await picker({ mode: 'readwrite' });
  await ensureDirectoryPermission(handle);
  await saveDirectoryHandle(handle);
  return handle;
}

export async function ensureDirectoryPermission(handle: LocalDirectoryHandle) {
  const descriptor = { mode: 'readwrite' as const };
  const currentPermission = await handle.queryPermission?.(descriptor);
  if (currentPermission === 'granted') return;

  const nextPermission = await handle.requestPermission?.(descriptor);
  if (nextPermission !== 'granted') {
    throw new Error('未获得目录写入权限，无法自动保存图片。');
  }
}

export async function saveDirectoryHandle(handle: LocalDirectoryHandle) {
  const db = await openDatabase();
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, 'readwrite');
    transaction.objectStore(STORE_NAME).put(handle, OUTPUT_DIRECTORY_KEY);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Failed to save directory handle'));
  });
  db.close();
}

export async function loadDirectoryHandle() {
  const db = await openDatabase();
  const handle = await new Promise<LocalDirectoryHandle | undefined>((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, 'readonly');
    const request = transaction.objectStore(STORE_NAME).get(OUTPUT_DIRECTORY_KEY);
    request.onsuccess = () => resolve(request.result as LocalDirectoryHandle | undefined);
    request.onerror = () => reject(request.error ?? new Error('Failed to load directory handle'));
  });
  db.close();
  return handle;
}

export async function clearDirectoryHandle() {
  const db = await openDatabase();
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, 'readwrite');
    transaction.objectStore(STORE_NAME).delete(OUTPUT_DIRECTORY_KEY);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Failed to clear directory handle'));
  });
  db.close();
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function basename(path: string) {
  return path.split(/[\\/]/).filter(Boolean).pop() ?? 'image.png';
}

function sanitizeFileName(fileName: string) {
  return fileName.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').slice(0, 120) || 'image.png';
}

function uniqueFileName(jobId: string, fileName: string, index: number) {
  const cleanName = sanitizeFileName(fileName);
  const dotIndex = cleanName.lastIndexOf('.');
  const suffix = dotIndex > 0 ? cleanName.slice(dotIndex) : '.png';
  const stem = dotIndex > 0 ? cleanName.slice(0, dotIndex) : cleanName;
  return sanitizeFileName(`${jobId}_${index + 1}_${stem}${suffix}`);
}

export function collectGeneratedImages(result: unknown, jobId: string) {
  const images: GeneratedImage[] = [];
  const seen = new Set<string>();

  function visit(value: unknown) {
    if (Array.isArray(value)) {
      value.forEach(visit);
      return;
    }

    if (!isRecord(value)) return;

    if (value.type === 'image') {
      const url = typeof value.url === 'string' ? value.url : undefined;
      const path = typeof value.path === 'string' ? value.path : undefined;
      const fileName = basename(url ?? path ?? 'image.png');
      const derivedUrl = path && path.includes(jobId) ? `/outputs/${jobId}/${basename(path)}` : undefined;
      const imageUrl = url ?? derivedUrl;
      if (imageUrl && !seen.has(imageUrl)) {
        seen.add(imageUrl);
        images.push({ url: imageUrl, fileName });
      }
    }

    Object.values(value).forEach(visit);
  }

  visit(result);
  return images;
}

export async function saveGeneratedImagesToDirectory(result: unknown, jobId: string, directoryHandle: LocalDirectoryHandle) {
  await ensureDirectoryPermission(directoryHandle);

  const images = collectGeneratedImages(result, jobId);
  const savedFiles: string[] = [];

  for (const [index, image] of images.entries()) {
    const response = await fetch(image.url);
    if (!response.ok) {
      throw new Error(`图片下载失败：${image.url}`);
    }

    const blob = await response.blob();
    const fileName = uniqueFileName(jobId, image.fileName, index);
    const fileHandle = await directoryHandle.getFileHandle(fileName, { create: true });
    const writable = await fileHandle.createWritable();
    await writable.write(blob);
    await writable.close();
    savedFiles.push(fileName);
  }

  return savedFiles;
}
