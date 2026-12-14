import react from '@vitejs/plugin-react';
import {defineConfig} from 'vite';
import {fileURLToPath} from 'node:url';
export default defineConfig({
 plugins:[react()], publicDir:false,
 resolve:{alias:{'@':fileURLToPath(new URL('./src',import.meta.url))}},
 build:{outDir:'dist-v211-preview',emptyOutDir:true,rollupOptions:{input:fileURLToPath(new URL('./v211-preview.html',import.meta.url))}}
});
