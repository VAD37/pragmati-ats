import { describe, expect, it } from 'vitest';
import { emailBody, emailDoc } from './EmailView';

const HTML = '<p><a href="https://x.test/g/abc…">Open shortlist</a> <a href="https://x.test/g/abc…?c=Candidate%20%2301">Open</a> <a href="https://other.test/help">Help</a></p>';

describe('emailDoc', () => {
  it('gives guest links the real key when this browser holds the link', () => {
    const d = emailDoc(HTML, 'abc…', '/g/abcDEFghi123');
    expect(d).toContain('href="https://x.test/g/abcDEFghi123"');
    expect(d).toContain('href="https://x.test/g/abcDEFghi123?c=Candidate%20%2301"');
    expect(d).not.toContain('abc…');
  });
  it('makes guest links inert when the link is not known here, and leaves others alone', () => {
    const d = emailDoc(HTML, 'abc…', null);
    expect(d).not.toContain('/g/');
    expect(d).toContain('href="https://other.test/help"');
    expect(d).toContain('>Open shortlist</a>');
  });
  it('keeps a preview inert', () => {
    expect(emailDoc('<a href="http://h/g/preview?c=E%20%2301">Open</a>', null, null)).not.toContain('href=');
  });
  it('reactivates only the matching reviewer’s links in the clipboard body', () => {
    const text = 'Open shortlist: https://x.test/g/abc…\n   https://x.test/g/abc…?c=Candidate%20%2301';
    expect(emailBody(text, 'abc…', '/g/abcDEFghi123')).toBe('Open shortlist: https://x.test/g/abcDEFghi123\n   https://x.test/g/abcDEFghi123?c=Candidate%20%2301');
    expect(emailBody(text, 'abc…', '/g/def321')).toBeNull();
    expect(emailBody(text, 'abc…', null)).toBeNull();
  });
});
