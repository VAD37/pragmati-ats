// Original tab of the evidence pane (ux2-file): the CV as received, inside the app. PDF in a frame, image as an image,
// text as a document page; one ghost "Open in new tab". The bytes come from GET /api/cvs/{id}/file (internal roles only).
import { useEffect, useState } from 'react';
import { MOCK } from '../../api';
import type { Evidence } from '../../types';
import { Button, ErrorState, Skeleton } from '../../components/ui';
import { S } from '../../strings';
import '../../styles/original.css';

type State = { kind: 'loading' } | { kind: 'error' } | { kind: 'ready'; url: string; mime: string; text?: string };

async function loadOriginal(cvId: string): Promise<Blob> {
  if (MOCK) {
    const m = await import('../../../mock');
    const b = m.mockOriginal(cvId);
    if (!b) throw new Error('no file');
    return b;
  }
  const res = await fetch(`/api/cvs/${encodeURIComponent(cvId)}/file`, { credentials: 'include' });
  if (!res.ok) throw new Error(String(res.status));
  return res.blob();
}

function readText(b: Blob): Promise<string> {
  return new Promise((ok, fail) => { const r = new FileReader(); r.onload = () => ok(String(r.result ?? '')); r.onerror = () => fail(r.error); r.readAsText(b, 'utf-8'); });
}

export function OriginalFile({ cvId, file }: { cvId: string; file: NonNullable<Evidence['file']> }) {
  const [st, setSt] = useState<State>({ kind: 'loading' });
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let url = '';
    let live = true;
    setSt({ kind: 'loading' });
    loadOriginal(cvId).then(async (b) => {
      const mime = (file.mime || b.type || 'application/octet-stream').split(';')[0].trim();
      const typed = new Blob([b], { type: mime });  // the type the server sniffed from the bytes, never a guess from the name
      url = URL.createObjectURL(typed);
      const text = mime.startsWith('text/') ? await readText(b) : undefined;
      if (live) setSt({ kind: 'ready', url, mime, text });
    }).catch(() => { if (live) setSt({ kind: 'error' }); });
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [cvId, file.mime, tries]);

  if (st.kind === 'loading') return <div className="ev-orig" data-testid="original-file" aria-busy="true"><Skeleton rows={6} /></div>;
  if (st.kind === 'error') return <div className="ev-orig" data-testid="original-file"><ErrorState title={S.fileLoadFailed} onRetry={() => setTries(tries + 1)} /></div>;
  const open = () => { window.open(st.url, '_blank', 'noopener,noreferrer'); };
  return (
    <div className="ev-orig" data-testid="original-file">
      <div className="ev-orig-bar">
        <span className="muted mono ev-orig-name" title={file.name}>{file.name}</span>
        <Button size="sm" icon="external" onClick={open}>{S.fileOpenTab}</Button>
      </div>
      {st.mime === 'application/pdf' ? (
        // No sandbox attribute: Chrome refuses to show a PDF in a sandboxed frame. Safe here because the frame shows our own blob,
        // typed application/pdf from the server's byte sniff, so it can never render as HTML; the API response itself carries CSP sandbox.
        <iframe className="ev-orig-frame" src={st.url} title={file.name ?? S.tabOriginal} referrerPolicy="no-referrer" />
      ) : st.mime.startsWith('image/') ? (
        <img className="ev-orig-img" src={st.url} alt={file.name ?? S.tabOriginal} />
      ) : st.text !== undefined ? (
        <div className="ev-orig-doc" data-quote>{st.text}</div>
      ) : (
        <div className="ev-orig-none muted">{S.fileNoPreview}</div>
      )}
    </div>
  );
}
