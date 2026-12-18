import { Suspense } from "react";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import DashboardClient from "@/components/DashboardClient";
import { PageSkeleton } from "@/components/LoadingIndicator";
import { createClient } from "@/lib/supabase/server";

async function AuthenticatedDashboard() {
  await connection();
  const supabase = await createClient();
  const {
    data: { user },
    error,
  } = await supabase.auth.getUser();

  if (error || !user) {
    redirect("/login");
  }

  const fullName =
    (typeof user.user_metadata?.full_name === "string" &&
      user.user_metadata.full_name.trim()) ||
    user.email?.split("@")[0] ||
    "Student";

  return (
    <DashboardClient
      user={{
        id: user.id,
        email: user.email ?? "",
        fullName,
      }}
    />
  );
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <AuthenticatedDashboard />
    </Suspense>
  );
}
