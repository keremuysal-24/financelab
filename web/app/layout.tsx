import type { Metadata } from "next";
import { Inter_Tight, Schibsted_Grotesk, Yellowtail } from "next/font/google";
import TopBar from "@/components/TopBar";
import "./globals.css";

const sans = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-sans" });
// shortcut: Yellowtail is a free stand-in for Onehart Script (commercial); swap via next/font/local once licensed.
const script = Yellowtail({ subsets: ["latin"], weight: "400", variable: "--font-script" });
// shortcut: Inter Tight is a free stand-in for Helvetica Neue / Neue Haas Grotesk Bold (commercial); swap via next/font/local once licensed.
const display = Inter_Tight({ subsets: ["latin"], weight: "700", variable: "--font-display" });

export const metadata: Metadata = {
  title: "finlab",
  description: "Macro, valuation and portfolio tools where every number shows its formula and its source.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // inline view-transition-name stops React dropping the whole-page snapshot, which the home -> tool blend needs
    // shortcut: relies on React 19.3 only cancelling root when this inline style is empty; recheck on React upgrades
    <html lang="en" style={{ viewTransitionName: "root" }} className={`${sans.className} ${sans.variable} ${script.variable} ${display.variable}`}>
      <body>
        <TopBar />
        {children}
      </body>
    </html>
  );
}
