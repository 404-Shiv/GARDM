import React, { useEffect, useState } from 'react';
import { Play } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  fetchEvaluationDatasets,
  fetchEvaluationHistory,
  fetchLatestEvaluation,
  runEvaluation,
} from '../services/api';
import type { EvaluationRun } from '../types';

export function EvaluationPage() {
  const [datasets, setDatasets] = useState<string[]>([]);
  const [selectedDataset, setSelectedDataset] = useState('default_dataset.json');
  const [useLlm, setUseLlm] = useState(true);
  const [latest, setLatest] = useState<EvaluationRun | null>(null);
  const [history, setHistory] = useState<EvaluationRun[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [ds, lat, hist] = await Promise.all([
        fetchEvaluationDatasets(),
        fetchLatestEvaluation(),
        fetchEvaluationHistory(),
      ]);
      setDatasets(ds);
      if (ds.length > 0 && !ds.includes(selectedDataset)) {
        setSelectedDataset(ds[0]);
      }
      setLatest(lat.latest);
      setHistory(hist);
    } catch {
      setError('Failed to load evaluation data.');
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await runEvaluation({
        dataset_name: selectedDataset,
        top_k: 5,
        use_llm: useLlm,
      });
      setLatest(res);
      await loadData();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Evaluation run failed.';
      setError(detail);
    } finally {
      setRunning(false);
    }
  };

  const chartData = latest
    ? Object.entries(latest.metrics).map(([name, val]) => ({
        metric: name.replace(/_/g, ' '),
        score: Math.round(val * 100),
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
            RAG Evaluation
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Measure retrieval quality, answer correctness, and citation accuracy against verified datasets.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={selectedDataset}
            onChange={(e) => setSelectedDataset(e.target.value)}
            className="px-3 py-2 text-sm border border-neutral-300 rounded-md bg-white"
          >
            {datasets.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-1.5 text-xs text-neutral-700">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="accent-neutral-900"
            />
            Include LLM generation
          </label>

          <button
            type="button"
            disabled={running || datasets.length === 0}
            onClick={handleRun}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {running ? 'Running...' : 'Run Evaluation'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded border border-neutral-400 bg-neutral-100 text-sm text-neutral-900">
          {error}
        </div>
      )}

      {!latest ? (
        <div className="bg-white border border-neutral-200 rounded-lg p-10 text-center">
          <p className="text-sm font-medium text-neutral-900">
            No evaluation runs recorded yet
          </p>
          <p className="text-xs text-neutral-500 mt-1">
            Upload your documents, select a verified dataset in evaluation/datasets/, and click Run Evaluation.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Overall Score</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {latest.overall_score.toFixed(1)}%
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Questions</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {latest.total_questions}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Correct</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {latest.correct_answers}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Retrieval Failures</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {latest.retrieval_failures}
              </p>
            </div>
            <div className="bg-white border border-neutral-200 rounded-lg p-4">
              <p className="text-xs text-neutral-500 uppercase">Citation Failures</p>
              <p className="text-2xl font-semibold text-neutral-950 mt-1">
                {latest.citation_failures}
              </p>
            </div>
          </div>

          <div className="bg-white border border-neutral-200 rounded-lg p-5">
            <h2 className="text-sm font-semibold text-neutral-950 mb-4">
              Metric Breakdown (%) — {latest.test_dataset}
            </h2>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                  <XAxis dataKey="metric" tick={{ fontSize: 11, fill: '#525252' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#525252' }} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#171717" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {history.length > 0 && (
            <div className="bg-white border border-neutral-200 rounded-lg p-5">
              <h2 className="text-sm font-semibold text-neutral-950 mb-3">
                Historical Runs
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-neutral-200 text-neutral-500 uppercase">
                    <tr>
                      <th className="py-2 pr-4">Run ID</th>
                      <th className="py-2 pr-4">Dataset</th>
                      <th className="py-2 pr-4">Score</th>
                      <th className="py-2 pr-4">Hit@K</th>
                      <th className="py-2 pr-4">MRR</th>
                      <th className="py-2">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-100">
                    {history.map((h) => (
                      <tr key={h.run_id}>
                        <td className="py-2 pr-4 font-mono">{h.run_id}</td>
                        <td className="py-2 pr-4">{h.test_dataset}</td>
                        <td className="py-2 pr-4 font-semibold">{h.overall_score.toFixed(1)}%</td>
                        <td className="py-2 pr-4">
                          {((h.metrics.hit_rate_at_k || 0) * 100).toFixed(0)}%
                        </td>
                        <td className="py-2 pr-4">{(h.metrics.mrr || 0).toFixed(2)}</td>
                        <td className="py-2 text-neutral-500">
                          {new Date(h.timestamp).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
