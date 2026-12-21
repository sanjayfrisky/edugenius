"use client";

import { useEffect, useState } from "react";
import { Bell } from "lucide-react";

const NOTIF_STORAGE_KEY = "edugenius_notifications_v1";

export default function NotificationPreferences() {
  const [studyReminders, setStudyReminders] = useState(true);
  const [productUpdates, setProductUpdates] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const raw = localStorage.getItem(NOTIF_STORAGE_KEY);
        if (!raw) return;
        const parsed = JSON.parse(raw);
        if (typeof parsed.studyReminders === "boolean") setStudyReminders(parsed.studyReminders);
        if (typeof parsed.productUpdates === "boolean") setProductUpdates(parsed.productUpdates);
      } catch {
        // Ignore malformed local storage.
      }
    });
    return () => { active = false; };
  }, []);

  const persist = (studyRemindersNext: boolean, productUpdatesNext: boolean) => {
    try {
      localStorage.setItem(NOTIF_STORAGE_KEY, JSON.stringify({
        studyReminders: studyRemindersNext,
        productUpdates: productUpdatesNext,
      }));
    } catch {
      // Ignore storage errors.
    }
  };

  return (
    <section className="saas-card p-6">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink"><Bell className="h-5 w-5" /></div>
        <div>
          <h2 className="text-base font-semibold text-ink">Notification Preferences</h2>
          <p className="text-xs text-muted">Saved locally for your study workspace.</p>
        </div>
      </div>
      <div className="mt-4 space-y-3">
        <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-line bg-main p-3">
          <div><p className="text-sm font-medium text-ink">Study Guide Completion Alerts</p><p className="text-xs text-muted">Show status updates when long PDFs finish processing.</p></div>
          <input type="checkbox" checked={studyReminders} onChange={(event) => { setStudyReminders(event.target.checked); persist(event.target.checked, productUpdates); }} className="h-4 w-4 rounded border-line-strong accent-[var(--accent-primary)]" />
        </label>
        <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-line bg-main p-3">
          <div><p className="text-sm font-medium text-ink">Quiz &amp; Revision Tips</p><p className="text-xs text-muted">Display helpful study order reminders after quizzes.</p></div>
          <input type="checkbox" checked={productUpdates} onChange={(event) => { setProductUpdates(event.target.checked); persist(studyReminders, event.target.checked); }} className="h-4 w-4 rounded border-line-strong accent-[var(--accent-primary)]" />
        </label>
      </div>
    </section>
  );
}
