/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        brand: '#2f6fed',
        ink: '#1b1f27',
        canvas: '#f7f8fa',
        muted: '#5f6b7a',
        border: '#e3e7ed'
      },
      boxShadow: { card: '0 8px 30px rgba(24, 39, 75, .07)' },
      borderRadius: { card: '16px' }
    }
  },
  plugins: []
};
