import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'MediVault AI — Your Health History. Your AI Assistant. Better Healthcare Decisions.',
  description:
    'Personal digital healthcare management platform with secure medical document vault, OCR analyzer, and consent-gated AI health assistant.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
