import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/Providers";

export const metadata: Metadata = {
  title: "MetaMate — AI Product Demo Specialist",
  description:
    "24/7 contextual live product demo agent that drives real software and collaborates seamlessly with your human team.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#171717] text-zinc-100 antialiased selection:bg-[#FFF21A] selection:text-[#171717]">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
