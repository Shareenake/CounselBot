import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CounselBot | Legal knowledge, with guardrails",
  description:
    "A role-aware legal knowledge assistant demo with collection and matter-level access controls.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
