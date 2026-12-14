import { fire } from '../api';
import { Modal } from '../components/ui';
import { DEG } from '../strings';

/** Level 2 confirm (440) before anything with keyword-only people leaves the building. */
export function KeywordConfirm({ k, n, onWait, onSend }: { k: number; n: number; onWait: () => void; onSend: () => void }) {
  return (
    <Modal title={DEG.confirmTitle} onClose={() => { fire('shortlist.keyword_confirm', { choice: 'Wait for AI', k, n }); onWait(); }}
      footer={<>
        <button className="btn btn-secondary" onClick={() => { fire('shortlist.keyword_confirm', { choice: 'Wait for AI', k, n }); onWait(); }}>{DEG.wait}</button>
        <button className="btn btn-primary" onClick={onSend}>{DEG.sendAnyway}</button></>}>
      <p>{DEG.confirmBody(k, n)}</p>
    </Modal>
  );
}
