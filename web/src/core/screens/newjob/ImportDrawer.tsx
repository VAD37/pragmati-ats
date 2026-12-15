// New job, step 1: `Import from {source}` (contract C3 + the job-source port). One row per open item: title, then unit · {n} open · budget or start.
// An item already imported shows `Imported` and opens its job. Picking a row fills the job text and goes on to criteria.
import { Link } from 'react-router-dom';
import type { SourceItem, SourceList } from '../../types.jobs';
import { S } from '../../strings';
import { jobPath } from '../../api.jobs';
import { Drawer } from '../../components/overlays';
import { EmptyState, ErrorState, Skeleton, Tag } from '../../components/ui';
import { useApp } from '../../state';

export const budgetText = (i: SourceItem) => (i.budget?.currency === 'VND' ? S.njBudgetMo(Math.round(i.budget.amount / 1e6)) : i.budget ? `${i.budget.amount.toLocaleString()} ${i.budget.currency}` : null);

export function ImportDrawer({ name, list, failed, busyRef, onPick, onRetry, onClose }: {
  name: string; list: SourceList | null; failed: boolean; busyRef: string | null; onPick: (ref: string) => void; onRetry: () => void; onClose: () => void;
}) {
  const { term } = useApp();
  const open = list?.items.filter((i) => !i.imported_job_id).length ?? 0;
  const facts = (i: SourceItem) => [i.ref, S.njImportOpen(i.headcount), budgetText(i) ?? (i.start_date ? S.njStarts(i.start_date) : null)].filter(Boolean).join(' · ');
  const line = (i: SourceItem) => <span className="nj-src-facts">{facts(i)} · <span data-quote>{i.unit}</span></span>;
  return (
    <Drawer title={S.njImportTitle(name, term('job_plural', S.navJobs))} meta={list ? S.njImportCount(open) : undefined} onClose={onClose} testId="import-source" surface="import-source">
      {failed ? <ErrorState title={S.njImportErr(name)} onRetry={onRetry} />
        : !list ? <Skeleton />
        : list.items.length === 0 ? <EmptyState title={S.njImportEmpty} icon="briefcase" />
        : (
          <ul className="nj-src" aria-label={S.njImportTitle(name, term('job_plural', S.navJobs))}>
            {list.items.map((i) => (
              <li key={i.ref}>
                {i.imported_job_id
                  ? <Link className="nj-src-row is-done" to={jobPath(i.imported_job_id)} data-testid="source-row">
                      <span className="grow"><strong data-quote>{i.title}</strong>{line(i)}</span>
                      <Tag>{S.njImported}</Tag>
                    </Link>
                  : <button type="button" className="nj-src-row" data-testid="source-row" aria-busy={busyRef === i.ref} disabled={busyRef != null} onClick={() => onPick(i.ref)}>
                      <span className="grow"><strong data-quote>{i.title}</strong>{line(i)}</span>
                      {busyRef === i.ref && <i className="spin" aria-hidden="true" />}
                    </button>}
              </li>
            ))}
          </ul>
        )}
    </Drawer>
  );
}
