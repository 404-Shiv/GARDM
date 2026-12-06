import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Eye,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  deleteDocument,
  fetchDocumentPages,
  fetchDocuments,
  reindexDocument,
  uploadDocuments,
} from '../services/api';
import {
  PipelineOutline,
  type PipelineStage,
} from '../components/pipeline/PipelineOutline';
import type { DocumentItem, DocumentPagesResponse } from '../types';

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
}

const STATUSES = ['All', 'Uploaded', 'Extracting', 'Chunking', 'Embedding', 'Indexed', 'Failed'];

export function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragActive, setDragActive] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedPages, setSelectedPages] = useState<DocumentPagesResponse | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadDocs = async () => {
    try {
      setLoading(true);
      const data = await fetchDocuments(
        statusFilter === 'All' ? undefined : statusFilter,
        search.trim() || undefined
      );
      setDocuments(data);
    } catch {
      setError('Failed to load documents from backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs();
  }, [statusFilter]);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    setUploading(true);
    setUploadProgress(0);
    setError(null);
    setMessage(null);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await uploadDocuments(files, setUploadProgress, controller.signal);
      const parts: string[] = [];
      if (res.documents?.length) {
        parts.push(`${res.documents.length} document(s) indexed.`);
      }
      if (res.skipped_duplicates?.length) {
        parts.push(`${res.skipped_duplicates.length} duplicate(s) skipped.`);
      }
      if (res.errors?.length) {
        setError(res.errors.map((e: { filename: string; error: string }) => `${e.filename}: ${e.error}`).join(' '));
      }
      if (parts.length) setMessage(parts.join(' '));
      await loadDocs();
    } catch (err: unknown) {
      if ((err as { name?: string })?.name === 'CanceledError') {
        setMessage('Upload canceled.');
      } else {
        const detail =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          'Upload failed.';
        setError(detail);
      }
    } finally {
      setUploading(false);
      abortRef.current = null;
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDelete = async (docId: string) => {
    setError(null);
    try {
      await deleteDocument(docId);
      setDocuments((prev) => prev.filter((d) => d.document_id !== docId));
    } catch {
      setError('Failed to delete document.');
    }
  };

  const handleReindex = async (docId: string) => {
    setError(null);
    try {
      await reindexDocument(docId);
      await loadDocs();
    } catch {
      setError('Failed to re-index document.');
    }
  };

  const handleViewPages = async (docId: string) => {
    setError(null);
    try {
      const pages = await fetchDocumentPages(docId);
      setSelectedPages(pages);
    } catch {
      setError('Extracted pages are not available for this document.');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
          Documents
        </h1>
        <p className="text-sm text-neutral-500 mt-1">
          Upload PDF documents for page-preserving extraction, chunking, and local indexing.
        </p>
      </div>

      {/* Upload Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          handleFiles(e.dataTransfer.files);
        }}
        className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors bg-white ${
          dragActive ? 'border-neutral-900 bg-neutral-100' : 'border-neutral-300'
        }`}
      >
        <Upload className="h-8 w-8 text-neutral-400 mx-auto" />
        <p className="mt-3 text-sm font-medium text-neutral-900">
          Drag and drop PDF files here, or browse from disk
        </p>
        <p className="mt-1 text-xs text-neutral-500">
          PDF files only · Local storage and processing
        </p>
        <div className="mt-4 flex items-center justify-center gap-3">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            multiple
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
            className="px-4 py-2 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800 disabled:opacity-50"
          >
            {uploading ? `Uploading & Indexing (${uploadProgress}%)` : 'Select PDF Files'}
          </button>
          {uploading && (
            <button
              type="button"
              onClick={() => abortRef.current?.abort()}
              className="px-3 py-2 text-sm rounded-md border border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100"
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {message && (
        <div className="p-3 rounded-md border border-neutral-300 bg-white text-sm text-neutral-800">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-md border border-neutral-400 bg-neutral-100 text-sm text-neutral-900 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Ingestion Automation Pipeline Outline */}
      {(() => {
        const indexedCount = documents.filter((d) => d.processing_status === 'Indexed').length;
        const stages: PipelineStage[] = [
          {
            id: 'uploaded',
            label: 'Upload & Validate',
            detail: 'PDF header & SHA-256',
            status: uploading ? 'active' : documents.length > 0 ? 'done' : 'idle',
          },
          {
            id: 'extracting',
            label: 'Extract Pages',
            detail: 'PyMuPDF page-level text',
            status: uploading ? 'active' : indexedCount > 0 ? 'done' : 'idle',
          },
          {
            id: 'chunking',
            label: 'Chunk Text',
            detail: '500 tokens / 100 overlap',
            status: uploading ? 'idle' : indexedCount > 0 ? 'done' : 'idle',
          },
          {
            id: 'embedding',
            label: 'BGE Embeddings',
            detail: '384-d CPU vectors',
            status: uploading ? 'idle' : indexedCount > 0 ? 'done' : 'idle',
          },
          {
            id: 'indexed',
            label: 'Indexed',
            detail: `${indexedCount} doc(s) ready`,
            status: indexedCount > 0 ? 'done' : 'idle',
          },
        ];
        return (
          <PipelineOutline
            title="Ingestion Automation Pipeline"
            subtitle="Each uploaded PDF passes through validation, page-preserving extraction, chunking, and local indexing"
            stages={stages}
            compact
          />
        );
      })()}

      {/* Search & Filter */}
      <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="h-4 w-4 text-neutral-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadDocs()}
            placeholder="Search documents by name..."
            className="w-full pl-9 pr-3 py-2 text-sm bg-white border border-neutral-300 rounded-md focus:outline-none focus:border-neutral-900"
          />
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {STATUSES.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md border ${
                statusFilter === s
                  ? 'bg-neutral-900 text-white border-neutral-900'
                  : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-100'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      {/* Document Table */}
      <div className="bg-white border border-neutral-200 rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-6 text-sm text-neutral-500">Loading documents...</div>
        ) : documents.length === 0 ? (
          <div className="p-8 text-center text-sm text-neutral-500">
            No documents found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-neutral-50 border-b border-neutral-200 text-xs uppercase text-neutral-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Document</th>
                  <th className="px-4 py-3 font-medium">Size</th>
                  <th className="px-4 py-3 font-medium">Pages</th>
                  <th className="px-4 py-3 font-medium">Chunks</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {documents.map((doc) => (
                  <tr key={doc.document_id} className="hover:bg-neutral-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <FileText className="h-4 w-4 text-neutral-400 shrink-0" />
                        <div>
                          <p className="font-medium text-neutral-900">
                            {doc.original_filename}
                          </p>
                          {doc.error_message && (
                            <p className="text-xs text-neutral-600 mt-0.5">
                              {doc.error_message}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-neutral-600">
                      {formatBytes(doc.file_size)}
                    </td>
                    <td className="px-4 py-3 text-neutral-600">{doc.page_count}</td>
                    <td className="px-4 py-3 text-neutral-600">{doc.chunk_count}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block px-2 py-0.5 text-xs rounded border ${
                          doc.processing_status === 'Indexed'
                            ? 'bg-neutral-900 text-white border-neutral-900'
                            : doc.processing_status === 'Failed'
                            ? 'bg-neutral-200 text-neutral-900 border-neutral-400'
                            : 'bg-neutral-100 text-neutral-700 border-neutral-300'
                        }`}
                      >
                        {doc.processing_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleViewPages(doc.document_id)}
                          title="Inspect extracted pages"
                          className="p-1.5 text-neutral-600 hover:text-neutral-950 rounded hover:bg-neutral-100"
                        >
                          <Eye className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReindex(doc.document_id)}
                          title="Re-index document"
                          className="p-1.5 text-neutral-600 hover:text-neutral-950 rounded hover:bg-neutral-100"
                        >
                          <RefreshCw className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(doc.document_id)}
                          title="Delete document"
                          className="p-1.5 text-neutral-600 hover:text-neutral-950 rounded hover:bg-neutral-100"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Extracted Pages Inspector Modal */}
      {selectedPages && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white border border-neutral-200 rounded-lg max-w-3xl w-full max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-neutral-200">
              <div>
                <h3 className="font-semibold text-neutral-950">
                  {selectedPages.document_name}
                </h3>
                <p className="text-xs text-neutral-500">
                  {selectedPages.total_pages} extracted pages
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedPages(null)}
                className="p-1 text-neutral-500 hover:text-neutral-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-4">
              {selectedPages.pages.map((p) => (
                <div
                  key={p.page_number}
                  className="border border-neutral-200 rounded-md p-4 bg-neutral-50"
                >
                  <div className="flex items-center justify-between text-xs font-medium text-neutral-600 mb-2">
                    <span>Page {p.page_number}</span>
                    {p.image_only && <span>Image-only (OCR not available)</span>}
                  </div>
                  <p className="text-sm text-neutral-800 whitespace-pre-wrap leading-relaxed">
                    {p.content || '(Empty page)'}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
