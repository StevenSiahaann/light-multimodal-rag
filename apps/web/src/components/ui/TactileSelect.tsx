import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, FileText } from 'lucide-react';

export interface TactileSelectOption {
  value: string;
  label: string;
  subtitle?: string;
  badge?: string;
}

interface TactileSelectProps {
  ariaLabel: string;
  value: string;
  options: TactileSelectOption[];
  onChange: (value: string) => void;
  showDocIcon?: boolean;
  className?: string;
  menuWidthClass?: string;
}

export function TactileSelect({
  ariaLabel,
  value,
  options,
  onChange,
  showDocIcon = false,
  className = '',
  menuWidthClass = 'min-w-[260px]',
}: TactileSelectProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const selected = options.find((o) => o.value === value) ?? options[0];

  useEffect(() => {
    if (!open) return;
    function handleOutside(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, [open]);

  return (
    <div ref={rootRef} className={`relative inline-block ${className}`}>
      <button
        type="button"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-sheet)] px-3 py-1.5 text-left text-xs font-semibold text-[var(--ink-primary)] shadow-[0_2px_0_0_#1C1B18] transition-all hover:bg-[var(--surface-well)] active:translate-y-[1px] active:shadow-none"
      >
        <span className="flex min-w-0 items-center gap-2">
          {showDocIcon && <FileText className="h-3.5 w-3.5 shrink-0 text-[var(--accent-text)]" />}
          <span className="truncate">{selected?.label ?? 'Pilih'}</span>
        </span>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-[var(--ink-secondary)] transition-transform duration-150 ${
            open ? 'rotate-180' : ''
          }`}
        />
      </button>

      {open && (
        <div
          role="listbox"
          aria-label={ariaLabel}
          className={`absolute left-0 z-50 mt-2 max-h-72 overflow-y-auto rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-1.5 shadow-[0_4px_0_0_#1C1B18] ${menuWidthClass}`}
        >
          {options.map((opt) => {
            const isSelected = opt.value === value;
            return (
              <button
                key={opt.value}
                type="button"
                role="option"
                aria-selected={isSelected}
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                }}
                className={`flex w-full items-start justify-between gap-2.5 rounded-lg px-2.5 py-2 text-left transition-colors ${
                  isSelected
                    ? 'bg-[var(--accent-tint)] text-[var(--accent-tint-text)]'
                    : 'text-[var(--ink-primary)] hover:bg-[var(--surface-well)]'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-xs font-semibold">{opt.label}</span>
                    {opt.badge && (
                      <span className="shrink-0 rounded bg-[var(--surface-well)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ink-secondary)]">
                        {opt.badge}
                      </span>
                    )}
                  </div>
                  {opt.subtitle && (
                    <div className="mt-0.5 truncate text-[11px] text-[var(--ink-secondary)]">
                      {opt.subtitle}
                    </div>
                  )}
                </div>
                {isSelected && (
                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-text)]" />
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
