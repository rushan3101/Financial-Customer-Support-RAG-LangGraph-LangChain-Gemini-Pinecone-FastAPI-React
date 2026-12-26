import { useState } from 'react';
import { ChevronDown, ChevronUp, FileText } from 'lucide-react';
import type { SourceCitation } from '../../types/api';

interface SourceReferencesProps {
  sources: SourceCitation[];
}

export function SourceReferences({ sources }: SourceReferencesProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  const validSources = sources.filter(
    (s) => Boolean(s.source || s.document_title || s.section)
  );
  if (validSources.length === 0) return null;

  return (
    <div className="mt-2.5 border-t border-slate-100 pt-2">
      <button
        type="button"
        onClick={() => setIsExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between gap-2 rounded-lg px-1.5 py-1 text-[11px] font-semibold text-slate-600 transition hover:bg-slate-50 hover:text-navy-900 cursor-pointer"
        aria-expanded={isExpanded}
      >
        <span className="inline-flex items-center gap-1.5">
          <FileText className="h-3.5 w-3.5 text-teal-600" />
          Sources ({validSources.length})
        </span>
        {isExpanded ? (
          <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
        ) : (
          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
        )}
      </button>

      {isExpanded && (
        <ul className="mt-1.5 space-y-1.5">
          {validSources.map((src, idx) => (
            <li
              key={`${src.source}-${src.section_id}-${idx}`}
              className="rounded-lg border border-slate-200/80 bg-slate-50 px-2.5 py-2 text-[11px]"
            >
              <p className="font-semibold text-navy-900">
                {src.document_title || src.source}
              </p>
              {src.section && (
                <p className="mt-0.5 text-slate-600">
                  {src.section_id ? `Section ${src.section_id}: ` : ''}
                  {src.section}
                </p>
              )}
              {src.source && (
                <p className="mt-0.5 font-mono text-[10px] text-slate-500">{src.source}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
