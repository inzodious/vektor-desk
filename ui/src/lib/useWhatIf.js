import { useMemo } from 'react';
import { useApi } from './api.js';
import { engineFor, whatIf } from './whatif.js';

export function useWhatIf() {
  const api = useApi('/api/engine/what-if', { every: 900000 });
  const m = useMemo(() => (api.loading && !api.data ? null : whatIf(api.data)), [api.data, api.loading]);
  const engine = useMemo(() => (m?.state === 'ok' ? engineFor(m) : null), [m]);
  return { m, engine, loading: api.loading && !api.data, error: api.error?.status === 404 ? null : api.error, reload: api.reload };
}
