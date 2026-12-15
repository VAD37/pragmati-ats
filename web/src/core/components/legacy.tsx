// The shell's banner strip. Everything else pre-v2 here was dead and is gone: see KIT.md for the kit.
import type { ReactNode } from 'react';
import { Icon } from './Icon';

/** DS 4.4 banner: 40px, leading icon, one line, optional action on the right. Lock colours for compliance, amber for the kill switch. */
export function Banner({ kind, children }: { kind: 'warn' | 'lock' | 'info'; children: ReactNode }) {
  return <div className={`banner banner-${kind}`} role="status"><Icon name={kind === 'lock' ? 'lock' : kind === 'warn' ? 'flag' : 'check'} />{children}</div>;
}
