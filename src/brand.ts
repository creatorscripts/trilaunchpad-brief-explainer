// TriLaunchpad brand colors: the ONLY place video colors are defined. Same values as the triathlon.mx theme (--tl-*).
// Rules: 1) CORAL and TEAL as a fill always carry INK text, never white. 2) Colored text on a light background uses the _DEEP shades.
// 3) On dark or photo backgrounds use CORAL, TEAL or white. New TriLaunchpad videos import from here; no other accent colors.
export const BRAND = {
  CORAL: "#FF6B6B",
  CORAL_DEEP: "#C13B42",
  TEAL: "#4ECDC4",
  TEAL_DEEP: "#008F89",
  SKY: "#45B7D1",
  PURPLE: "#764BA2",
  INK: "#060C0F",
  PAPER: "#F9F6F1",
  SAND: "#E9E4DC",
  MUTED: "#565E60",
} as const;
