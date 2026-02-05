/** @type {import("tailwindcss").Config} */
const config = {
  darkMode: ['class'],
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    container: {
      center: true,
      padding: '1rem',
      screens: {
        '2xl': '1400px',
        '3xl': '1800px',
      },
    },
    extend: {
      colors: {
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover))',
          foreground: 'hsl(var(--popover-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
        sidebar: {
          DEFAULT: 'hsl(var(--sidebar-background))',
          foreground: 'hsl(var(--sidebar-foreground))',
          primary: 'hsl(var(--sidebar-primary))',
          'primary-foreground': 'hsl(var(--sidebar-primary-foreground))',
          accent: 'hsl(var(--sidebar-accent))',
          'accent-foreground': 'hsl(var(--sidebar-accent-foreground))',
          border: 'hsl(var(--sidebar-border))',
          ring: 'hsl(var(--sidebar-ring))',
        },
        brand: {
          purple: '#6E59A5',
          'light-purple': '#9b87f5',
          'soft-purple': '#E5DEFF',
          blue: '#0EA5E9',
        },
        army: {
          olive: '#5D7A2E',
          gold: '#DAA520',
          orange: '#CD853F',
          burgundy: '#6B2737',
          khaki: '#B8A678',
          forest: '#2D4A1F',
          tan: '#A0916B',
          steel: '#5A5A5A',
          copper: '#8B6914',
          'arcade-yellow': '#FFED4E',
          // Dark theme variants - vibrant military colors
          'dark-olive': '#4A6625',
          'dark-forest': '#243B1A',
          'dark-khaki': '#8B7B5A',
          'dark-copper': '#A67A17',
          'dark-steel': '#404040',
          'bright-gold': '#F4C430',
          'neon-green': '#39FF14',
          'tactical-blue': '#4A90E2',
          'combat-red': '#DC2626',
        },
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      keyframes: {
        'accordion-down': {
          from: { height: '0' },
          to: { height: 'var(--radix-accordion-content-height)' },
        },
        'accordion-up': {
          from: { height: 'var(--radix-accordion-content-height)' },
          to: { height: '0' },
        },
        'fade-in': {
          '0%': {
            opacity: '0',
            transform: 'translateY(10px)',
          },
          '100%': {
            opacity: '1',
            transform: 'translateY(0)',
          },
        },
        'fade-in-right': {
          '0%': {
            opacity: '0',
            transform: 'translateX(20px)',
          },
          '100%': {
            opacity: '1',
            transform: 'translateX(0)',
          },
        },
        'army-march': {
          '0%, 100%': { transform: 'translateX(0)' },
          '50%': { transform: 'translateX(10px)' },
        },
        'army-salute': {
          '0%, 100%': { transform: 'rotate(0deg) scale(1)' },
          '50%': { transform: 'rotate(5deg) scale(1.05)' },
        },
        'rank-shine': {
          '0%': { backgroundPosition: '-100% 0' },
          '100%': { backgroundPosition: '100% 0' },
        },
      },
      animation: {
        'accordion-down': 'accordion-down 0.2s ease-out',
        'accordion-up': 'accordion-up 0.2s ease-out',
        'fade-in': 'fade-in 0.6s ease-out forwards',
        'fade-in-delay-1': 'fade-in 0.6s ease-out 0.2s forwards',
        'fade-in-delay-2': 'fade-in 0.6s ease-out 0.4s forwards',
        'fade-in-delay-3': 'fade-in 0.6s ease-out 0.6s forwards',
        'fade-in-right': 'fade-in-right 0.6s ease-out forwards',
        'army-march': 'army-march 2s ease-in-out infinite',
        'army-salute': 'army-salute 3s ease-in-out infinite',
        'rank-shine': 'rank-shine 2s linear infinite',
      },
      backgroundImage: {
        'gradient-hero': 'linear-gradient(to right, #6E59A5, #9b87f5)',
      },
    },
  },
  plugins: [import('tailwindcss-animate')],
};

export default config;
