import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Green-Yield | Sustainable Fixed Income & SLB Portfolio Analytics",
  description:
    "Institutional Sustainability-Linked Bond option valuation, greenwashing forensics, and Sell-Side DCM structuring platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[#f3f5f9] text-slate-900 antialiased selection:bg-blue-600/15 selection:text-blue-900">
        {children}
      </body>
    </html>
  );
}
