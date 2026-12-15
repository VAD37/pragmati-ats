import { useEffect, useRef, type ReactNode } from 'react';
import { useApp } from '../state';
import { S } from '../strings';
import { Icon } from './Icon';

function useEscape(onClose: (() => void) | undefined, off?: boolean) {
  useEffect(() => {
    if (off || !onClose) return;
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [off, onClose]);
}

/** Right pane of the DS 60/40 split. Put it next to the list inside `.split`; it never covers the list. */
export function SlideOver({ title, meta, onClose, footer, children, testId = 'evidence' }: { title: string; meta?: ReactNode; onClose: () => void; footer?: ReactNode; children: ReactNode; testId?: string }) {
  useEscape(onClose);
  return (
    <aside className="slide" aria-label={title} data-testid={testId}>
      <header className="slide-head">
        <div className="grow"><h2>{title}</h2>{meta && <div className="slide-meta num">{meta}</div>}</div>
        <button type="button" className="btn btn-icon" title={S.close} aria-label={S.close} onClick={onClose}><Icon name="x" /></button>
      </header>
      <div className="slide-body">{children}</div>
      {footer && <footer className="slide-foot">{footer}</footer>}
    </aside>
  );
}

export function Modal({ width = 440, title, children, footer, onClose, blocking }: { width?: 440 | 560; title: string; children: ReactNode; footer?: ReactNode; onClose?: () => void; blocking?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.focus(); }, []);
  useEscape(onClose, blocking);
  return (
    <div className="scrim" onMouseDown={(e) => { if (e.target === e.currentTarget && !blocking) onClose?.(); }}>
      <div className={`modal w${width}`} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
        <header><h2>{title}</h2></header>
        <div className="body">{children}</div>
        {footer && <footer>{footer}</footer>}
      </div>
    </div>
  );
}

/** DS 4.4 drawer over the page: 480 (default), 640 or 960 wide; sticky header, scrolling body, sticky footer for its one primary. */
export function Drawer({ title, meta, width = 480, onClose, footer, children, testId = 'drawer', surface }: { title: string; meta?: ReactNode; width?: 480 | 640 | 960; onClose: () => void; footer?: ReactNode; children: ReactNode; testId?: string; surface?: string }) {
  useEscape(onClose);
  return (
    <aside className={`drawer-v2 w${width}`} role="dialog" aria-label={title} data-testid={testId} data-surface={surface ?? testId}>
      <header className="slide-head">
        <div className="grow"><h2>{title}</h2>{meta && <div className="slide-meta num">{meta}</div>}</div>
        <button type="button" className="btn btn-icon" title={S.close} aria-label={S.close} onClick={onClose}><Icon name="x" /></button>
      </header>
      <div className="slide-body">{children}</div>
      {footer && <footer className="slide-foot">{footer}</footer>}
    </aside>
  );
}

/** One toast line. Screens call useApp().toast(msg, kind); the shell renders <Toasts/>. */
export function Toast({ msg, kind = 'ok', onDismiss }: { msg: string; kind?: 'ok' | 'err'; onDismiss?: () => void }) {
  return (
    <div className={`toast ${kind === 'err' ? 'err' : ''}`} role={kind === 'err' ? 'alert' : 'status'}>
      <Icon name={kind === 'err' ? 'x' : 'check'} />
      <span className="grow">{msg}</span>
      {onDismiss && <button type="button" className="btn btn-icon btn-sm" title={S.dismiss} aria-label={S.dismiss} onClick={onDismiss}><Icon name="x" size={14} /></button>}
    </div>
  );
}
export function Toasts() {
  const { toasts, dismissToast } = useApp();
  return <div className="toasts" aria-live="polite">{toasts.map((t) => <Toast key={t.id} msg={t.msg} kind={t.kind} onDismiss={() => dismissToast(t.id)} />)}</div>;
}
