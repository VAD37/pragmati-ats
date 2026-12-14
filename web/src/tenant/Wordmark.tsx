// Brand wordmark. Config sends "FIRST|SECOND" for a two-tone mark; anything else renders the product name.
export function Wordmark({ id, name }: { id?: string; name: string }) {
  const [a, b] = id?.includes('|') ? id.split('|') : [];
  if (a && b) {
    return <span style={{ fontWeight: 700, letterSpacing: '0.12em' }} aria-label={name}>{a} <span style={{ fontWeight: 500, opacity: 0.7 }}>{b}</span></span>;
  }
  return <span aria-label={name}>{name}</span>;
}
