import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Agent Payment Guard",
  description: "Pre-payment guard for AI shopping agents",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
