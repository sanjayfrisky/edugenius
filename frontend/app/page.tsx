import { Suspense } from "react";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { PageSkeleton } from "@/components/LoadingIndicator";
import { createClient } from "@/lib/supabase/server";

async function HomeRedirect() {
  await connection();
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (user) {
    redirect("/dashboard");
  }

  redirect("/login");
  return null;
}

export default function HomePage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <HomeRedirect />
    </Suspense>
  );
}
