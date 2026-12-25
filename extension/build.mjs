import * as esbuild from 'esbuild';
import { cpSync, existsSync, mkdirSync, rmSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const distDir = resolve(__dirname, 'dist');
const isWatch = process.argv.includes('--watch');

function copyStaticAssets() {
  mkdirSync(distDir, { recursive: true });
  mkdirSync(resolve(distDir, 'icons'), { recursive: true });
  mkdirSync(resolve(distDir, 'data'), { recursive: true });

  cpSync(resolve(__dirname, 'manifest.json'), resolve(distDir, 'manifest.json'));
  cpSync(resolve(__dirname, 'src/popup/popup.html'), resolve(distDir, 'popup.html'));
  cpSync(resolve(__dirname, 'src/popup/popup.css'), resolve(distDir, 'popup.css'));
  cpSync(resolve(__dirname, 'data/trackers.json'), resolve(distDir, 'data/trackers.json'));

  const iconsDir = resolve(__dirname, 'icons');
  if (existsSync(iconsDir)) {
    cpSync(iconsDir, resolve(distDir, 'icons'), { recursive: true });
  }
}

async function run() {
  if (!isWatch && existsSync(distDir)) {
    rmSync(distDir, { recursive: true, force: true });
  }
  copyStaticAssets();

  const sharedOptions = {
    bundle: true,
    sourcemap: true,
    target: 'chrome116',
    logLevel: 'info',
  };

  const configs = [
    {
      ...sharedOptions,
      entryPoints: [resolve(__dirname, 'src/background/background.ts')],
      outfile: resolve(distDir, 'background.js'),
      format: 'esm',
    },
    {
      ...sharedOptions,
      entryPoints: [resolve(__dirname, 'src/content/content.ts')],
      outfile: resolve(distDir, 'content.js'),
      format: 'iife',
    },
    {
      ...sharedOptions,
      entryPoints: [resolve(__dirname, 'src/content/dashboard-bridge.ts')],
      outfile: resolve(distDir, 'dashboard-bridge.js'),
      format: 'iife',
    },
    {
      ...sharedOptions,
      entryPoints: [resolve(__dirname, 'src/popup/popup.ts')],
      outfile: resolve(distDir, 'popup.js'),
      format: 'esm',
    },
  ];

  if (isWatch) {
    const contexts = await Promise.all(configs.map((cfg) => esbuild.context(cfg)));
    await Promise.all(contexts.map((ctx) => ctx.watch()));
    console.log('Watching extension source files...');
  } else {
    await Promise.all(configs.map((cfg) => esbuild.build(cfg)));
    console.log('PRIVACYTRACE extension built cleanly into extension/dist/');
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
