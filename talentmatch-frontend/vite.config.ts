import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import {defineConfig} from 'vite';

function repairJobFitSyntax() {
  return {
    name: 'repair-jobfit-syntax',
    enforce: 'pre' as const,
    transform(code: string, id?: string) {
      if (!id || typeof code !== 'string') return;
      const normalized = id.replace(/\\/g, '/');
      if (!normalized.endsWith('/src/PlatformPages.tsx') && !normalized.endsWith('src/PlatformPages.tsx')) return;
      const next = code.replace(/后适配度会明显提升。:`当前能力证据/g, '后适配度会明显提升。`:`当前能力证据');
      if (next !== code) return {code: next, map: null};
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
