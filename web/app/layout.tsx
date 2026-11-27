import type { Metadata } from "next";
import { Schibsted_Grotesk, Yellowtail } from "next/font/google";
import TopBar from "@/components/TopBar";
import "./globals.css";

const sans = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-sans" });
// shortcut: Yellowtail is a free stand-in for Onehart Script (commercial); swap via next/font/local once licensed.
const script = Yellowtail({ subsets: ["latin"], weight: "400", variable: "--font-script" });

export const metadata: Metadata = {
  title: "finlab",
  description: "Macro, valuation and portfolio tools where every number shows its formula and its source.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.className} ${sans.variable} ${script.variable}`}>
      <body>
        <TopBar />
        {children}
      </body>
    </html>
  );
}
