import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Circle,
  Loader2,
  XCircle,
} from 'lucide-react';

export type PipelineStageStatus = 'idle' | 'active' | 'done' | 'warning' | 'error';

export interface PipelineStage {
  id: string;
  label: string;
  detail?: string;
  status: PipelineStageStatus;
}

interface PipelineOutlineProps {
  title: string;
  subtitle?: string;
  stages: PipelineStage[];
  compact?: boolean;
}

function StageIcon({ status }: { status: PipelineStageStatus }) {
  switch (status) {
    case 'done':
      return <Check className="h-3.5 w-3.5 text-white" />;
    case 'active':
      return <Loader2 className="h-3.5 w-3.5 text-white animate-spin" />;
    case 'warning':
      return <AlertTriangle className="h-3.5 w-3.5 text-neutral-900" />;
    case 'error':
      return <XCircle className="h-3.5 w-3.5 text-neutral-900" />;
    default:
      return <Circle className="h-3 w-3 text-neutral-400" />;
  }
}

export function PipelineOutline({
  title,
  subtitle,
  stages,
  compact = false,
}: PipelineOutlineProps) {
  return (
    <div
      className={`bg-white border border-neutral-200 rounded-lg ${
        compact ? 'p-3' : 'p-5'
      }`}
    >
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <h3
            className={`${
              compact ? 'text-xs' : 'text-sm'
            } font-semibold text-neutral-950 uppercase tracking-wider`}
          >
            {title}
          </h3>
          {subtitle && (
            <p className="text-xs text-neutral-500 mt-0.5">{subtitle}</p>
          )}
        </div>
      </div>

      <div className="flex flex-col md:flex-row md:items-stretch gap-2 overflow-x-auto pb-1">
        {stages.map((stage, idx) => {
          const isFilled = stage.status === 'done' || stage.status === 'active';
          const cardClass =
            stage.status === 'active'
              ? 'border-neutral-900 bg-neutral-50'
              : stage.status === 'done'
              ? 'border-neutral-300 bg-white'
              : stage.status === 'warning' || stage.status === 'error'
              ? 'border-neutral-400 bg-neutral-100'
              : 'border-neutral-200 bg-neutral-50/60';

          const badgeClass = isFilled
            ? 'bg-neutral-900 border-neutral-900'
            : stage.status === 'warning' || stage.status === 'error'
            ? 'bg-neutral-200 border-neutral-400'
            : 'bg-white border-neutral-300';

          return (
            <React.Fragment key={stage.id}>
              <div
                className={`flex-1 min-w-[130px] border rounded-md ${
                  compact ? 'p-2.5' : 'p-3'
                } flex flex-col justify-between transition-colors ${cardClass}`}
              >
                <div className="flex items-center gap-2">
                  <span
                    className={`h-5 w-5 rounded-full border flex items-center justify-center shrink-0 ${badgeClass}`}
                  >
                    <StageIcon status={stage.status} />
                  </span>
                  <span className="text-xs font-medium text-neutral-900 truncate">
                    {idx + 1}. {stage.label}
                  </span>
                </div>
                {stage.detail && (
                  <p className="text-[11px] text-neutral-500 mt-1.5 leading-snug line-clamp-2">
                    {stage.detail}
                  </p>
                )}
              </div>

              {idx < stages.length - 1 && (
                <div className="hidden md:flex items-center justify-center text-neutral-300 shrink-0">
                  <ArrowRight className="h-4 w-4" />
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}
