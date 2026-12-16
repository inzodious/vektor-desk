import { useApi } from '../lib/api.js';
import { plainLine } from '../lib/jobs.js';

// ---------- the plan file's own disclosure line ----------
export function PlanDisclosure() {
  const api = useApi('/api/engine/gates', { every: 900000 });
  const line = plainLine(api.data?.disclosure);
  if (!line) return null;
  return (
    <p className="gate-disclosure" data-testid="disclosure">
      {line}
    </p>
  );
}
