// Dev-only reference: every primitive in every variant. Builders and reviewers look here first. Sample data only.
import { useState, type ReactNode } from 'react';
import {
  BandBar, BandChip, Button, Card, CriteriaList, Disclosure, EditableList, EmptyState, ErrorState, Facts, Flag, Icon, ICON_NAMES, Menu, Modal,
  ApprovalGraph, CachedDot, FilterChip, IngestBadge, MustMeter, PageHead, TrustChip, WhyBox, Segmented, Skeleton, SlideOver, StatRow, StatTile, Stepper, Tag, Toast, type Criterion,
} from '../components/ui';

const MUST = [
  'Credit risk experience in retail banking', 'SBV Circular 11 loan classification', 'Managed a team of 5 or more', 'IFRS 9 provisioning', 'Basel II capital reporting',
  'Stakeholder reporting to a risk committee', 'Vietnamese and English, written', 'SQL for portfolio analysis', 'Collateral valuation review', 'Early-warning indicators',
  'Corporate lending files above VND 50bn', 'Credit policy drafting', 'Stress testing', 'Audit findings closed on time', 'CFA or FRM',
];
const crit = (n: number, met: number, part: number): Criterion[] => MUST.slice(0, n).map((text, i) => ({
  id: `m${i}`, text, verdict: i < met ? 'met' : i < met + part ? 'partial' : 'not_found',
  quote: i < met + part ? <><span className="mono">p.1 · L{12 + i}</span> Led retail credit risk reviews across 14 branches, 2019 to 2024.</> : undefined,
}));

const ROWS: { name: string; band: 'A' | 'B' | 'C' | 'D'; score: number; tags: string[]; flag?: string }[] = [
  { name: 'Nguyen Thi Lan', band: 'A', score: 96, tags: ['9 yrs', 'Credit risk'] },
  { name: 'Tran Minh Quan', band: 'A', score: 87, tags: ['9 yrs', 'IFRS 9', 'Internal'] },
  { name: 'Le Hoang Nam', band: 'B', score: 75, tags: ['7 yrs'], flag: 'Years differ' },
  { name: 'Do Quoc Bao', band: 'C', score: 53, tags: ['5 yrs', 'Agency'], flag: 'Possible manipulation' },
  { name: 'Dang Kim Ngan', band: 'D', score: 21, tags: ['Scan'], flag: 'Needs OCR' },
];

function Sec({ title, children }: { title: string; children: ReactNode }) {
  return <section className="kit-sec"><h2>{title}</h2><div className="kit-body">{children}</div></section>;
}

