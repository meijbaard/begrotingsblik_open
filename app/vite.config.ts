import { createReadStream, existsSync, statSync } from 'node:fs';
import { extname, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Connect, type Plugin } from 'vite';
import vue from '@vitejs/plugin-vue';

// De site bestaat uit twee delen: de gebouwde schil (dist/) en drie mappen in
// de hoofdmap van de repo die de webserver er los naast zet: data/, assets/ en
// vendor/. Bij `npm run dev` en `npm run preview` doet deze plugin dat laatste.
// Een bestand dat er niet is geeft 404 en nooit de startpagina: de schil leest
// een 404 als "deze gemeente heeft dit niet".
const WORTEL = fileURLToPath(new URL('..', import.meta.url));
const SOORT: Record<string, string> = {
  '.json': 'application/json', '.geojson': 'application/geo+json', '.js': 'text/javascript',
  '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.txt': 'text/plain',
};
const losseMappen: Connect.NextHandleFunction = (req, res, next) => {
  const pad = decodeURIComponent((req.url ?? '').split('?')[0]);
  if (!/^\/(data|assets|vendor)\//.test(pad)) return next();
  const map = WORTEL + pad.split('/')[1] + sep;
  const bestand = normalize(WORTEL + pad);
  if (!bestand.startsWith(map) || !existsSync(bestand) || !statSync(bestand).isFile()) {
    res.statusCode = 404;
    res.end('Niet gevonden');
    return;
  }
  res.setHeader('Content-Type', SOORT[extname(bestand)] ?? 'application/octet-stream');
  createReadStream(bestand).pipe(res);
};
const gegevens = (): Plugin => ({
  name: 'gegevens-uit-de-repo',
  configureServer(server) { server.middlewares.use(losseMappen); },
  configurePreviewServer(server) { server.middlewares.use(losseMappen); },
});

export default defineConfig({
  base: '/',
  plugins: [vue(), gegevens()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: 'dist',
    // Eigen map: /assets/ is de map uit de repo.
    assetsDir: 'schil',
    sourcemap: false,
    chunkSizeWarningLimit: 700,
  },
});
