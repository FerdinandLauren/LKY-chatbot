import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "The LKY Perspective",
  description:
    "Evidence-grounded answers drawn from documented speeches and interviews of Lee Kuan Yew, with verbatim citations and labelled interpretation.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,300;0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400&family=Inter:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap"
          rel="stylesheet"
        />
      </head>
      <body
        className="min-h-screen font-sans antialiased"
        style={
          {
            "--font-serif": "'Newsreader'",
            "--font-sans": "'Inter'",
            "--font-mono": "'IBM Plex Mono'",
          } as React.CSSProperties
        }
      >
        {children}
      </body>
    </html>
  );
}
