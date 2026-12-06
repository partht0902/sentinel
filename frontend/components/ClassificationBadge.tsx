import React from 'react';

interface ClassificationBadgeProps {
  classification: string | null;
  status: string;
}

export function ClassificationBadge({ classification, status }: ClassificationBadgeProps) {
  let bgColor = 'bg-slate-200';
  let textColor = 'text-slate-800';
  let label = classification || status.replace(/_/g, ' ') || 'Pending';

  if (classification) {
    switch (classification) {
      case 'FLAKY':
        bgColor = 'bg-amber-100';
        textColor = 'text-amber-800';
        break;
      case 'REGRESSION':
        bgColor = 'bg-red-100';
        textColor = 'text-red-800';
        break;
      case 'STALE_TEST':
        bgColor = 'bg-orange-100';
        textColor = 'text-orange-800';
        break;
      case 'ENVIRONMENT':
        bgColor = 'bg-blue-100';
        textColor = 'text-blue-800';
        break;
      case 'UNCERTAIN':
        bgColor = 'bg-purple-100';
        textColor = 'text-purple-800';
        break;
      default:
        break;
    }
  } else {
      if (status === 'pending') {
          label = 'Pending';
      }
  }

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${bgColor} ${textColor}`}>
      {label}
    </span>
  );
}
