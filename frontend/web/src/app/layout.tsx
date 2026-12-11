import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/Providers";

const inter = Inter({
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "MetaMate — AI Sales Team & Live Product Demo Specialist",
  description:
    "Deliver intelligent, interactive live product demonstrations 24/7 with seamless human-in-the-loop collaboration.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body
        className={`${inter.className} min-h-screen bg-[#FFFEFA] text-[#171638] antialiased selection:bg-[#702CF5] selection:text-white`}
      >
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
