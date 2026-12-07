import { useMemo } from "react";
import { MonitorSmartphone } from "lucide-react";
import { detectDevice } from "../utils/device";

/** Shown on phones and tablets. It separates what the web interface does on this device from what the local scanner does.
 *  The scanner (backend) runs on the Windows computer where ARS Scan Detector is installed and listens on 127.0.0.1 only,
 *  so a phone or tablet cannot scan its own storage and cannot reach that computer's scanner unless the owner deliberately exposes it. */
export default function CompatNotice({ compact = false }: { compact?: boolean }) {
  const device = useMemo(() => detectDevice(), []);
  if (device === "computer") return null;
  const label = device === "phone" ? "phone" : "tablet";
  return (
    <div role="note" className="mb-4 flex gap-3 rounded-md border border-border bg-[var(--warning-bg)] p-3 text-sm">
      <MonitorSmartphone className="mt-0.5 h-5 w-5 shrink-0 text-warning" aria-hidden />
      <div className="min-w-0 space-y-1">
        <p className="font-medium text-warning">Viewing on a {label}</p>
        <p>The screens fit this {label}, but the scanner does not run on it. Scanning, hashing and moving files to the Recycle Bin happen on the Windows computer where ARS Scan Detector is installed.</p>
        {!compact && <p className="text-muted-foreground">This {label} cannot scan its own folders or storage. The local scanner only accepts connections from the computer it runs on, so this page works here only if you opened it from that computer's own network address, which is not a supported setup. File upload and folder picking from a {label} have not been tested.</p>}
      </div>
    </div>
  );
}
