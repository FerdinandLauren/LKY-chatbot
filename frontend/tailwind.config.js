/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: "#FAF8F4",
          raised: "#FFFFFF",
          sunken: "#F2EEE6",
        },
        ink: {
          DEFAULT: "#16181C",
          soft: "#3D4148",
          muted: "#6B7079",
          faint: "#9AA0A8",
        },
        rule: {
          DEFAULT: "#DED8CC",
          strong: "#C4BCAC",
        },
        accent: {
          DEFAULT: "#8E3B2E",
          soft: "#F3E7E3",
        },
        interpretive: {
          DEFAULT: "#F4F1E8",
          border: "#C9BFA8",
        },
      },
      fontFamily: {
        serif: ["var(--font-serif)", "Georgia", "serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      maxWidth: {
        prose: "68ch",
      },
      keyframes: {
        "fade-rise": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        pulse_soft: {
          "0%, 100%": { opacity: "0.35" },
          "50%": { opacity: "1" },
        },
      },
      animation: {
        "fade-rise": "fade-rise 260ms cubic-bezier(0.22, 1, 0.36, 1) both",
        "pulse-soft": "pulse_soft 1.4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
