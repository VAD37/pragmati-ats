import { createContext, useContext, useEffect } from 'react';

export interface Crumb { label: string; to: string }
export interface ShellHead { title: string; crumb?: Crumb[] }
export interface ShellCtx { setHead: (h: ShellHead | null) => void; collapseRail: (v: boolean) => void }
export const ShellContext = createContext<ShellCtx>({ setHead: () => undefined, collapseRail: () => undefined });

/** PageHead hands its title and crumb to the shell, which draws the breadcrumb (top bar on the rail shell, a back link on the top-nav shell). */
export function useShellHead(title: string, crumb: Crumb[] | undefined): void {
  const { setHead } = useContext(ShellContext);
  const key = crumb?.map((c) => `${c.to}|${c.label}`).join('>') ?? '';
  useEffect(() => {
    setHead({ title, crumb });
    return () => setHead(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [title, key, setHead]);
}
/** Screens call this with true while the slide-over is open; the rail folds to icons under 1440px. */
export const useRailCollapse = () => useContext(ShellContext).collapseRail;
