import { createHash } from 'node:crypto';
import { readFile, stat } from 'node:fs/promises';
import { resolve } from 'node:path';

const frontendRoot = process.cwd();
const packageJson = JSON.parse(await readFile(resolve(frontendRoot, 'package.json'), 'utf8'));
const expectedVersion = packageJson.dependencies?.['@tldraw/assets'];

if (!expectedVersion || !/^\d+\.\d+\.\d+$/.test(expectedVersion)) {
  throw new Error('@tldraw/assets must be pinned to an exact version in package.json.');
}

const installedPackage = JSON.parse(await readFile(resolve(frontendRoot, 'node_modules/@tldraw/assets/package.json'), 'utf8'));
if (installedPackage.version !== expectedVersion) {
  throw new Error(`Installed @tldraw/assets ${installedPackage.version} does not match package.json ${expectedVersion}.`);
}

const assetRoot = resolve(frontendRoot, `public/vendor/tldraw/${expectedVersion}`);
const manifestPath = resolve(assetRoot, 'manifest.json');
const manifestSource = (await readFile(manifestPath, 'utf8')).replace(/^\uFEFF/, '');
const manifest = JSON.parse(manifestSource);

if (manifest.version !== expectedVersion) {
  throw new Error(`Vendored tldraw assets ${manifest.version} do not match package.json ${expectedVersion}.`);
}

const requiredAssets = [
  'icons/icon/0_merged.svg',
  'fonts/IBMPlexSans-Medium.woff2',
  'fonts/Shantell_Sans-Informal_Regular.woff2',
  'translations/en.json',
  'translations/main.json',
  'translations/languages.json',
  'translations/zh-cn.json',
  'translations/zh-tw.json',
  'embed-icons/tldraw.png'
];

const manifestFiles = new Map(manifest.files.map((entry) => [entry.path, entry]));
for (const requiredAsset of requiredAssets) {
  if (!manifestFiles.has(requiredAsset)) {
    throw new Error(`Required tldraw asset is missing from the manifest: ${requiredAsset}`);
  }
}

for (const [relativePath, entry] of manifestFiles) {
  const absolutePath = resolve(assetRoot, relativePath);
  if (!absolutePath.startsWith(assetRoot)) {
    throw new Error(`Invalid tldraw asset path escaped the asset root: ${relativePath}`);
  }
  const fileStat = await stat(absolutePath);
  if (!fileStat.isFile() || fileStat.size !== entry.bytes) {
    throw new Error(`tldraw asset size mismatch: ${relativePath}`);
  }
  const hash = createHash('sha256').update(await readFile(absolutePath)).digest('hex');
  if (hash !== entry.sha256) {
    throw new Error(`tldraw asset hash mismatch: ${relativePath}`);
  }
}

if (manifestFiles.size < 200) {
  throw new Error(`tldraw asset manifest is incomplete: only ${manifestFiles.size} files found.`);
}

console.log(`Verified ${manifestFiles.size} local tldraw assets for version ${expectedVersion}.`);
