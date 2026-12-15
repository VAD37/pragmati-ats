import { Button, Icon } from '../components/ui';
import { S } from '../strings';

/** Heading of the `Flagged` tab (contract C4): the same rows, filtered. `Flagged · {n}` and one way back. */
export function FlaggedPanel({ n, onBack }: { n: number; onBack: () => void }) {
  return (
    <div className="jl-flaghead" data-testid="flagged-panel">
      <Icon name="flag" />
      <span className="grow num">{S.flaggedHead(n)}</span>
      <Button size="sm" icon="list" onClick={onBack}>{S.allCvs}</Button>
    </div>
  );
}
