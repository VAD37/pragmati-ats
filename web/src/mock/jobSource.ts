// Mock of the job source (GET /api/job-source, GET /api/job-source/{ref}): mirrors fixtures/job_source/<tenant>.json, short JD texts.
// One item per tenant is already imported (the seeded job made by a recruiter), so the drawer shows both row states.
import type { SourceItem, SourceItemFull, SourceList } from '../core/types.jobs';

type Tenant = 'default' | 'silico';
interface Seed extends Omit<SourceItem, 'imported_job_id'> { must: string[]; nice: string[]; about: string; seededJob?: string }
const vnd = (m: number) => ({ amount: m * 1_000_000, currency: 'VND', period: 'month' });
const SEEDS: Record<Tenant, { name: string; items: Seed[] }> = {
  default: { name: 'PeopleCore', items: [
    { ref: 'REQ-2026-0412', title: 'SME Relationship Manager', unit: 'SME Banking, Ho Chi Minh City Branch', headcount: 2, budget: vnd(42), opened_at: '2026-11-18', hiring_manager: 'Branch Hiring Manager',
      about: 'You own a portfolio of about 60 small and medium business clients and grow lending and deposits.', must: ['5+ years in SME or commercial banking relationship management', 'Credit appraisal of SME loan proposals, including cash flow analysis', 'Financial statement analysis of business clients', 'KYC and AML checks at onboarding and periodic review'], nice: ['Trade finance products (letters of credit, guarantees)'] },
    { ref: 'REQ-2026-0418', title: 'Credit Risk Analyst', unit: 'Risk Management Division, Head Office Hanoi', headcount: 1, budget: vnd(31), opened_at: '2026-11-21', hiring_manager: 'Head of Credit Risk',
      about: 'You review corporate and SME credit proposals before they reach the credit committee.', must: ['3+ years in credit risk, credit appraisal or underwriting at a bank', 'Financial statement and cash flow analysis', 'Knowledge of SBV Circular 11/2021 loan classification', 'SQL to pull portfolio data'], nice: ['IFRS 9 staging and expected credit loss'] },
    { ref: 'REQ-2026-0423', title: 'Branch Operations Supervisor', unit: 'Retail Banking, Da Nang Branch', headcount: 1, budget: vnd(26), opened_at: '2026-11-25', hiring_manager: 'Branch Director',
      about: 'You run the daily operations of the branch: tellers, back office, cash and vault control.', must: ['4+ years in branch operations at a Vietnamese commercial bank', 'Cash management, vault control and end-of-day reconciliation', 'Supervising a team of tellers', 'KYC, AML and internal control procedures'], nice: ['Core banking system (T24 or similar)'] },
    { ref: 'REQ-2026-0427', title: 'AML Compliance Officer', unit: 'Compliance Division, Head Office Hanoi', headcount: 2, budget: vnd(38), opened_at: '2026-11-28', hiring_manager: 'Head of Compliance',
      about: 'You investigate transaction monitoring alerts and file suspicious transaction reports.', must: ['3+ years in AML, KYC or financial crime compliance at a bank', 'Transaction monitoring alert investigation', 'Suspicious transaction reporting', 'Customer due diligence and enhanced due diligence'], nice: ['CAMS certification'] },
    { ref: 'REQ-2026-0431', title: 'Personal Banking Officer', unit: 'Retail Banking, Can Tho Branch', headcount: 3, budget: vnd(18), opened_at: '2026-12-01', hiring_manager: 'Branch Hiring Manager',
      about: 'You serve individual customers: accounts, savings, cards, consumer loans and bancassurance.', must: ['2+ years in retail banking sales or customer service', 'Consumer lending and card products', 'KYC at account opening', 'Meeting monthly sales targets'], nice: ['Bancassurance license'] },
    { ref: 'REQ-2026-0436', title: 'Treasury Dealer, FX and Money Market', unit: 'Treasury Division, Head Office Hanoi', headcount: 1, budget: vnd(52), opened_at: '2026-12-03', hiring_manager: 'Head of Treasury',
      about: 'You execute FX deals for corporate clients and manage short-term VND and USD liquidity.', must: ['3+ years as a dealer in FX or money market at a bank', 'FX spot, forward and swap execution', 'Interbank liquidity management', 'Bloomberg or Refinitiv terminals'], nice: ['ACI Dealing Certificate'] },
    { ref: 'REQ-2026-0405', title: 'SME Credit Analyst', unit: 'Hanoi Central Branch', headcount: 1, budget: vnd(28), opened_at: '2026-11-10', hiring_manager: 'Branch Hiring Manager', seededJob: 'cb-sme-analyst',
      about: 'You appraise SME loan proposals for the branch.', must: ['3+ years in SME credit appraisal', 'Financial statement analysis'], nice: [] },
  ] },
  silico: { name: 'Bench ERP', items: [
    { ref: 'DMD-2026-118', title: 'Senior Java Engineer, Payments Backend', unit: 'US FinTech Pod', headcount: 2, budget: null, start_date: '2027-01-11', hiring_manager: 'Client Engineering Lead',
      about: 'You build the client\'s card-payments authorization and settlement services.', must: ['6+ years of backend development in Java', 'Spring Boot microservices in production', 'PostgreSQL and data modelling', 'Kafka or another message broker'], nice: ['Payments or card-processing domain'] },
    { ref: 'DMD-2026-121', title: 'Senior Data Engineer, Streaming', unit: 'EU Retail Analytics Pod', headcount: 1, budget: null, start_date: '2027-01-18', hiring_manager: 'Client Engineering Lead',
      about: 'You build and run the streaming and batch pipelines behind the client\'s retail analytics.', must: ['5+ years building production data pipelines', 'Python and SQL', 'Kafka streaming in production', 'Spark or PySpark at scale'], nice: ['dbt and Snowflake'] },
    { ref: 'DMD-2026-124', title: 'React Frontend Engineer', unit: 'Japan Insurance Pod', headcount: 2, budget: null, start_date: '2027-02-01', hiring_manager: 'Delivery Pod Lead',
      about: 'You build the client\'s policy self-service portal.', must: ['4+ years of frontend development', 'React and TypeScript', 'Accessible UI and responsive layouts', 'Unit and end-to-end testing'], nice: ['Japanese reading at N3 or above'] },
    { ref: 'DMD-2026-127', title: 'DevOps Engineer, Kubernetes', unit: 'Singapore Logistics Pod', headcount: 1, budget: null, start_date: '2027-01-25', hiring_manager: 'Client Engineering Lead',
      about: 'You run the client\'s container platform on AWS.', must: ['4+ years in DevOps or platform engineering', 'Kubernetes in production', 'Terraform or another infrastructure-as-code tool', 'CI/CD pipelines'], nice: ['Helm and Argo CD'] },
    { ref: 'DMD-2026-133', title: 'Mobile Engineer, Flutter', unit: 'Australia Health Pod', headcount: 2, budget: null, start_date: '2027-02-15', hiring_manager: 'Client Engineering Lead',
      about: 'You build the client\'s patient app for iOS and Android.', must: ['3+ years of mobile development', 'Flutter and Dart in production apps', 'REST APIs and offline storage'], nice: ['WebRTC video'] },
    { ref: 'DMD-2026-112', title: 'QA Automation Engineer', unit: 'EU Retail Pod', headcount: 1, budget: null, start_date: '2027-01-04', hiring_manager: 'Delivery Pod Lead', seededJob: 'si-qa',
      about: 'You own test automation for the pod.', must: ['3+ years in test automation', 'Playwright or Cypress'], nice: [] },
  ] },
};
const imported: Record<Tenant, Record<string, string>> = { default: {}, silico: {} };
/** Demo reset: imports made live go away. */
export function resetJobSource(): void { imported.default = {}; imported.silico = {}; }
const jobOf = (t: Tenant, s: Seed) => imported[t][s.ref] ?? s.seededJob ?? null;
const strip = ({ must: _m, nice: _n, about: _a, seededJob: _s, ...rest }: Seed): Omit<SourceItem, 'imported_job_id'> => rest;
const textOf = (s: Seed) => `${s.title}\n${s.unit}\n\nAbout the role\n${s.about}\n\nRequirements\n${s.must.map((m) => `- ${m}`).join('\n')}\n${s.nice.length ? `\nNice to have\n${s.nice.map((m) => `- ${m}`).join('\n')}\n` : ''}`;

export const sourceList = (t: Tenant): SourceList => ({ name: SEEDS[t].name, items: SEEDS[t].items.map((s) => ({ ...strip(s), imported_job_id: jobOf(t, s) })) });
export function sourceItem(t: Tenant, ref: string): SourceItemFull | null {
  const s = SEEDS[t].items.find((x) => x.ref === ref);
  return s ? { ...strip(s), imported_job_id: jobOf(t, s), text: textOf(s), name: SEEDS[t].name } : null;
}
/** POST /api/jobs with source_ref: the job id that already holds the ref, or null after recording the new one. */
export function claimRef(t: Tenant, ref: string, jobId: string): string | null {
  const s = SEEDS[t].items.find((x) => x.ref === ref);
  const had = s ? jobOf(t, s) : null;
  if (had) return had;
  imported[t][ref] = jobId;
  return null;
}
export const refOfJob = (t: Tenant, jobId: string): string | null =>
  SEEDS[t].items.find((s) => jobOf(t, s) === jobId)?.ref ?? null;
