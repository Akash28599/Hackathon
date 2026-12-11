import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Orbit CRM — Revenue & Pipeline Workspace",
  description: "Fictional Nigerian B2B sales CRM demo target for MetaMate.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#FFFEFA] text-[#171638] antialiased selection:bg-[#702CF5] selection:text-white">
        {children}
      </body>
    </html>
  );
}
