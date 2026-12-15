// PLACEHOLDER (foundation): the jobs builder replaces this file. It shows the form-step recipe.
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../state';
import { S } from '../strings';
import { Button, Card, PageHead, Stepper } from '../components/ui';

export function NewJob() {
  const { term } = useApp();
  const [text, setText] = useState('');
  return (
    <div className="page page-narrow">
      <PageHead title={S.newJob} crumb={[{ label: term('job_plural', 'Jobs'), to: '/' }]} />
      <Stepper steps={['Job description', 'Criteria', 'Rank']} current={0} />
      <Card title="Job description">
        <label className="field"><span className="field-label">Paste the JD</span>
          <textarea className="textarea" rows={10} value={text} onChange={(e) => setText(e.target.value)} /></label>
      </Card>
      <div className="form-foot">
        <Link to="/" className="btn btn-ghost">{S.cancel}</Link>
        <Button variant="primary" icon="chevron-right" disabled={!text.trim()}>Draft criteria</Button>
      </div>
    </div>
  );
}
