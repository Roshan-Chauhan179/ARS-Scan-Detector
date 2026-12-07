import { Archive, File as FileGeneric, FileSpreadsheet, FileText, Film, Image as ImageIcon, Music } from "lucide-react";
import { fileKind, type FileKind } from "../utils/files";

const ICONS: Record<FileKind, typeof FileGeneric> = {
  image: ImageIcon, pdf: FileText, document: FileText, sheet: FileSpreadsheet, text: FileText, video: Film, audio: Music, archive: Archive, other: FileGeneric,
};

/** File-type icon. Decorative: the file name is always shown next to it. */
export default function FileIcon({ extension, className = "h-5 w-5" }: { extension: string; className?: string }) {
  const Icon = ICONS[fileKind(extension)];
  return <Icon className={`${className} shrink-0 text-muted-foreground`} aria-hidden />;
}
