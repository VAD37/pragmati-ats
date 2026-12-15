// Inline SVG icons: 16px grid, 1.5 stroke, currentColor. No icon font, no sparkle or "AI magic" glyphs (DS 1).
const P: Record<string, string> = {
  plus: 'M8 3.5v9M3.5 8h9',
  upload: 'M8 10.5v-7M5 6l3-3 3 3M3 10.5v2h10v-2',
  download: 'M8 3v7M5 7.5l3 3 3-3M3 10.5v2h10v-2',
  send: 'M13.5 2.5 7 9M13.5 2.5 9.5 13.5 7 9 2.5 6.5z',
  link: 'M6.8 9.2a2.6 2.6 0 0 0 3.7 0l2-2a2.6 2.6 0 0 0-3.7-3.7l-.7.7M9.2 6.8a2.6 2.6 0 0 0-3.7 0l-2 2a2.6 2.6 0 0 0 3.7 3.7l.7-.7',
  copy: 'M5.5 5.5v-2a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-2M3.5 5.5h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1z',
  check: 'M3 8.5l3.2 3.2L13 4.8',
  x: 'M4 4l8 8M12 4l-8 8',
  search: 'M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM10.6 10.6 14 14',
  filter: 'M2.5 3.5h11l-4.2 5v4l-2.6 1v-5z',
  sliders: 'M2.5 4.5h6M11.5 4.5h2M2.5 11.5h2M7.5 11.5h6M10 3v3M6 10v3',
  'chevron-right': 'M6 3.5 10.5 8 6 12.5',
  'chevron-down': 'M3.5 6 8 10.5 12.5 6',
  'chevron-left': 'M10 3.5 5.5 8 10 12.5',
  flag: 'M3.5 14V2.5M3.5 3h8l-1.6 2.75L11.5 8.5h-8',
  shield: 'M8 2 3 4v3.6c0 3 2 5.3 5 6.4 3-1.1 5-3.4 5-6.4V4z',
  eye: 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  user: 'M8 8a2.75 2.75 0 1 0 0-5.5A2.75 2.75 0 0 0 8 8zM2.75 13.5c.5-2.3 2.6-3.5 5.25-3.5s4.75 1.2 5.25 3.5',
  users: 'M6 8a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM1.5 13.5c.4-2.1 2.2-3.2 4.5-3.2s4.1 1.1 4.5 3.2M10.5 3.2a2.5 2.5 0 0 1 0 4.6M12 10.5c1.4.4 2.3 1.4 2.5 3',
  briefcase: 'M2.5 5h11a.5.5 0 0 1 .5.5v7a.5.5 0 0 1-.5.5h-11a.5.5 0 0 1-.5-.5v-7a.5.5 0 0 1 .5-.5zM5.5 5V3.5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1V5M2 8.5h12',
  clock: 'M8 14A6 6 0 1 0 8 2a6 6 0 0 0 0 12zM8 4.5V8l2.5 1.5',
  refresh: 'M13.5 8a5.5 5.5 0 0 1-9.6 3.7M2.5 8a5.5 5.5 0 0 1 9.6-3.7M12.5 2v2.5H10M3.5 14v-2.5H6',
  more: 'M3.5 8h.01M8 8h.01M12.5 8h.01',
  help: 'M8 14A6 6 0 1 0 8 2a6 6 0 0 0 0 12zM6.2 6.3A1.9 1.9 0 0 1 8 5c1 0 1.9.7 1.9 1.7 0 1.3-1.9 1.5-1.9 2.8M8 11.4h.01',
  external: 'M9 2.5h4.5V7M13.5 2.5 7.5 8.5M11.5 9.5v3a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1h3',
  home: 'M2.5 7.5 8 2.5l5.5 5v5.5a.5.5 0 0 1-.5.5H9.75V10h-3.5v3.5H3a.5.5 0 0 1-.5-.5z',
  list: 'M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01',
  layers: 'M8 2 2 5l6 3 6-3zM2 8l6 3 6-3M2 11l6 3 6-3',
  activity: 'M1.5 8h3l2-5 3 10 2-5h3',
  trash: 'M3 4.5h10M6.5 4.5v-2h3v2M4.5 4.5l.5 9h6l.5-9M6.75 7v4M9.25 7v4',
  lock: 'M4 7.5h8a.5.5 0 0 1 .5.5v5a.5.5 0 0 1-.5.5H4a.5.5 0 0 1-.5-.5V8a.5.5 0 0 1 .5-.5zM5.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5',
  file: 'M4 2.5h5l3 3v8H4zM9 2.5v3h3',
  panel: 'M2.5 3h11v10h-11zM6 3v10',
};

export type IconName =
  | 'plus' | 'upload' | 'download' | 'send' | 'link' | 'copy' | 'check' | 'x' | 'search' | 'filter' | 'sliders'
  | 'chevron-right' | 'chevron-down' | 'chevron-left' | 'flag' | 'shield' | 'eye' | 'user' | 'users' | 'briefcase'
  | 'clock' | 'refresh' | 'more' | 'help' | 'external' | 'home' | 'list' | 'layers' | 'activity' | 'trash' | 'lock'
  | 'file' | 'panel';
export const ICON_NAMES = Object.keys(P) as IconName[];

/** Decorative by default (aria-hidden). Pass `label` when the icon stands alone. */
export function Icon({ name, size = 16, label }: { name: IconName; size?: number; label?: string }) {
  return (
    <svg className="ico" width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={name === 'more' ? 2.2 : 1.5}
      strokeLinecap="round" strokeLinejoin="round" role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true} focusable="false">
      <path d={P[name]} />
    </svg>
  );
}
