import { ReactNode } from "react";
import { BookOpen } from "lucide-react";

interface AuthCardProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}

export default function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: AuthCardProps) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-main px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex flex-col items-center text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-accent text-white shadow-sm">
            <BookOpen className="h-6 w-6" />
          </div>
          <span className="mt-3 text-lg font-bold tracking-tight text-ink">
            EduGenius AI
          </span>
          <span className="text-xs text-muted">
            AI-Powered Study Guide Generator
          </span>
        </div>

        <div className="saas-card p-6 sm:p-8">
          <div className="mb-6">
            <h1 className="text-xl font-bold text-ink sm:text-2xl">
              {title}
            </h1>
            <p className="mt-1 text-sm text-muted">{subtitle}</p>
          </div>

          {children}
        </div>

        {footer && (
          <div className="mt-6 text-center text-sm text-muted">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
