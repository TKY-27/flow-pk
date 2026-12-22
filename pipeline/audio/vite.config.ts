import { mergeConfig } from 'vite';
import base from '../../vite.config';

/** The project config with a private dependency cache, so this server can run beside another agent's
 * without sharing state, and without hot reload, so that their edits do not restart a render half way. */
export default mergeConfig(base, { cacheDir: 'build/audio/.vite', server: { hmr: false } });
