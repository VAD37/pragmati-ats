import type { ComponentType } from 'react';

export interface WordmarkProps { id?: string; name: string }
export interface TenantModule { Wordmark: ComponentType<WordmarkProps> }

const Plain = ({ name }: WordmarkProps) => <span aria-label={name}>{name}</span>;
let slot: TenantModule = { Wordmark: Plain };

/** The composition root (main.tsx) registers the tenant layer here. Core never imports web/src/tenant. */
export const registerTenant = (m: TenantModule) => { slot = m; };
export const Wordmark = (p: WordmarkProps) => <slot.Wordmark {...p} />;
