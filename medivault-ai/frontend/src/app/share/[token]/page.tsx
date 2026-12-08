'use client';

import { useState } from 'react';
import { useParams } from 'next/navigation';
import { apiRequest } from '@/lib/api';

interface SharedDoc {
  id: string;
  title: string;
  category: string;
  signed_download_url: string;
  notes?: string;
}

export default function DoctorShareViewerPage() {
  const params = useParams<{ token: string }>();
  const [code, setCode] = useState('');
  const [docs, setDocs] = useState<SharedDoc[]>([]);
  const [recipient, setRecipient] = useState('');
  const [error, setError] = useState('');

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      const res = await apiRequest<{ recipient_label: string; documents: SharedDoc[] }>(
        `/api/shares/public/${params.token}/verify`,
        { method: 'POST', body: JSON.stringify({ access_code: code }) }
      );
      setRecipient(res.recipient_label);
      setDocs(res.documents);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Unable to unlock shared records.');
    }
  }

  return (
    <div className="mx-auto max-w-2xl p-8">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h1 className="text-xl font-bold text-navy dark:text-white">MediVault AI — Shared Doctor Records</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Enter the 6-digit patient access code to view only the explicitly shared medical documents.
        </p>
        <form onSubmit={handleVerify} className="mt-4 flex gap-2">
          <input
            className="flex-1 rounded-lg border p-2.5 dark:border-slate-700 dark:bg-slate-800"
            placeholder="6-digit access code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <button type="submit" className="rounded-lg bg-navy px-4 font-semibold text-white">
            Unlock
          </button>
        </form>
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        {recipient && (
          <div className="mt-6 space-y-3">
            <h2 className="font-semibold">Shared for: {recipient}</h2>
            {docs.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded-xl border p-4 dark:border-slate-700">
                <div>
                  <p className="font-semibold">{d.title}</p>
                  <p className="text-xs text-slate-500">{d.category}</p>
                </div>
                <a
                  href={d.signed_download_url}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded-lg bg-medical-teal px-3 py-1.5 text-xs font-semibold text-white"
                >
                  Download
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
