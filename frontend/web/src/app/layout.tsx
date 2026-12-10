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
    <html lang="en" className="dark">
      <body
        className={`${inter.className} min-h-screen bg-[#090910] text-white antialiased selection:bg-[#9147FF] selection:text-white`}
      >
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
