// Mock original files (ux2-file): a tiny real PDF built in memory, one plain-text CV, one row with no stored file.
// No binary asset: the PDF is written here (Helvetica, one page, the CV lines), a few KB at most.

export interface FileInfo { available: boolean; mime?: string; size?: number; name?: string }

const ascii = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').replace(/[^\x20-\x7e]/g, '?');
const esc = (s: string) => ascii(s).replace(/[\\()]/g, (c) => `\\${c}`);

/** A valid one-page PDF (xref offsets computed) with a title and the given lines. */
export function makePdf(title: string, lines: string[]): Uint8Array {
  const body = [`BT /F1 16 Tf 56 780 Td (${esc(title)}) Tj ET`,
    ...lines.slice(0, 40).map((l, i) => `BT /F1 10 Tf 56 ${750 - i * 16} Td (${esc(l).slice(0, 110)}) Tj ET`)].join('\n');
  const objs = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
    `<< /Length ${body.length} >>\nstream\n${body}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
  ];
  let out = '%PDF-1.4\n';
  const offs: number[] = [];
  objs.forEach((o, i) => { offs.push(out.length); out += `${i + 1} 0 obj\n${o}\nendobj\n`; });
  const xref = out.length;
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offs.map((n) => `${String(n).padStart(10, '0')} 00000 n \n`).join('')}`;
  out += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return new TextEncoder().encode(out);
}

const slug = (s: string) => ascii(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

/** Seed position decides the kind: the last seed has no stored file, the third is a .txt, the rest are PDFs. */
function kindOf(index: number, total: number): 'pdf' | 'text' | 'none' {
  if (index === total - 1) return 'none';
  return index === 2 ? 'text' : 'pdf';
}

export function mockFileInfo(name: string, index: number, total: number, lines: string[]): FileInfo {
  const k = kindOf(index, total);
  if (k === 'none') return { available: false };
  const blob = mockFileBlob(name, index, total, lines);
  return { available: true, mime: blob?.type, size: blob?.size, name: `${slug(name)}-cv.${k === 'pdf' ? 'pdf' : 'txt'}` };
}

export function mockFileBlob(name: string, index: number, total: number, lines: string[]): Blob | null {
  const k = kindOf(index, total);
  if (k === 'none') return null;
  if (k === 'text') return new Blob([[name, ...lines].join('\n')], { type: 'text/plain; charset=utf-8' });
  return new Blob([makePdf(name, lines) as BlobPart], { type: 'application/pdf' });
}
