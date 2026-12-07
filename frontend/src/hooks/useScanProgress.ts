import { useEffect, useState } from "react";
import { API_BASE } from "../services/api";
import type { Progress } from "../types/api";

export const TERMINAL = ["completed", "cancelled", "failed"];

/** Subscribes to the backend SSE stream for one scan. The connection is closed on unmount and on completion. */
export function useScanProgress(scanId: number | null) {
  const [progress, setProgress] = useState<Progress | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setProgress(null); setError(null);
    if (scanId == null) return;
    const es = new EventSource(`${API_BASE}/api/scans/${scanId}/progress`);
    es.addEventListener("progress", (e) => {
      const p = JSON.parse((e as MessageEvent).data) as Progress;
      setProgress(p);
      if (TERMINAL.includes(p.status)) es.close();
    });
    es.onerror = () => { setError("Lost connection to the progress stream."); es.close(); };
    return () => es.close();
  }, [scanId]);
  return { progress, error };
}
