import React from 'react';

type Tone = 'emerald' | 'amber' | 'rose' | 'sky' | 'slate' | 'indigo';

const TONE_MAP: Record<Tone, string> = {
  emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  amber: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  rose: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  sky: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  slate: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  indigo: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
};

export const Badge: React.FC<{ label: string; tone?: Tone }> = ({ label, tone = 'slate' }) => (
  <span
    className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE_MAP[tone]}`}
  >
    {label}
  </span>
);

export function statusTone(status: string): Tone {
  switch (status?.toUpperCase()) {
    case 'APPROVED':
    case 'CONFIRMED':
    case 'AVAILABLE':
    case 'SUCCESS':
    case 'PAID':
    case 'VERIFIED':
    case 'RESOLVED':
    case 'COMPLETED':
      return 'emerald';
    case 'CHECKED_IN':
    case 'IN_PROGRESS':
    case 'ACKNOWLEDGED':
      return 'sky';
    case 'PENDING':
    case 'CLEANING':
    case 'MEDIUM':
      return 'amber';
    case 'CANCELLED':
    case 'SUSPENDED':
    case 'MAINTENANCE':
    case 'FAILURE':
    case 'DENIED':
    case 'FAILED':
    case 'HIGH':
    case 'CRITICAL':
    case 'OPEN':
    case 'REJECTED':
      return 'rose';
    default:
      return 'slate';
  }
}
