'use client';

import Link from 'next/link';
import { useState } from 'react';
import {
  Activity,
  Bot,
  FileText,
  Lock,
  Moon,
  Pill,
  Share2,
  ShieldCheck,
  Sun,
} from 'lucide-react';

export default function LandingPage() {
  const [dark, setDark] = useState(false);

  const toggleDark = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle('dark', next);
  };

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
          <div className="flex items-center gap-2.5 font-bold text-navy dark:text-white">
            <span className="grid h-8 w-8 place-items-center rounded-lg border-2 border-medical-teal bg-navy text-white">
              M
            </span>
            MediVault AI
          </div>
          <nav className="hidden gap-6 text-sm text-slate-600 dark:text-slate-300 md:flex">
            <a href="#how-it-works">How It Works</a>
            <a href="#features">Features</a>
            <a href="#security">Privacy & Security</a>
          </nav>
          <div className="flex items-center gap-2">
            <button
              onClick={toggleDark}
              aria-label="Toggle dark mode"
              className="rounded-lg border border-slate-200 p-2 dark:border-slate-700"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link
              href="/dashboard"
              className="rounded-lg bg-navy px-4 py-2 text-sm font-semibold text-white hover:bg-navy-light"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-16">
        <section className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-medical-teal dark:bg-teal-950">
              <ShieldCheck className="h-3.5 w-3.5" /> Personal Healthcare Management
            </span>
            <h1 className="mt-4 text-4xl font-extrabold tracking-tight text-navy dark:text-white sm:text-5xl">
              Your Entire Medical History. One Intelligent Platform.
            </h1>
            <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
              Secure your medical records, understand your health reports and get personalized health insights with AI-powered assistance.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/dashboard"
                className="rounded-xl bg-navy px-6 py-3 text-sm font-semibold text-white hover:bg-navy-light"
              >
                Get Started
              </Link>
              <a
                href="#features"
                className="rounded-xl border border-slate-300 px-6 py-3 text-sm font-semibold text-slate-800 dark:border-slate-700 dark:text-slate-100"
              >
                Explore Features
              </a>
            </div>
            <p className="mt-4 text-xs text-slate-500">
              Health-information and decision-support platform only. Never a substitute for qualified medical diagnosis or emergency care.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-navy dark:text-white">MediVault AI Command Center</span>
              <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-semibold text-medical-teal dark:bg-teal-950">
                Consent-Gated RAG
              </span>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
                <p className="text-xs text-slate-500">Vault Documents</p>
                <p className="mt-1 text-2xl font-bold">Private</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
                <p className="text-xs text-slate-500">Emergency Protocol</p>
                <p className="mt-1 text-2xl font-bold text-medical-teal">Active</p>
              </div>
            </div>
          </div>
        </section>

        <section id="features" className="mt-20 grid gap-5 md:grid-cols-3">
          {[
            { icon: FileText, title: 'Medical Document Vault', desc: 'Private PDF & image storage with signed URLs and OCR.' },
            { icon: Bot, title: 'AI Health Assistant', desc: 'Consent-gated RAG guidance with inspectable record citations.' },
            { icon: Pill, title: 'Medicine Management', desc: 'Track user-recorded prescriptions and missed reminders.' },
            { icon: Activity, title: 'Health Analytics', desc: 'Trend charts for BP, glucose, weight, and heart rate.' },
            { icon: Share2, title: 'Doctor Sharing', desc: 'Expiring, revocable access-code links for selected files.' },
            { icon: Lock, title: 'DPDP Privacy Controls', desc: 'Explicit consent toggles, data export, and account deletion.' },
          ].map(({ icon: Icon, title, desc }) => (
            <div key={title} className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <Icon className="h-6 w-6 text-medical-teal" />
              <h3 className="mt-3 font-semibold text-navy dark:text-white">{title}</h3>
              <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">{desc}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
