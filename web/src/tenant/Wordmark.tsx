// Brand wordmarks per tenant theme. Core asks for a wordmark by the id in config; unknown ids fall back to text.
export function Wordmark({ id, name }: { id?: string; name: string }) {
  if (id === 'silico') {
    return <span style={{ fontWeight: 700, letterSpacing: '0.12em' }} aria-label={name}>SILICO <span style={{ fontWeight: 500, opacity: 0.7 }}>TALENT</span></span>;
  }
  return <span aria-label={name}>{name}</span>;
}
