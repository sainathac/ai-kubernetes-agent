"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { isAxiosError } from "axios";
import { insforge } from "@/lib/insforge";
import { apiClient } from "@/services/api";
import ProgressList from "@/components/ProgressList";
import DiagnosisCard from "@/components/DiagnosisCard";
import HistoryList from "@/components/HistoryList";
import ThemeToggle from "@/components/ThemeToggle";
import type { Diagnosis, HistoryRow } from "@/types/investigation";

interface CurrentUser {
  id: string;
  email: string;
}

function describeError(error: unknown): string {
  if (isAxiosError(error)) {
    if (error.code === "ECONNABORTED") {
      return "The investigation timed out after 3 minutes. Please try again.";
    }
    const detail = (error.response?.data as { detail?: unknown } | undefined)
      ?.detail;
    if (detail) return String(detail);
    if (!error.response) {
      return "Could not reach the investigation API. Is the backend running?";
    }
    return `Investigation failed (HTTP ${error.response.status}).`;
  }
  if (error instanceof Error && error.message) return error.message;
  return "Something went wrong. Please try again.";
}

export default function DashboardPage() {
  const router = useRouter();

  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [investigating, setInvestigating] = useState(false);
  const [progressStep, setProgressStep] = useState<string | null>(null);
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [clusters, setClusters] = useState<string[]>([]);
  const [selectedCluster, setSelectedCluster] = useState<string | null>(null);
  const [clustersFailed, setClustersFailed] = useState(false);
  const [selectedHistoryId, setSelectedHistoryId] = useState<string | null>(null);
  const diagnosisRef = useRef<HTMLDivElement>(null);

  const loadHistory = useCallback(async () => {
    const { data, error: historyError } = await insforge.database
      .from("investigations")
      .select("id, root_cause, namespace, confidence, created_at")
      .eq("status", "success")
      .order("created_at", { ascending: false })
      .limit(25);
    if (!historyError && data) {
      setHistory(data as HistoryRow[]);
    }
  }, []);

  // Gate: no session on load → redirect to /sign-in.
  useEffect(() => {
    let cancelled = false;
    insforge.auth.getCurrentUser().then(async ({ data, error: userError }) => {
      if (cancelled) return;
      if (userError || !data.user) {
        router.replace("/sign-in");
        return;
      }
      setUser({ id: data.user.id, email: data.user.email });
      setLoading(false);
      await loadHistory();
    });
    return () => {
      cancelled = true;
    };
  }, [router, loadHistory]);

  // Load the kubeconfig clusters once the session is ready.
  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    (async () => {
      try {
        const token = await insforge.getHttpClient().getValidAccessToken();
        if (!token || cancelled) return;
        const { data } = await apiClient.get("/clusters", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (cancelled) return;
        const names: string[] = Array.isArray(data?.clusters)
          ? data.clusters
              .map((c: { name?: unknown }) => c?.name)
              .filter((n: unknown): n is string => typeof n === "string")
          : [];
        setClusters(names);
        const current =
          typeof data?.current === "string" && names.includes(data.current)
            ? data.current
            : (names[0] ?? null);
        setSelectedCluster(current);
      } catch {
        if (!cancelled) setClustersFailed(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [loading]);

  async function runInvestigate() {
    if (investigating) return;
    setInvestigating(true);
    setError(null);
    setDiagnosis(null);
    setProgressStep(null);
    setSelectedHistoryId(null);

    let channel: string | null = null;
    let onProgress:
      | ((payload: { progress_step?: string | null }) => void)
      | null = null;

    try {
      // 1. Current user + create the investigation row.
      const { data: session, error: sessionError } =
        await insforge.auth.getCurrentUser();
      if (sessionError || !session.user) {
        throw new Error("Your session has expired. Please sign in again.");
      }

      const { data: inserted, error: insertError } = await insforge.database
        .from("investigations")
        .insert([{ user_id: session.user.id, status: "running" }])
        .select("id");
      if (insertError || !inserted || inserted.length === 0) {
        throw new Error(
          insertError?.message ?? "Could not create the investigation record.",
        );
      }
      const investigationId = String(inserted[0].id);

      // 2. Subscribe to realtime progress before starting the run.
      channel = `investigation:${investigationId}`;
      onProgress = (payload) => {
        if (typeof payload?.progress_step === "string") {
          setProgressStep(payload.progress_step);
        }
      };
      insforge.realtime.on("progress", onProgress);
      await insforge.realtime.subscribe(channel);

      // 3. Call the backend with the session token.
      const token = await insforge.getHttpClient().getValidAccessToken();
      if (!token) {
        throw new Error("Your session has expired. Please sign in again.");
      }
      const body: { investigation_id: string; context?: string } = {
        investigation_id: investigationId,
      };
      if (selectedCluster) body.context = selectedCluster;
      const response = await apiClient.post(
        "/investigate",
        body,
        { headers: { Authorization: `Bearer ${token}` }, timeout: 180000 },
      );

      // 4. The response is the authoritative diagnosis.
      const result = response.data?.diagnosis as Diagnosis | undefined;
      if (!result) {
        throw new Error("The API returned an unexpected response.");
      }
      setDiagnosis(result);
      await loadHistory();
    } catch (err) {
      setError(describeError(err));
    } finally {
      if (onProgress) insforge.realtime.off("progress", onProgress);
      if (channel) insforge.realtime.unsubscribe(channel);
      setInvestigating(false);
    }
  }

  async function handleSignOut() {
    await insforge.auth.signOut();
    router.replace("/sign-in");
  }

  // Load a past diagnosis into the main card from the history panel.
  async function handleSelectHistory(row: HistoryRow) {
    setSelectedHistoryId(row.id);
    setError(null);
    const { data, error: fetchError } = await insforge.database
      .from("investigations")
      .select("root_cause, explanation, fix, kubectl_command, prevention, confidence")
      .eq("id", row.id)
      .single();
    if (fetchError || !data) {
      setError(fetchError?.message ?? "Could not load that investigation.");
      return;
    }
    setDiagnosis(data as Diagnosis);
    setProgressStep(null);
    requestAnimationFrame(() =>
      diagnosisRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-zinc-50 px-6 dark:bg-black">
        <p className="text-sm text-zinc-500 dark:text-zinc-400">Loading…</p>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-black">
      <header className="flex items-center justify-between border-b border-zinc-200 bg-white px-6 py-4 dark:border-zinc-800 dark:bg-zinc-950">
        <h1 className="text-lg font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
          AI Kubernetes Agent
        </h1>
        <div className="flex items-center gap-4">
          <span className="hidden text-sm text-zinc-500 dark:text-zinc-400 sm:inline">
            {user?.email}
          </span>
          <ThemeToggle />
          <Link
            href="/profile"
            className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm text-zinc-700 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-900"
          >
            Profile
          </Link>
          <button
            type="button"
            onClick={handleSignOut}
            className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm text-zinc-700 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-900"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="flex w-full flex-col gap-6 px-4 py-8 lg:grid lg:grid-cols-3 lg:items-start lg:gap-8 lg:px-10">
        <div className="flex flex-col gap-8 lg:col-span-2">
        <section className="flex flex-col items-center gap-4 rounded-xl border border-zinc-200 bg-white p-10 text-center dark:border-zinc-800 dark:bg-zinc-900">
          <p className="text-lg text-zinc-600 dark:text-zinc-400">
            Troubleshoot Kubernetes with AI
          </p>
          {clusters.length > 0 ? (
            <label className="flex flex-col items-center gap-1.5 text-sm">
              <span className="text-zinc-500 dark:text-zinc-400">
                Kubernetes Cluster
              </span>
              <select
                value={selectedCluster ?? ""}
                onChange={(e) => setSelectedCluster(e.target.value)}
                disabled={investigating}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
              >
                {clusters.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            clustersFailed && (
              <p className="text-xs text-zinc-400 dark:text-zinc-500">
                Could not load clusters
              </p>
            )
          )}
          <button
            type="button"
            onClick={runInvestigate}
            disabled={investigating}
            className="flex items-center gap-2 rounded-md bg-zinc-900 px-6 py-3 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {investigating && (
              <span
                aria-hidden
                className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
              />
            )}
            {investigating ? "Investigating…" : "Investigate Cluster"}
          </button>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            System Status: {investigating ? "Investigating" : "Ready"}
          </p>
        </section>

        {error && (
          <div
            role="alert"
            className="whitespace-pre-line rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          >
            {error}
          </div>
        )}

        {(investigating || diagnosis) && (
          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              Investigation Progress
            </h2>
            {investigating && (
              <p className="mb-3 text-sm font-medium text-zinc-700 dark:text-zinc-300">
                Investigating Kubernetes Cluster...
              </p>
            )}
            <ProgressList
              progressStep={progressStep}
              allDone={diagnosis !== null}
            />
          </section>
        )}

        {diagnosis &&
          diagnosis.root_cause
            .toLowerCase()
            .includes("no issues detected") && (
            <div
              role="status"
              className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
            >
              <p className="font-medium">
                No critical Kubernetes issues detected.
              </p>
              <p className="mt-1">Cluster appears healthy.</p>
            </div>
          )}

        <div ref={diagnosisRef} className="scroll-mt-6">
          {diagnosis && <DiagnosisCard diagnosis={diagnosis} />}
        </div>
        </div>

        <aside className="flex flex-col gap-3 lg:sticky lg:top-6">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
            Previous Investigations
          </h2>
          <HistoryList
            rows={history}
            onSelect={handleSelectHistory}
            selectedId={selectedHistoryId}
          />
        </aside>
      </main>
    </div>
  );
}
