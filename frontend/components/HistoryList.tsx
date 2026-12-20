"use client";

import { useMemo, useState } from "react";
import type { HistoryRow } from "@/types/investigation";

/**
 * "Previous Investigations" — searchable list of the user's recent runs.
 * Clicking a row loads that full diagnosis back into the main view.
 */
export default function HistoryList({
  rows,
  onSelect,
  selectedId,
}: {
  rows: HistoryRow[];
  onSelect: (row: HistoryRow) => void;
  selectedId?: string | null;
}) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (row) =>
        (row.root_cause ?? "").toLowerCase().includes(q) ||
        (row.namespace ?? "").toLowerCase().includes(q),
    );
  }, [rows, query]);

  if (rows.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-zinc-300 px-4 py-6 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
        No investigations yet. Run one to see it here.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex items-center gap-2 rounded-md border border-zinc-200 bg-white px-3 py-2 dark:border-zinc-800 dark:bg-zinc-950">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="h-4 w-4 shrink-0 text-zinc-400" aria-hidden>
          <circle cx="11" cy="11" r="7" />
          <path d="M21 21l-4.3-4.3" />
        </svg>
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search root cause or namespace…"
          className="w-full bg-transparent text-sm text-zinc-900 outline-none placeholder:text-zinc-400 dark:text-zinc-100"
        />
      </label>

      {filtered.length === 0 ? (
        <p className="rounded-lg border border-dashed border-zinc-300 px-4 py-6 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
          No investigations match “{query}”.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {filtered.map((row) => {
            const selected = row.id === selectedId;
            return (
              <li key={row.id}>
                <button
                  type="button"
                  onClick={() => onSelect(row)}
                  className={`w-full min-w-0 overflow-hidden rounded-lg border px-3 py-2.5 text-left transition-colors ${
                    selected
                      ? "border-zinc-500 bg-zinc-100 dark:border-zinc-500 dark:bg-zinc-900"
                      : "border-zinc-200 bg-white hover:border-zinc-400 hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-950 dark:hover:border-zinc-600 dark:hover:bg-zinc-900"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="line-clamp-2 min-w-0 break-words text-sm text-zinc-800 dark:text-zinc-200">
                      {row.root_cause ?? "—"}
                    </span>
                    {row.confidence != null && (
                      <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                        {row.confidence}%
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-xs text-zinc-500 dark:text-zinc-400">
                    <span>{row.namespace ?? "—"}</span>
                    <span aria-hidden>·</span>
                    <span>{new Date(row.created_at).toLocaleString()}</span>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
