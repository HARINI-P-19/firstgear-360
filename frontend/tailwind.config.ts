import type { Config } from "tailwindcss";

// FIRSTGEAR 360 design tokens: deep navy primary, royal blue secondary, white / light-grey surfaces,
// green success, amber warning, red critical. Status colours use Tailwind's emerald / amber / rose scales.
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#060E1C", 900: "#0A1A33", 800: "#11264A", 700: "#1A3563", 600: "#25477F", 100: "#E6ECF5", 50: "#F3F6FB" },
        brand: { 50: "#EEF3FF", 100: "#DCE6FF", 200: "#B9CCFF", 300: "#8DABFB", 400: "#5F86F2", 500: "#3B66E3", 600: "#2A52CC", 700: "#2142A6", 800: "#1D3884" },
        surface: { DEFAULT: "#FFFFFF", muted: "#F5F7FA", sunken: "#EEF1F5" },
      },
      fontFamily: { sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "Roboto", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(10, 26, 51, 0.06), 0 1px 3px rgba(10, 26, 51, 0.04)", pop: "0 10px 30px -10px rgba(10, 26, 51, 0.25)" },
      keyframes: { shimmer: { "100%": { transform: "translateX(100%)" } }, "toast-in": { from: { opacity: "0", transform: "translateY(8px)" }, to: { opacity: "1", transform: "none" } } },
      animation: { "toast-in": "toast-in 160ms ease-out" },
    },
  },
  plugins: [],
} satisfies Config;
