import type { Metadata } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/contexts/AuthContext";
import { ConversationProvider } from "@/contexts/ConversationContext";
import { ToastProvider } from "@/components/ui/toast";
import { PostHogProvider } from "@/components/providers/PostHogProvider";

const inter = Inter({
  subsets: ["latin"],
  variable: '--font-inter'
});

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: '--font-space-grotesk',
  weight: ['400', '500', '600', '700']
});

export const metadata: Metadata = {
  title: "LynxAI - Intelligent Knowledge Platform",
  description:
    "Advanced knowledge retrieval and synthesis platform powered by intelligent RAG technology. Access, analyze, and leverage information with unprecedented accuracy.",
  keywords: [
    "AI",
    "Executive Assistant",
    "RAG",
    "Knowledge Management",
    "Workflow Automation",
  ],
  authors: [{ name: "LynxAI Team" }],
  creator: "LynxAI",
  publisher: "LynxAI",
  robots: {
    index: false,
    follow: false,
  },
  openGraph: {
    type: "website",
    locale: "en_US",
    url: "https://lynxai.ai",
    title: "LynxAI - Intelligent Knowledge Platform",
    description:
      "Advanced knowledge retrieval and synthesis platform powered by intelligent RAG technology.",
    siteName: "LynxAI",
  },
  twitter: {
    card: "summary_large_image",
    title: "LynxAI - Intelligent Knowledge Platform",
    description:
      "Advanced knowledge retrieval and synthesis platform powered by intelligent RAG technology.",
    creator: "@lynxai_ai",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="icon" href="/favicon.ico" />
        <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
        <meta name="theme-color" content="#22d3ee" />
      </head>
      <body className={`${inter.variable} ${spaceGrotesk.variable} font-sans antialiased`}>
        <PostHogProvider>
          <AuthProvider>
            <ConversationProvider>
              <ToastProvider>
                <div id="root">{children}</div>
              </ToastProvider>
            </ConversationProvider>
          </AuthProvider>
        </PostHogProvider>
      </body>
    </html>
  );
}
