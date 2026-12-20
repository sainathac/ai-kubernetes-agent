const STEPS: string[] = [
  "Checking Pods",
  "Reading Logs",
  "Analyzing Events",
  "Inspecting Deployments",
  "Checking Networking",
  "AI Reasoning",
  "Root Cause Found",
];

/**
 * 7-step investigation progress. A step shows ✓ once the latest realtime
 * `progress_step` has reached or passed it; when the diagnosis arrives
 * (`allDone`) every step is marked done.
 */
export default function ProgressList({
  progressStep,
  allDone,
}: {
  progressStep: string | null;
  allDone: boolean;
}) {
  const currentIndex = allDone
    ? STEPS.length - 1
    : progressStep !== null
      ? STEPS.indexOf(progressStep)
      : -1;

  return (
    <ol className="space-y-2">
      {STEPS.map((step, index) => {
        const done = index <= currentIndex;
        const active = index === currentIndex && !allDone;
        return (
          <li
            key={step}
            className={`flex items-center gap-3 rounded-md border px-4 py-2 text-sm ${
              done
                ? "border-emerald-200 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950"
                : "border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
            } ${active ? "ring-1 ring-emerald-500" : ""}`}
          >
            <span
              className={`w-4 text-center ${
                done ? "text-emerald-600 dark:text-emerald-400" : "text-zinc-400"
              }`}
              aria-hidden
            >
              {done ? "✓" : "○"}
            </span>
            <span className={active ? "font-medium" : ""}>{step}</span>
            {active && (
              <span className="ml-auto text-xs text-zinc-500 dark:text-zinc-400">
                in progress…
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
