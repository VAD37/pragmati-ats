import { Button, Modal } from '../components/ui';
import { S } from '../strings';
import '../styles/list.css';

/** Confirm (440) before keyword-only people go out (contract C5): a title and two facts. Primary waits; secondary sends. */
export function KeywordConfirm({ k, n, onWait, onSend }: { k: number; n: number; onWait: () => void; onSend: () => void }) {
  return (
    <Modal title={S.kwTitle} onClose={onWait}
      footer={<><Button onClick={onSend}>{S.kwSend}</Button><Button variant="primary" data-primary onClick={onWait}>{S.kwWait}</Button></>}>
      <ul className="facts-list num" data-testid="keyword-confirm">
        <li>{S.kwFact(k, n)}</li>
      </ul>
    </Modal>
  );
}
