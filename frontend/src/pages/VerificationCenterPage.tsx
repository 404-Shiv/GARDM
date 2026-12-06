import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { fetchVerificationSummary } from '../services/api';
import type { VerificationSummary } from '../types';

export function VerificationCenterPage() {
  const [summary, setSummary] = useState<VerificationSummary | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchVerificationSummary();
      setSummary(data);
    } catch {
      setError('Failed to load verification checks.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const filteredChecks =
    summary?.recent_checks.filter((c) =>
      statusFilter === 'all' ? true : c.status === statusFilter
    ) || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
            Verification Center
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Measurable integrity checks across PDF extraction, chunking, embeddings, indexes, groundedness, and citations.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3 py-2 text-sm rounded-md border border-neutral-300 bg-white hover:bg-neutral-100"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-3 rounded border border-neutral-400 bg-neutral-100 text-sm text-neutral-900">
          {error}
        </div>
      )}

      {summary && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Total Checks</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {summary.total_checks}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Passed</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {summary.passed}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Failed</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {summary.failed}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Warnings</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {summary.warnings}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Pending</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {summary.pending}
              </p>
            </div>
          </div>

          {Object.keys(summary.by_category).length > 0 && (
            <div className="bg-white border border-neutral-200 rounded-lg p-5">
              <h2 className="text-sm font-semibold text-neutral-950 mb-3">
                Checks by Category
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {Object.entries(summary.by_category).map(([cat, counts]) => (
                  <div
                    key={cat}
                    className="p-3 rounded border border-neutral-200 bg-neutral-50 text-xs"
                  >
                    <p className="font-semibold text-neutral-900">{cat}</p>
                    <p className="text-neutral-600 mt-1">
                      Passed: {counts.passed} · Failed: {counts.failed} · Warnings:{' '}
                      {counts.warning}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            <div className="flex items-center gap-2">
              {['all', 'passed', 'failed', 'warning'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md border capitalize ${
                    statusFilter === st
                      ? 'bg-neutral-900 text-white border-neutral-900'
                      : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-100'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>

            {filteredChecks.length === 0 ? (
              <div className="bg-white border border-neutral-200 rounded-lg p-8 text-center text-sm text-neutral-500">
                No verification checks recorded for this filter.
              </div>
            ) : (
              <div className="bg-white border border-neutral-200 rounded-lg divide-y divide-neutral-100">
                {filteredChecks.map((chk) => (
                  <div key={chk.verification_id} className="p-4 text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-neutral-950">
                          {chk.check_name}
                        </span>
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-neutral-100 border border-neutral-200 text-neutral-600">
                          {chk.category}
                        </span>
                      </div>
                      <span
                        className={`px-2 py-0.5 uppercase rounded border ${
                          chk.status === 'passed'
                            ? 'bg-neutral-900 text-white border-neutral-900'
                            : chk.status === 'failed'
                            ? 'bg-neutral-200 text-neutral-950 border-neutral-400'
                            : 'bg-neutral-100 text-neutral-700 border-neutral-300'
                        }`}
                      >
                        {chk.status}
                      </span>
                    </div>
                    <p className="text-neutral-600">{chk.description}</p>
                    <p className="text-neutral-800 font-mono">
                      Actual: {chk.actual_result} | Expected: {chk.expected_result}
                    </p>
                    {chk.failure_explanation && (
                      <p className="text-neutral-900 bg-neutral-100 p-2 rounded border border-neutral-300">
                        {chk.failure_explanation}
                      </p>
                    )}
                    <p className="text-[11px] text-neutral-400">
                      Job: {chk.job_id} · {new Date(chk.timestamp).toLocaleString()}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
