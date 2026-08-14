import type { JsonObject } from 'tldraw';

export type CanvasImageMetaInput = {
  title: string;
  assetPath: string;
  assetUrl: string;
  version: number;
  imageSource: string;
  initialWidth: number;
  initialHeight: number;
  parentShapeId?: string;
  holderId?: string;
};

/**
 * tldraw persists shape metadata as JSON. Optional relationships must be
 * omitted instead of being written as `undefined`, which is not valid JSON.
 */
export function createCanvasImageMeta(input: CanvasImageMetaInput): JsonObject {
  const meta: JsonObject = {
    mojingRole: 'canvas_image',
    title: input.title,
    assetPath: input.assetPath,
    assetUrl: input.assetUrl,
    version: Number.isFinite(input.version) ? input.version : 1,
    imageSource: input.imageSource,
    initialWidth: input.initialWidth,
    initialHeight: input.initialHeight
  };

  if (input.parentShapeId) meta.parentShapeId = input.parentShapeId;
  if (input.holderId) meta.holderId = input.holderId;

  return meta;
}
