import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#0F2744', dark: '#0B192C', light: '#17375E' },
        medical: { teal: '#0D9488', soft: '#CCFBF1', blue: '#3B82F6' },
      },
    },
  },
  plugins: [],
};
export default config;
