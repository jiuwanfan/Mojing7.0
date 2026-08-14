import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { T } from '@tldraw/validate';
import ts from 'typescript';

const sourceUrl = new URL('../src/canvas/canvasImageMeta.ts', import.meta.url);
const source = await readFile(sourceUrl, 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 }
}).outputText;
const moduleUrl = `data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`;
const { createCanvasImageMeta } = await import(moduleUrl);

const base = {
  title: 'upload.png',
  assetPath: 'D:/assets/upload.png',
  assetUrl: '/assets-data/upload.png',
  version: 1,
  imageSource: 'upload',
  initialWidth: 560,
  initialHeight: 420
};

const scenarios = [
  ['direct upload', base, []],
  ['holder upload', { ...base, holderId: 'shape:holder' }, ['holderId']],
  ['version upload', { ...base, parentShapeId: 'shape:source', version: 2, imageSource: 'canvas_version' }, ['parentShapeId']]
];

for (const [name, input, optionalKeys] of scenarios) {
  const meta = createCanvasImageMeta(input);
  T.jsonValue.validate(meta);
  assert.doesNotThrow(() => JSON.stringify(meta), `${name} metadata must serialize`);
  assert.equal(Object.values(meta).includes(undefined), false, `${name} metadata must not contain undefined`);
  for (const key of ['parentShapeId', 'holderId']) {
    assert.equal(Object.hasOwn(meta, key), optionalKeys.includes(key), `${name} has unexpected ${key}`);
  }
}

console.log(`Verified ${scenarios.length} serializable canvas image metadata scenarios.`);
