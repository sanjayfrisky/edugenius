import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EduGenius AI — AI-Powered Study Guide Generator",
  description:
    "Upload lecture PDFs or paste your syllabus to generate summary notes, 20 interactive MCQs, short-answer questions, glossary, and study order.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full bg-slate-50 text-slate-900 font-sans">
        {children}
      </body>
    </html>
  );
}
