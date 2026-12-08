'use client';

import { useEffect, useState } from 'react';
import { apiRequest } from '@/lib/api';
import type { AssistantChatResponse, MedicalDocument } from '@/types/medivault';
import { AlertTriangle, Bot, FileText, LogOut, ShieldCheck, Upload } from 'lucide-react';

export default function DashboardPage() {
  const [token, setToken] = useState<string>('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [isRegister, setIsRegister] = useState(false);
  const [docs, setDocs] = useState<MedicalDocument[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatReply, setChatReply] = useState<AssistantChatResponse | null>(null);
  const [statusMsg, setStatusMsg] = useState('');

  useEffect(() => {
    const saved = localStorage.getItem('mv_token') || '';
    if (saved) {
      setToken(saved);
      apiRequest<{ documents: MedicalDocument[] }>('/api/vault/documents')
        .then((d) => setDocs(d.documents))
        .catch(() => {});
    }
  }, []);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    try {
      const endpoint = isRegister ? '/api/auth/register' : '/api/auth/login';
      const body = isRegister
        ? { email, password, full_name: fullName, consent_ai_history_access: true }
        : { email, password };
      const res = await apiRequest<{ access_token: string }>(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      localStorage.setItem('mv_token', res.access_token);
      setToken(res.access_token);
      const vault = await apiRequest<{ documents: MedicalDocument[] }>('/api/vault/documents');
      setDocs(vault.documents);
      setStatusMsg('Authenticated successfully.');
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : 'Authentication failed.');
    }
  }

  async function handleAskAI(e: React.FormEvent) {
    e.preventDefault();
    if (!chatInput.trim()) return;
    const res = await apiRequest<AssistantChatResponse>('/api/assistant/chat', {
      method: 'POST',
      body: JSON.stringify({ message: chatInput, authorize_history_access: true }),
    });
    setChatReply(res);
    setChatInput('');
  }

  function handleLogout() {
    apiRequest('/api/auth/logout', { method: 'POST' }).catch(() => {});
    localStorage.removeItem('mv_token');
    setToken('');
  }

  if (!token) {
    return (
      <div className="grid min-h-screen place-items-center p-4">
        <form onSubmit={handleAuth} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h1 className="text-xl font-bold text-navy dark:text-white">
            {isRegister ? 'Create MediVault AI Account' : 'Sign In to MediVault AI'}
          </h1>
          {statusMsg && <p className="mt-2 text-sm text-medical-teal">{statusMsg}</p>}
          {isRegister && (
            <input
              className="mt-4 w-full rounded-lg border p-2.5 dark:border-slate-700 dark:bg-slate-800"
              placeholder="Full Name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
            />
          )}
          <input
            className="mt-3 w-full rounded-lg border p-2.5 dark:border-slate-700 dark:bg-slate-800"
            type="email"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <input
            className="mt-3 w-full rounded-lg border p-2.5 dark:border-slate-700 dark:bg-slate-800"
            type="password"
            placeholder="Password (min 8 chars)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <button type="submit" className="mt-4 w-full rounded-lg bg-navy py-2.5 font-semibold text-white">
            {isRegister ? 'Register' : 'Sign In'}
          </button>
          <button
            type="button"
            onClick={() => setIsRegister(!isRegister)}
            className="mt-3 w-full text-center text-sm text-medical-teal"
          >
            {isRegister ? 'Already have an account? Sign In' : 'Need an account? Register'}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="flex items-center justify-between border-b border-slate-200 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-2 font-bold text-navy dark:text-white">
          <ShieldCheck className="h-6 w-6 text-medical-teal" /> MediVault AI Workspace
        </div>
        <button onClick={handleLogout} className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm">
          <LogOut className="h-4 w-4" /> Sign Out
        </button>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="flex items-center gap-2 font-semibold">
            <FileText className="h-5 w-5 text-medical-teal" /> Medical Document Vault ({docs.length})
          </h2>
          <p className="mt-1 text-xs text-slate-500">All files are stored privately with signed access links.</p>
          <ul className="mt-4 space-y-2 text-sm">
            {docs.map((d) => (
              <li key={d.id} className="flex items-center justify-between rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
                <span>{d.title} ({d.category})</span>
                <span className="text-xs text-medical-teal">{d.processing_status}</span>
              </li>
            ))}
            {docs.length === 0 && (
              <li className="flex items-center gap-2 text-slate-500">
                <Upload className="h-4 w-4" /> Upload documents via the FastAPI-hosted workspace or Vault API.
              </li>
            )}
          </ul>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="flex items-center gap-2 font-semibold">
            <Bot className="h-5 w-5 text-medical-teal" /> MediVault AI Health Assistant
          </h2>
          {chatReply?.emergency_flagged && (
            <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-500 bg-red-50 p-3 text-sm text-red-700">
              <AlertTriangle className="h-5 w-5 shrink-0" />
              <span>{chatReply.structured_response.recommended_care_level}</span>
            </div>
          )}
          <form onSubmit={handleAskAI} className="mt-4 flex gap-2">
            <input
              className="flex-1 rounded-lg border p-2.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="Describe your symptoms..."
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
            />
            <button type="submit" className="rounded-lg bg-medical-teal px-4 text-sm font-semibold text-white">
              Ask
            </button>
          </form>
          {chatReply && (
            <div className="mt-4 whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm dark:bg-slate-800">
              {chatReply.reply}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
