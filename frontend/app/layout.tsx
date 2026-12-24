import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Popup Studio — AI Popup Builder",
  description: "Create on-brand email capture popups with AI.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