export default function Kit() {
  const [seg, setSeg] = useState('all');
  const [modal, setModal] = useState(false);
  const [why, setWhy] = useState('Dated roles add up');
  const [sel, setSel] = useState<string | null>('Le Hoang Nam');
  const [three, setThree] = useState(MUST.slice(0, 3));
  const [fifteen, setFifteen] = useState(MUST);
  return (
    <div className="page kit">
      <PageHead title="Kit" meta="Credit Director · Hanoi Central · 9 CVs" crumb={[{ label: 'Home', to: '/' }]}
        secondary={<Menu label="Add CVs" icon="upload" items={[{ id: 'f', label: 'Upload files', icon: 'upload' }, { id: 'p', label: 'Pull from job board', icon: 'download' }]} />}
        primary={<Button variant="primary" icon="send">Send 2 to Risk</Button>} />

      <Sec title="Button">
        <div className="row wrap">
          <Button variant="primary" icon="send">Primary</Button>
          <Button icon="download">Ghost</Button>
          <Button>Ghost, no icon</Button>
          <Button variant="icon" icon="refresh" title="Refresh" />
          <Button variant="icon" icon="more" title="More" />
          <Button variant="danger" icon="trash">Danger</Button>
          <Button variant="primary" disabled>Disabled</Button>
          <Button busy>Busy</Button>
          <Button size="sm" icon="copy">Small</Button>
          <Menu label="More" icon="more" iconOnly items={[{ id: 'a', label: 'Export CSV', icon: 'download' }, { id: 'b', label: 'Erase candidate', icon: 'trash', danger: true }]} />
        </div>
      </Sec>

      <Sec title="Score chip, Tag, Flag">
        <div className="row wrap">
          <BandChip band="A" score={96} /><BandChip band="B" score={75} /><BandChip band="C" score={53} /><BandChip band="D" score={21} />
          <span className="kit-gap" />
          <BandChip band="A" score={96} size="sm" /><BandChip band="B" score={75} size="sm" /><BandChip band="C" score={53} size="sm" /><BandChip band="D" score={21} size="sm" />
          <span className="kit-gap" />
          <BandChip band="B" keyword /><BandChip band="D" />
        </div>
        <div className="row wrap">
          <Tag>9 yrs</Tag><Tag>Credit risk</Tag><Tag icon="users">Internal</Tag><Tag icon="briefcase">Agency</Tag>
          <span className="kit-gap" />
          <Flag>Possible manipulation</Flag><Flag tone="lock">Locked</Flag><Flag tone="info">Duplicate</Flag>
        </div>
        <div className="row wrap">
          <TrustChip>PII Redacted Pre-Inference</TrustChip><TrustChip icon="check">RLS Context Verified</TrustChip>
          <span className="kit-gap" />
          <IngestBadge ingest="complete" pages={2} /><IngestBadge ingest="partial" /><IngestBadge ingest="needs_ocr" /><IngestBadge ingest="failed" /><IngestBadge ingest="failed" onOpenRaw={() => undefined} />
          <span className="kit-gap" />
          <CachedDot label="Cached ($0.00)" /><CachedDot label="Instant Cached" />
        </div>
      </Sec>

      <Sec title="Row: name · score · up to 3 tags · 1 flag">
        <div className="split">
          <div className="split-list">
            <div className="toolbar" data-testid="filters">
              <Segmented label="Band" value={seg} onChange={setSeg} options={[{ id: 'all', label: 'All', count: 9 }, { id: 'A', label: 'A', count: 2 }, { id: 'B', label: 'B', count: 3 }, { id: 'C', label: 'C', count: 2 }, { id: 'D', label: 'D', count: 2 }]} />
              <label className="search"><Icon name="search" /><input className="input" placeholder="Search" aria-label="Search" /></label>
              <span className="grow" />
              <CachedDot label="Cached ($0.00)" />
              <Button variant="icon" icon="sliders" title="Weights" />
            </div>
            <Card flush>
              <ul className="list">
                {ROWS.map((r) => (
                  <li key={r.name}>
                    <div className={`list-row ${sel === r.name ? 'sel' : ''}`} data-testid="row" role="button" tabIndex={0} onClick={() => setSel(r.name)}>
                      <input type="checkbox" className="check" aria-label={`Select ${r.name}`} defaultChecked={r.band === 'A'} onClick={(e) => e.stopPropagation()} />
                      <strong className="row-title row-name">{r.name}</strong>
                      <BandChip band={r.band} score={r.score} />
                      <span className="row-tags grow">{r.tags.map((t) => <Tag key={t}>{t}</Tag>)}</span>
                      {r.flag && <Flag tone={r.band === 'D' ? 'lock' : 'warn'}>{r.flag}</Flag>}
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
          {sel && (
            <SlideOver title={sel} meta="p.1–2 · 9 yrs · Hanoi" onClose={() => setSel(null)} footer={<><Button icon="flag">Change band</Button><Button variant="primary" icon="plus">Add to shortlist</Button></>}>
              <div className="row"><BandChip band="B" score={75} /><MustMeter met={9} total={15} partial={2} /></div>
              <Facts title="Possible manipulation found" label="Found" tone="warn" icon="flag" items={['Hidden white text, p.2 L41', 'Job description copied, 38 lines']} />
              <Facts title="Fit" label="Why" items={['7 years in retail credit risk', 'Led a team of 6', 'No IFRS 9 work shown']} />
              <CriteriaList items={crit(15, 9, 2)} />
            </SlideOver>
          )}
        </div>
      </Sec>

      <Sec title="MustMeter and CriteriaList: 3 and 15 criteria">
        <div className="kit-grid">
          <Card title="3 criteria"><MustMeter met={2} total={3} /><CriteriaList items={crit(3, 2, 0)} /></Card>
          <Card title="15 criteria"><MustMeter met={9} total={15} partial={2} /><CriteriaList items={crit(15, 9, 2)} /></Card>
        </div>
      </Sec>

      <Sec title="EditableList: 3 and 15 items">
        <div className="kit-grid">
          <EditableList title="Must-haves" items={three} onChange={setThree} placeholder="Add a must-have" />
          <EditableList title="Must-haves" items={fifteen} onChange={setFifteen} placeholder="Add a must-have" />
        </div>
      </Sec>

      <Sec title="TwoColumn: guest packet, CV left, evidence right">
        <div className="two-col">
          <Card title="CV" action={<IngestBadge ingest="complete" pages={2} />}><div className="muted mono">p.1 · L12 Led retail credit risk reviews across 14 branches</div></Card>
          <Card title="Evidence" action={<span className="row"><TrustChip>PII Redacted Pre-Inference</TrustChip><TrustChip icon="check">RLS Context Verified</TrustChip></span>}><div className="row"><BandChip band="A" score={96} /><MustMeter met={5} total={5} /></div></Card>
        </div>
      </Sec>

      <Sec title="StatTile, BandBar">
        <StatRow>
          <StatTile value={3} label="Jobs open" />
          <StatTile value={27} label="CVs" />
          <StatTile value={6} label="Band A" to="/" />
          <StatTile value="412 s" label="Upload to shortlist" hint="Target 900 s" />
        </StatRow>
        <div className="kit-grid">
          <Card title="Legend"><BandBar counts={{ A: 2, B: 3, C: 2, D: 2 }} legend /></Card>
          <Card title="Bare"><BandBar counts={{ A: 6, B: 1 }} /><BandBar counts={{}} /></Card>
        </div>
      </Sec>

      <Sec title="Facts, Disclosure, Segmented, Stepper">
        <div className="kit-grid">
          <Card>
            <Facts title="Possible manipulation found" label="Found" tone="warn" icon="flag" items={['Hidden white text, p.2 L41', 'Job description copied, 38 lines']} />
            <Facts title="Personal details hidden" label="Hidden" tone="ok" icon="shield" items={['Name', 'Phone', 'Email', '2 employers']} />
            <Facts title="Link revoked" tone="lock" icon="lock" />
          </Card>
          <Card>
            <Disclosure label="Weights" icon="sliders"><div className="muted">Four sliders go here.</div></Disclosure>
            <Disclosure label="Met" count={9} defaultOpen><div className="muted">Open by default.</div></Disclosure>
            <div className="row wrap">
              <Segmented label="View" size="sm" value={seg} onChange={setSeg} options={[{ id: 'all', label: 'All' }, { id: 'A', label: 'Flagged' }]} />
              <span className="kit-gap" />
              <span className="muted">Band</span>
              {(['A', 'B', 'C', 'D'] as const).map((b, i) => <FilterChip key={b} active={seg === b} onClick={() => setSeg(seg === b ? 'all' : b)} count={[2, 3, 2, 2][i]}>{b}</FilterChip>)}
              <FilterChip active={false} onClick={() => undefined} count={1}>Flagged</FilterChip>
              <span className="ai-tag">AI draft</span>
            </div>
            <Stepper steps={['Job description', 'Criteria', 'Rank']} current={1} />
          </Card>
        </div>
      </Sec>

      <Sec title="WhyBox, ApprovalGraph">
        <div className="kit-grid">
          <Card title="Change band"><WhyBox label="Why" value={why} onChange={setWhy} /></Card>
          <Card title="Approvals"><ApprovalGraph nodes={[{ label: 'Branch Manager', state: 'Approved' }, { label: 'Risk Committee', state: 'Pending' }]} /><ApprovalGraph nodes={[{ label: 'Branch Manager', state: 'Hold' }, { label: 'Risk Committee', state: 'Declined' }]} /><ApprovalGraph nodes={[{ label: 'Branch Manager', state: 'Auto-Reminder Sent' }, { label: 'Risk Committee', state: 'SLA Escalated' }]} /></Card>
        </div>
      </Sec>

      <Sec title="Form">
        <div className="kit-grid">
          <Card title="Fields">
            <label className="field"><span className="field-label">Title</span><input className="input" defaultValue="Credit Director" /></label>
            <label className="field"><span className="field-label">Unit</span><select className="select" defaultValue="h"><option value="h">Hanoi Central</option><option>District 1</option></select></label>
            <label className="field"><span className="field-label">Reason</span><textarea className="textarea" rows={3} defaultValue="Nhân viên Kiểm soát Nội bộ" /><span className="field-err">12/20</span></label>
          </Card>
          <Card title="States">
            <EmptyState title="No CVs yet" icon="upload" action={<Button icon="upload">Add CVs</Button>} />
            <ErrorState title="List did not load" onRetry={() => undefined} />
            <Skeleton rows={3} />
          </Card>
        </div>
      </Sec>

      <Sec title="Modal, Toast">
        <div className="row wrap">
          <Button onClick={() => setModal(true)}>Open modal</Button>
          <div className="kit-toasts"><Toast msg="Shortlist sent" onDismiss={() => undefined} /><Toast kind="err" msg="Upload did not finish" onDismiss={() => undefined} /></div>
        </div>
        {modal && (
          <Modal title="Send 2 to Risk" onClose={() => setModal(false)} footer={<><Button onClick={() => setModal(false)}>Cancel</Button><Button variant="primary" icon="link">Create link</Button></>}>
            <Facts title="Nguyen Thi Lan, Tran Minh Quan" label="Sent" items={['Scores and evidence', 'No names, no pay']} />
          </Modal>
        )}
      </Sec>

      <Sec title="Icon">
        <div className="kit-icons">{ICON_NAMES.map((n) => <span key={n} title={n}><Icon name={n} /><code>{n}</code></span>)}</div>
      </Sec>
    </div>
  );
}
