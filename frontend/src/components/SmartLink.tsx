import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

/** Pages on this site open in place; other sites open in a new tab. */
export function SmartLink({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  if (to.startsWith('/')) return <Link to={to} className={className}>{children}</Link>;
  return <a href={to} className={className} target="_blank" rel="noopener noreferrer">{children}</a>;
}
