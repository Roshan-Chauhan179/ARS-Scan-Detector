/** ARS Scan Detector logo mark (ARS initials inside scan brackets). Decorative by default; pass `title` to expose it to screen readers. */
export function BrandLogo({ size = 28, title, className }: { size?: number; title?: string; className?: string }) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width={size} height={size} className={className}
      role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} focusable="false">
      <rect width="64" height="64" rx="14" fill="#101B2D" />
      <g fill="none" stroke="#38BDF8" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M10 20V14a4 4 0 0 1 4-4h6" /><path d="M44 10h6a4 4 0 0 1 4 4v6" />
        <path d="M54 44v6a4 4 0 0 1-4 4h-6" /><path d="M20 54h-6a4 4 0 0 1-4-4v-6" />
      </g>
      <g fill="none" stroke="#FFFFFF" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" transform="translate(-2.5 0)">
        <path d="M13 42 19.5 22 26 42M15.6 35h7.8" />
        <path d="M30 42V22h6a5 5 0 0 1 0 10h-6M36 32l6 10" />
        <path d="M55 25c-1.5-2-4-3-6.5-2.2-3 1-3.5 4.5-.8 6.2 2.2 1.4 5 1.6 6 3.8 1.2 2.8-1.2 5-4.5 4.8-2.2-.1-3.8-1-5-2.3" />
      </g>
    </svg>
  );
}
