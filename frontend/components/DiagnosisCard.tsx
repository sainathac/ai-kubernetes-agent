"use client";

import { useState } from "react";
import type { Diagnosis } from "@/types/investigation";

/** Split "…preamble… (1) a; (2) b" / "1) a 2) b" into preamble + numbered items. */
function splitNumbered(text: string): { preamble: string; items: string[] } {
  const matches = [...text.matchAll(/(?:^|[\s;])\(?\d+\)[.)]?\s+/g)];
  if (matches.length === 0) return { preamble: text.trim(), items: [] };
  const first = matches[0];
  const preamble = text.slice(0, first.index).replace(/[:;]\s*$/, "").trim();
  const items = matches.map((m, i) => {
    const start = (m.index ?? 0) + m[0].length;
    const end = i + 1 < matches.length ? (matches[i + 1].index ?? text.length) : text.length;
    return text.slice(start, end).replace(/[;\s]+$/, "").trim();
  });
  return { preamble, items: items.filter(Boolean) };
}

/** Split one fix step into prose lines and kubectl command lines. */
function stepBlocks(step: string): { prose: string; commands: string[] } {
  const lines = step.split("\n").map((l) => l.trim()).filter(Boolean);
  const commands = lines.filter((l) => l.startsWith("kubectl"));
  const prose = lines.filter((l) => !l.startsWith("kubectl")).join(" ");
  return { prose, commands };
}

function confidenceStyle(score: number): string {
  if (score >= 80)
    return "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300";
  if (score >= 50)
    return "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300";
  return "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300";
}

function CodeBlock({ code, compact = false }: { code: string; compact?: boolean }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="group relative">
      <pre
        className={`overflow-x-auto rounded-md bg-zinc-100 font-mono text-xs leading-relaxed text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200 ${
          compact ? "px-3 py-2" : "p-3"
        }`}
      >
        {code}
      </pre>
      <button
        type="button"
        onClick={() => {
          navigator.clipboard?.writeText(code).then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          });
        }}
        className="absolute right-2 top-2 rounded bg-zinc-200 px-2 py-0.5 text-[10px] font-medium text-zinc-600 opacity-0 transition-opacity group-hover:opacity-100 dark:bg-zinc-700 dark:text-zinc-300"
      >
        {copied ? "Copied!" : "Copy"}
      </button>
    </div>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-400 dark:text-zinc-500">
      {children}
    </h3>
  );
}

/** Renders the diagnosis returned by POST /investigate (the authoritative result). */
export default function DiagnosisCard({ diagnosis }: { diagnosis: Diagnosis }) {
  const root = splitNumbered(diagnosis.root_cause);
  const fix = splitNumbered(diagnosis.fix);

  return (
    <section className="rounded-xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
          Diagnosis
        </h2>
        <span
          className={`rounded-full px-3 py-1 text-xs font-medium ${confidenceStyle(diagnosis.confidence)}`}
        >
          Confidence: {diagnosis.confidence}%
        </span>
      </div>

      <div className="space-y-5 text-sm">
        {/* Root Cause — numbered issues as a scannable list */}
        <div>
          <SectionLabel>Root Cause</SectionLabel>
          {root.items.length > 0 ? (
            <div className="mt-2 space-y-2">
              {root.preamble && (
                <p className="font-medium text-zinc-900 dark:text-zinc-100">
                  {root.preamble}:
                </p>
              )}
              <ol className="space-y-1.5">
                {root.items.map((item, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-rose-100 text-[11px] font-semibold text-rose-700 dark:bg-rose-950 dark:text-rose-300">
                      {i + 1}
                    </span>
                    <span className="text-zinc-800 dark:text-zinc-200">{item}</span>
                  </li>
                ))}
              </ol>
            </div>
          ) : (
            <p className="mt-2 font-medium text-zinc-900 dark:text-zinc-100">
              {root.preamble}
            </p>
          )}
        </div>

        {/* Suggested Fix — numbered steps, commands as copyable code */}
        <div>
          <SectionLabel>Suggested Fix</SectionLabel>
          <div className="mt-2 space-y-3">
            {(fix.items.length > 0 ? fix.items : [diagnosis.fix]).map((step, i) => {
              const { prose, commands } = stepBlocks(step);
              return (
                <div
                  key={i}
                  className="rounded-lg border border-zinc-100 bg-zinc-50 p-3 dark:border-zinc-800 dark:bg-zinc-950/50"
                >
                  <div className="flex gap-2">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                      {i + 1}
                    </span>
                    <div className="min-w-0 flex-1 space-y-2">
                      {prose && <p className="text-zinc-800 dark:text-zinc-200">{prose}</p>}
                      {commands.map((cmd, j) => (
                        <CodeBlock key={j} code={cmd} compact />
                      ))}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* kubectl Command — single copyable block */}
        <div>
          <SectionLabel>kubectl Command</SectionLabel>
          <div className="mt-2">
            <CodeBlock code={diagnosis.kubectl_command} />
          </div>
        </div>

        {/* Explanation & Prevention — collapsed by default to keep the card compact */}
        {diagnosis.explanation && (
          <details className="group">
            <summary className="cursor-pointer list-none">
              <SectionLabel>Explanation</SectionLabel>
              <span className="mt-1 inline-block text-xs text-zinc-400 group-open:hidden">
                Show why ▸
              </span>
            </summary>
            <p className="mt-2 whitespace-pre-line leading-relaxed text-zinc-600 dark:text-zinc-400">
              {diagnosis.explanation}
            </p>
          </details>
        )}

        {diagnosis.prevention && (
          <details className="group">
            <summary className="cursor-pointer list-none">
              <SectionLabel>Prevention</SectionLabel>
              <span className="mt-1 inline-block text-xs text-zinc-400 group-open:hidden">
                Show tips ▸
              </span>
            </summary>
            <p className="mt-2 whitespace-pre-line leading-relaxed text-zinc-600 dark:text-zinc-400">
              {diagnosis.prevention}
            </p>
          </details>
        )}
      </div>
    </section>
  );
}
