// Giao diện theo vai trò (docs/ui-ux/01_DESIGN_SYSTEM.md §2.0): xanh ngọc làm màu
// hành động, xám đá làm nền chữ. `blue`/`brand` cùng trỏ MỘT thang, `slate`/`gray`
// cùng trỏ MỘT thang ⇒ màn cũ đang viết `bg-blue-600` hay `text-gray-500` tự đổi
// tông theo bộ nhận diện mới mà không phải sửa từng màn.
const TEAL = {
  50:  '#e6faf7',
  100: '#c9f2ec',
  200: '#9be5da',
  300: '#67d8c8',
  400: '#34d9c3',
  500: '#12998a',
  600: '#0b7468',
  700: '#095c53',
  800: '#084a43',
  900: '#073c37',
  950: '#042724',
}
const STONE = {
  50:  '#f7f9fa',
  100: '#eef2f4',
  200: '#e6ebee',
  300: '#c3ced4',
  400: '#7d8a94',
  500: '#55626d',
  600: '#4a5661',
  700: '#333e48',
  800: '#232c34',
  900: '#1e262d',
  950: '#12171b',
}

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{vue,js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Be Vietnam Pro"', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        display: ['"Be Vietnam Pro"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        xs:   ['0.8125rem',  { lineHeight: '1.25rem' }],
        sm:   ['0.9375rem',  { lineHeight: '1.5rem' }],
        base: ['1.0625rem',  { lineHeight: '1.625rem' }],
        lg:   ['1.1875rem',  { lineHeight: '1.75rem' }],
        xl:   ['1.3125rem',  { lineHeight: '1.875rem' }],
        '2xl':['1.5rem',     { lineHeight: '2rem' }],
        '3xl':['1.875rem',   { lineHeight: '2.25rem' }],
      },
      colors: {
        brand: TEAL,
        blue: TEAL,
        slate: STONE,
        gray: STONE,
        ink: {
          900: '#0d1117',
          800: '#161b22',
          700: '#21262d',
          600: '#30363d',
          500: '#484f58',
          400: '#6e7681',
          300: '#8b949e',
          200: '#b1bac4',
          100: '#c9d1d9',
          50:  '#f0f6fc',
        },

        // ── Token màu NGỮ NGHĨA (AC-UX-032 · docs/ui-ux/01_DESIGN_SYSTEM.md §2.1) ──
        // Bậc 500 = màu nền tảng, khoá bằng đúng --color-* trong main.css. Bậc 50 = nền nhạt (badge/alert),
        // bậc 700 = chữ đậm trên nền nhạt.
        // Mỗi token PHẢI có --ac-color-<họ>-<bậc> đối ứng trong main.css :root —
        // guard 2 chiều: src/guards/designTokens.guard.test.ts.
        // ⚠️ Bẫy deep-merge: khai `neutral` KHÔNG thay bảng neutral mặc định của
        // Tailwind (xám ấm) mà TRỘN vào ⇒ trong components/ui/*.vue chỉ được dùng
        // đúng 3 bậc khai ở đây (khoá bởi INV-UI-4).
        success: { 50: '#e8f5ee', 500: '#1e7a4c', 700: '#17613c' },
        warning: { 50: '#fff4e0', 500: '#9a5b00', 700: '#7a4800' },
        danger:  { 50: '#fdecea', 500: '#b42318', 700: '#8f1c13' },
        info:    { 50: '#e6faf7', 500: '#0b7468', 700: '#095c53' },
        neutral: { 50: '#f3f6f7', 500: '#55626d', 700: '#333e48' },
      },

      // Một bán kính cho thẻ, nút và ô nhập; `2xl` chỉ còn cho hộp thoại lớn.
      borderRadius: {
        card: '8px',    // --radius-card
        btn:  '8px',    // --radius-btn
        xl:   '8px',
        '2xl': '12px',
      },
      animation: {
        'fade-in':      'fadeIn 0.25s ease-out both',
        'slide-up':     'slideUp 0.3s ease-out both',
        'slide-in':     'slideIn 0.25s ease-out both',
        'scale-in':     'scaleIn 0.2s ease-out both',
        'shimmer':      'shimmer 1.6s linear infinite',
        'pulse-subtle': 'pulseSubtle 2.5s ease-in-out infinite',
        'bar-fill':     'barFill 0.7s cubic-bezier(.4,0,.2,1) both',
        'spin-slow':    'spin 2s linear infinite',
      },
      keyframes: {
        fadeIn:  { from: { opacity: '0' }, to: { opacity: '1' } },
        slideUp: {
          from: { opacity: '0', transform: 'translateY(10px)' },
          to:   { opacity: '1', transform: 'translateY(0)' },
        },
        slideIn: {
          from: { opacity: '0', transform: 'translateX(-8px)' },
          to:   { opacity: '1', transform: 'translateX(0)' },
        },
        scaleIn: {
          from: { opacity: '0', transform: 'scale(0.96)' },
          to:   { opacity: '1', transform: 'scale(1)' },
        },
        shimmer: {
          '0%':   { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
        pulseSubtle: {
          '0%, 100%': { opacity: '1' },
          '50%':      { opacity: '0.6' },
        },
        barFill: {
          from: { transform: 'scaleX(0)', transformOrigin: 'left' },
          to:   { transform: 'scaleX(1)', transformOrigin: 'left' },
        },
      },
      // Bề mặt phân tách bằng viền 1px, không bằng bóng. Chỉ lớp nổi (dropdown) còn bóng.
      boxShadow: {
        'sm':         '0 0 #0000',
        'card':       '0 0 #0000',
        'card-hover': '0 0 0 1px #7d8a94',
        'sidebar':    '1px 0 0 0 rgba(255,255,255,.05)',
        'topbar':     '0 1px 0 0 #e6ebee',
        'focus':      '0 0 0 3px rgba(11,116,104,.35)',
        'dropdown':   '0 8px 24px -4px rgba(0,0,0,.14), 0 0 0 1px rgba(0,0,0,.06)',
      },
    },
  },
  plugins: [
    require('@tailwindcss/forms'),
  ],
}
