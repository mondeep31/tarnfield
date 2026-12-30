import type { Metadata } from "next";
import "@fontsource-variable/instrument-sans";
import "@fontsource/ibm-plex-mono/400.css";
import "./globals.css";
import { Shell } from "@/components/shell";
export const metadata: Metadata = { title: "Tarnfield submissions", description: "Submission intake and underwriting triage" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body suppressHydrationWarning><Shell>{children}</Shell></body></html>;
}
