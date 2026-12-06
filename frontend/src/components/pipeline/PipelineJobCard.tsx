import React, { useState } from 'react';
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  Square,
} from 'lucide-react';
import {
  cancelPipelineJob,
  fetchJobVerifications,
  fetchPipelineEvents,
  retryPipelineJob,
} from '../../services/api';
import type {
  PipelineEventRecord,
  PipelineJobRecord,
  VerificationResultRecord,
} from '../../types';

interface PipelineJobCardProps {
  job: PipelineJobRecord;
  onUpdated?: () => void;
}

export function PipelineJobCard({ job, onUpdated }: PipelineJobCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [events, setEvents] = useState<PipelineEventRecord[]>([]);
  const [verifications, setVerifications] = useState<VerificationResultRecord[]>([]);
  const [busy, setBusy] = useState(false);

  const isActive = ['Pending', 'Queued', 'Running', 'Verifying', 'Retrying'].includes(
    job.overall_status
  );
  const canRetry =
    ['Failed', 'Cancelled'].includes(job.overall_status) &&
    job.job_type === 'ingestion' &&
    job.retry_count < job.max_retries;

  const toggleExpand = async () => {
    const next = !expanded;
    setExpanded(next);
    if (next) {
      try {
        const [ev, ver] = await Promise.all([
          fetchPipelineEvents(job.job_id),
          fetchJobVerifications(job.job_id),
        ]);
        setEvents(ev);
        setVerifications(ver);
      } catch {
        // Ignore transient fetch errors on expand
      }
    }
  };

  const handleCancel = async () => {
    setBusy(true);
    try {
      await cancelPipelineJob(job.job_id);
      onUpdated?.();
    } finally {
      setBusy(false);
    }
  };

  const handleRetry = async () => {
    setBusy(true);
    try {
      await retryPipelineJob(job.job_id);
      onUpdated?.();
    } finally {
      setBusy(false);
    }
  };

  const statusBadgeClass =
    job.overall_status === 'Verified' || job.overall_status === 'Completed'
      ? 'bg-neutral-900 text-white border-neutral-900'
      : job.overall_status === 'Failed'
      ? 'bg-neutral-200 text-neutral-900 border-neutral-400'
      : 'bg-neutral-100 text-neutral-800 border-neutral-300';

  return (
    <div className="bg-white border border-neutral-200 rounded-lg p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-mono uppercase px-1.5 py-0.5 rounded bg-neutral-100 text-neutral-700 border border-neutral-200">
              {job.job_type}
            </span>
            <h3 className="text-sm font-semibold text-neutral-950 truncate">
              {job.title}
            </h3>
          </div>
          <p className="text-xs text-neutral-500 mt-1">
            Job <span className="font-mono">{job.job_id}</span>
            {job.current_stage ? ` · Current: ${job.current_stage}` : ''}
            {job.retry_count > 0 ? ` · Retries: ${job.retry_count}/${job.max_retries}` : ''}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className={`px-2 py-0.5 text-xs rounded border ${statusBadgeClass}`}>
            {job.overall_status}
          </span>
          {isActive && (
            <button
              type="button"
              disabled={busy}
              onClick={handleCancel}
              className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-neutral-300 bg-white hover:bg-neutral-100"
              title="Cancel cooperatively"
            >
              <Square className="h-3 w-3" />
              Cancel
            </button>
          )}
          {canRetry && (
            <button
              type="button"
              disabled={busy}
              onClick={handleRetry}
              className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-neutral-300 bg-white hover:bg-neutral-100"
              title="Retry failed job"
            >
              <RefreshCw className="h-3 w-3" />
              Retry
            </button>
          )}
          <button
            type="button"
            onClick={toggleExpand}
            className="p-1 text-neutral-600 hover:text-neutral-950 rounded hover:bg-neutral-100"
            aria-label="Toggle stage details"
          >
            {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Truthful weighted progress bar */}
      {job.progress_percent != null && (
        <div>
          <div className="flex justify-between text-[11px] text-neutral-500 mb-1">
            <span>
              Weighted pipeline progress (estimate across heterogeneous stages)
            </span>
            <span className="font-mono">{job.progress_percent.toFixed(0)}%</span>
          </div>
          <div className="w-full h-1.5 bg-neutral-100 rounded-full overflow-hidden">
            <div
              className="h-full bg-neutral-900 transition-all"
              style={{ width: `${Math.min(100, Math.max(0, job.progress_percent))}%` }}
            />
          </div>
        </div>
      )}

      {job.error_message && (
        <div className="p-2.5 rounded border border-neutral-300 bg-neutral-50 text-xs text-neutral-900 flex items-start gap-2">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <span className="font-medium">{job.error_category || 'Error'}:</span>{' '}
            {job.error_message}
          </div>
        </div>
      )}

      {expanded && (
        <div className="pt-3 border-t border-neutral-200 space-y-4">
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-600 mb-2">
              Stages ({job.stages.length})
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {job.stages.map((st) => (
                <div
                  key={st.stage_id}
                  className="p-2.5 rounded border border-neutral-200 bg-neutral-50 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-neutral-900 truncate">
                      {st.stage_order}. {st.stage_name}
                    </span>
                    <span className="px-1.5 py-0.5 text-[10px] rounded border border-neutral-300 bg-white">
                      {st.stage_status}
                    </span>
                  </div>
                  <div className="text-[11px] text-neutral-500 flex justify-between">
                    <span>
                      In: {st.input_count} · Out: {st.output_count}
                    </span>
                    <span className="font-mono">
                      {st.duration_ms != null ? `${st.duration_ms.toFixed(0)} ms` : '—'}
                    </span>
                  </div>
                  {st.error_message && (
                    <p className="text-[11px] text-neutral-800">{st.error_message}</p>
                  )}
                </div>
              ))}
            </div>
          </div>

          {verifications.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-600 mb-2">
                Verification Checks ({verifications.length})
              </h4>
              <div className="space-y-1.5">
                {verifications.map((v) => (
                  <div
                    key={v.verification_id}
                    className="p-2 rounded border border-neutral-200 bg-white text-xs flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-medium text-neutral-900">{v.check_name}</span>
                      <span className="text-neutral-500 ml-2">{v.actual_result}</span>
                    </div>
                    <span className="px-2 py-0.5 text-[10px] uppercase rounded border border-neutral-300 bg-neutral-50 shrink-0">
                      {v.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {events.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-600 mb-2">
                Execution Events ({events.length})
              </h4>
              <div className="max-h-40 overflow-y-auto space-y-1 font-mono text-[11px] bg-neutral-50 p-2.5 rounded border border-neutral-200">
                {events.map((ev) => (
                  <div key={ev.event_id} className="text-neutral-700">
                    <span className="text-neutral-400">#{ev.seq_id}</span>{' '}
                    [{ev.event_type}] {ev.event_message}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
