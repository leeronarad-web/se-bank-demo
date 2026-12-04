export function KestrelMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <path d="M14 40c8-2 14-7 18-15 2 6 7 10 18 11-9 2-16 6-20 13-2-5-7-8-16-9z" fill="currentColor" />
      <circle cx="35" cy="24" r="2.2" fill="var(--ink)" />
    </svg>
  );
}
