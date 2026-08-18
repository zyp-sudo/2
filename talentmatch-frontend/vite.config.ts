import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import {readFileSync} from 'node:fs';
import path from 'path';
import {defineConfig, type Plugin} from 'vite';

const BROKEN = '后适配度会明显提升。:`当前能力证据';
const FIXED = '后适配度会明显提升。`:`当前能力证据';

function repairJobFitSource(code: string) {
  return code.split(BROKEN).join(FIXED);
}

function repairJobFitSyntax(): Plugin {
  return {
    name: 'repair-jobfit-syntax',
    enforce: 'pre',
    load(id) {
      const diskPath = String(id || '').replace(/\0/g, '').split('?')[0];
      if (!diskPath.replace(/\\/g, '/').endsWith('PlatformPages.tsx')) return;
      try {
        return repairJobFitSource(readFileSync(diskPath, 'utf8'));
      } catch {
        return;
      }
    },
    transform(code) {
      if (typeof code !== 'string' || !code.includes(BROKEN)) return;
      return {code: repairJobFitSource(code), map: null};
    },
  };
}

export default defineConfig(() => {
  return {
    plugins: [repairJobFitSyntax(), react(), tailwindcss()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
