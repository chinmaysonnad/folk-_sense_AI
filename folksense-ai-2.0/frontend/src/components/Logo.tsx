/**
 * FolkSense mark: a lime leaf (the field) whose vein rises like a trend line
 * ending in a point (the evidence). The same drawing is public/favicon.svg.
 *
 * tone="solid"  dark tile, for any background
 * tone="glass"  leaf only, for places that already sit on a dark tile
 */
export function LogoMark({
  size = 40,
  tone = "solid",
}: {
  size?: number;
  tone?: "solid" | "glass";
}) {
  const glass = tone === "glass";
  return (
    <span className={`brand-mark ${glass ? "brand-mark-glass" : ""}`} style={{ width: size, height: size }}>
      <svg viewBox="0 0 32 32" width="100%" height="100%" aria-hidden="true">
        {!glass && <rect width="32" height="32" rx="8.65" fill="#0F1D13" />}
        <path d="M7.5 24.5C7.5 14.2 14.2 7.5 24.5 7.5C24.5 17.8 17.8 24.5 7.5 24.5Z" fill="#D4F25A" />
        <path
          d="M8.6 23.4L13.2 18.8L15.6 20L20.6 13.2"
          stroke="#0F1D13"
          strokeWidth="1.9"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="20.6" cy="13.2" r="1.55" fill="#0F1D13" />
      </svg>
    </span>
  );
}

/** "Folk" set light, "Sense" set bold — knowledge held lightly, checked firmly. */
export function Wordmark({ suffix }: { suffix?: string }) {
  return (
    <span className="brand-name">
      <span className="brand-folk">Folk</span>Sense
      {suffix && <span className="brand-suffix">{suffix}</span>}
    </span>
  );
}
