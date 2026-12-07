import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Button, Modal } from "./common";
import { api } from "../services/api";

/** Optional "scan sibling folders" helper. It asks for permission first, then lists only the NAMES of the folders next
 *  to the chosen one; nothing is read or scanned until the user ticks folders and starts the scan. */
export default function SiblingPicker({ folder, existing, onAdd }: { folder: string; existing: string[]; onAdd: (paths: string[]) => void }) {
  const [open, setOpen] = useState(false), [allowed, setAllowed] = useState(false), [chosen, setChosen] = useState<Set<string>>(new Set());
  const list = useMutation({ mutationFn: () => api.siblingFolders(folder) });
  const close = () => { setOpen(false); setAllowed(false); setChosen(new Set()); list.reset(); };
  const toggle = (p: string) => setChosen((c) => { const n = new Set(c); n.has(p) ? n.delete(p) : n.add(p); return n; });
  const sib = list.data?.siblings ?? [];
  return (
    <>
      <Button type="button" variant="secondary" className="shrink-0 !px-2 !py-1 text-xs" onClick={() => setOpen(true)} aria-label={`Scan sibling folders of ${folder}`}>Sibling folders</Button>
      <Modal open={open} onClose={close} title="Also scan sibling folders?">
        <div className="space-y-3 text-sm">
          {!allowed ? (
            <>
              <p>Sibling folders are the other folders in the same parent folder as <strong className="break-all">{folder}</strong>.</p>
              <p>If you allow this, ARS Scan Detector will list the <strong>names</strong> of those folders so you can pick which ones to include. Nothing is read or scanned until you choose folders and press Start scan.</p>
              <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto">
                <Button variant="secondary" onClick={close}>No, do not list them</Button>
                <Button onClick={() => { setAllowed(true); list.mutate(); }}>Yes, show sibling folders</Button>
              </div>
            </>
          ) : list.isPending ? <p role="status">Listing folders</p>
            : list.isError ? <p role="alert" className="text-destructive">{(list.error as Error).message}</p>
            : sib.length === 0 ? <p>No other folders were found next to this one.</p>
            : (
              <>
                <p>Folders in <span className="break-all">{list.data?.parent}</span>. Tick the ones you want to include:</p>
                <ul className="max-h-64 overflow-auto rounded border border-border p-2">
                  {sib.map((s) => (
                    <li key={s.path} className="py-1">
                      <label className="flex items-start gap-3">
                        <input type="checkbox" className="mt-0.5 shrink-0" disabled={!s.readable || existing.includes(s.path)} checked={chosen.has(s.path) || existing.includes(s.path)} onChange={() => toggle(s.path)} />
                        <span className="min-w-0 break-all">{s.name}{existing.includes(s.path) && <em className="text-muted-foreground"> (already added)</em>}{!s.readable && <em className="block text-destructive">Not available: {s.reason}</em>}</span>
                      </label>
                    </li>
                  ))}
                </ul>
                <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto">
                  <Button variant="secondary" onClick={close}>Cancel</Button>
                  <Button disabled={chosen.size === 0} onClick={() => { onAdd([...chosen]); close(); }}>Add {chosen.size} folder{chosen.size === 1 ? "" : "s"}</Button>
                </div>
              </>
            )}
          {allowed && (list.isError || sib.length === 0) && !list.isPending && <div className="flex justify-end"><Button variant="secondary" onClick={close}>Close</Button></div>}
        </div>
      </Modal>
    </>
  );
}
