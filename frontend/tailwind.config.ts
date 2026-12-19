import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#07111F", 900: "#0B1B33", 800: "#12284A", 700: "#1B3A66" },
        brand: { 50: "#ECFEFF", 100: "#CFFAFE", 500: "#0EA5B7", 600: "#0891A2", 700: "#0E7482" },
      },
      fontFamily: { sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "Roboto", "sans-serif"] },
    },
  },
  plugins: [],
} satisfies Config;
