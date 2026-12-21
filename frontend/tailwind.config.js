/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          DEFAULT: '#21322a',
          soft: '#516158',
          faint: '#859188',
        },
        paper: '#f6f2e8',
        cream: '#fffcf5',
        forest: {
          50: '#f1f6f1',
          100: '#e1ede3',
          200: '#c5dbc9',
          300: '#9dc0a6',
          400: '#70a07e',
          500: '#4f825f',
          600: '#3b684b',
          700: '#2f533d',
          800: '#294533',
          900: '#21382b',
          950: '#122219',
        },
        sun: {
          50: '#fff9e9',
          100: '#fff0c4',
          200: '#ffe38c',
          300: '#ffd25a',
          400: '#f7bd3a',
          500: '#e29d1d',
          600: '#bb7710',
          700: '#955a0e',
        },
        coral: {
          50: '#fff3ee',
          100: '#fde8df',
          200: '#f9cbbb',
          400: '#ef9478',
          500: '#e27255',
          600: '#c95a3e',
        },
      },
      fontFamily: {
        sans: [
          '"PingFang SC"',
          '"Microsoft YaHei"',
          '"Noto Sans SC"',
          'system-ui',
          '-apple-system',
          'sans-serif',
        ],
        serif: [
          '"Noto Serif SC"',
          '"Source Han Serif SC"',
          '"Songti SC"',
          '"STSong"',
          '"SimSun"',
          'serif',
        ],
      },
      boxShadow: {
        card: '0 18px 50px -32px rgba(33, 56, 43, 0.35)',
        lift: '0 26px 60px -34px rgba(33, 56, 43, 0.5)',
        sun: '0 14px 26px -14px rgba(187, 119, 16, 0.75)',
      },
      keyframes: {
        rise: {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0) rotate(var(--tw-rotate, 0deg))' },
          '50%': { transform: 'translateY(-6px) rotate(var(--tw-rotate, 0deg))' },
        },
      },
      animation: {
        rise: 'rise 0.55s cubic-bezier(0.22, 1, 0.36, 1) both',
        float: 'float 6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
