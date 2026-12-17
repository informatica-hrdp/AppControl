import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        slatex: {
          950: "#0B1120",
          900: "#0F172A",
          800: "#1E293B",
          100: "#F1F5F9",
        },
        cobalt: {
          600: "#0284C7",
          700: "#0369A1",
        },
      },
    },
  },
  plugins: [],
};

export default config;
