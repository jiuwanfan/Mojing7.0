import { getAssetUrls } from '@tldraw/assets/selfHosted';

export const TLDRAW_ASSET_VERSION = '3.15.6';

const assetBaseUrl = `/vendor/tldraw/${TLDRAW_ASSET_VERSION}`;

/**
 * Keep tldraw UI assets on the local MoJing server so the canvas remains fully
 * usable on offline and restricted networks. This object is intentionally
 * module-scoped because tldraw requires a stable assetUrls reference.
 */
export const tldrawAssetUrls = getAssetUrls({ baseUrl: assetBaseUrl });
