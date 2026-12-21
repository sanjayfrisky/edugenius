"use client";

import { useMemo, useState } from "react";
import { Info, Plug, Search, X } from "lucide-react";
import { EmptyState } from "@/components/LoadingIndicator";
import PluginCard from "@/components/PluginCard";
import {
  INITIAL_PLUGINS,
  PLUGIN_CATEGORIES,
  PluginCategory,
  PluginDefinition,
} from "@/lib/plugins";

export default function PluginsView() {
  const [plugins, setPlugins] = useState<PluginDefinition[]>(INITIAL_PLUGINS);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] =
    useState<PluginCategory>("All");
  const [noticePlugin, setNoticePlugin] = useState<PluginDefinition | null>(
    null
  );

  const filteredPlugins = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return plugins.filter((plugin) => {
      const matchesCategory =
        selectedCategory === "All" || plugin.category === selectedCategory;
      const matchesQuery =
        !query ||
        plugin.name.toLowerCase().includes(query) ||
        plugin.description.toLowerCase().includes(query) ||
        plugin.category.toLowerCase().includes(query);
      return matchesCategory && matchesQuery;
    });
  }, [plugins, searchQuery, selectedCategory]);

  const connectedCount = plugins.filter((p) => p.status === "connected").length;

  const handleToggleConnection = (plugin: PluginDefinition) => {
    if (!plugin.isIntegrationAvailable) {
      setNoticePlugin(plugin);
      return;
    }

    setPlugins((prev) =>
      prev.map((item) =>
        item.id === plugin.id
          ? {
              ...item,
              status:
                item.status === "connected" ? "disconnected" : "connected",
            }
          : item
      )
    );
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-8">
      {/* Header */}
      <header className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-success-soft px-3 py-1 text-xs font-semibold text-success-ink">
              <Plug className="h-3.5 w-3.5" />
              Integration Marketplace
            </div>
            <h1 className="mt-2.5 text-2xl font-bold tracking-tight text-ink">
              Plugins &amp; Integrations
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-muted">
              Plugins extend EduGenius AI by connecting your cloud drives,
              workspaces, and study calendars directly to your study pipeline.
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-3 rounded-xl border border-line bg-secondary px-4 py-3">
            <div>
              <p className="text-xs font-medium text-muted">
                Active Connections
              </p>
              <p className="text-lg font-bold text-ink">
                {connectedCount}{" "}
                <span className="text-xs font-normal text-muted">
                  / {plugins.length}
                </span>
              </p>
            </div>
          </div>
        </div>

        {/* Search & Category Filters */}
        <div className="mt-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="relative w-full md:max-w-sm">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search plugins by name or capability..."
              className="w-full rounded-xl border border-line bg-card py-2.5 pl-10 pr-9 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/15"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted hover:bg-secondary hover:text-ink"
                aria-label="Clear search"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          <div
            className="flex flex-wrap gap-1.5"
            role="tablist"
            aria-label="Filter plugins by category"
          >
            {PLUGIN_CATEGORIES.map((category) => {
              const active = selectedCategory === category;
              return (
                <button
                  key={category}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setSelectedCategory(category)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-accent text-white shadow-xs"
                      : "border border-line bg-card text-muted hover:bg-secondary hover:text-ink"
                  }`}
                >
                  {category}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Integration Notice Banner */}
      {noticePlugin && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-2xl border border-line bg-lavender-soft p-4 text-sm text-lavender-ink"
        >
          <div className="flex items-start gap-3">
            <Info className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">
                {noticePlugin.name} integration is not connected yet
              </p>
              <p className="mt-0.5 text-xs opacity-90">
                {noticePlugin.setupHint}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setNoticePlugin(null)}
            className="rounded-lg p-1 hover:bg-black/5 dark:hover:bg-white/10"
            aria-label="Dismiss notice"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Plugin Grid or Empty State */}
      {filteredPlugins.length === 0 ? (
        <EmptyState
          icon={Plug}
          title="No Matching Plugins Found"
          description={
            searchQuery.trim()
              ? `No plugins match "${searchQuery}". Try another keyword or reset category filters.`
              : "No plugins are available in this category yet."
          }
          action={
            <button
              type="button"
              onClick={() => {
                setSearchQuery("");
                setSelectedCategory("All");
              }}
              className="rounded-xl border border-line bg-card px-4 py-2 text-xs font-semibold text-ink hover:bg-secondary"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filteredPlugins.map((plugin) => (
            <PluginCard
              key={plugin.id}
              plugin={plugin}
              onToggleConnection={handleToggleConnection}
            />
          ))}
        </div>
      )}
    </div>
  );
}
