import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Class-name helper used by the shadcn/ui components (MIT, see THIRD_PARTY_NOTICES.md). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
