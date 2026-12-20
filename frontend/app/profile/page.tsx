"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { insforge } from "@/lib/insforge";

const MAX_AVATAR_BYTES = 2 * 1024 * 1024; // 2 MB

export default function ProfilePage() {
  const router = useRouter();

  const [userId, setUserId] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Load the signed-in user and their profile.
  useEffect(() => {
    let cancelled = false;
    insforge.auth.getCurrentUser().then(({ data }) => {
      if (cancelled) return;
      if (!data.user) {
        router.replace("/sign-in");
        return;
      }
      const profile = (data.user.profile ?? {}) as { name?: string; avatar_url?: string };
      setUserId(data.user.id);
      setEmail(data.user.email ?? "");
      setName(profile.name ?? "");
      setAvatarUrl(profile.avatar_url ?? null);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleAvatarChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !userId) return;
    setError(null);
    setSaved(false);
    if (!file.type.startsWith("image/")) {
      setError("Please choose an image file.");
      return;
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setError("Image must be 2 MB or smaller.");
      return;
    }
    setUploading(true);
    try {
      const ext = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")) : ".png";
      const { data, error: uploadError } = await insforge.storage
        .from("avatars")
        .upload(`${userId}/avatar-${Date.now()}${ext}`, file);
      if (uploadError || !data?.url) {
        setError(uploadError?.message ?? "Upload failed.");
        return;
      }
      // Public bucket: object URL is the InsForge base + returned path.
      setAvatarUrl(`${process.env.NEXT_PUBLIC_INSFORGE_URL ?? ""}${data.url}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function persist(nextAvatar: string | null): Promise<boolean> {
    // Always send both fields: setProfile replaces the profile object.
    // Avatar is optional — an empty string clears it.
    const { error: saveError } = await insforge.auth.setProfile({
      name: name.trim(),
      avatar_url: nextAvatar ?? "",
    });
    if (saveError) {
      setError(saveError.message);
      return false;
    }
    setSaved(true);
    return true;
  }

  async function handleSave(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      await persist(avatarUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRemoveAvatar() {
    if (saving || uploading) return;
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const ok = await persist(null);
      if (ok) setAvatarUrl(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove avatar.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-zinc-50 px-6 dark:bg-black">
        <p className="text-sm text-zinc-500">Loading…</p>
      </main>
    );
  }

  const initial = (name || email || "?").charAt(0).toUpperCase();

  return (
    <main className="flex min-h-screen items-center justify-center bg-zinc-50 px-6 py-12 dark:bg-black">
      <div className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            Profile
          </h1>
          <Link
            href="/"
            className="text-sm text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
          >
            ← Dashboard
          </Link>
        </div>

        <div className="mb-6 flex flex-col items-center gap-3">
          {avatarUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={avatarUrl}
              alt="Avatar"
              className="h-20 w-20 rounded-full object-cover ring-2 ring-zinc-200 dark:ring-zinc-700"
            />
          ) : (
            <div className="flex h-20 w-20 items-center justify-center rounded-full bg-zinc-200 text-2xl font-semibold text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
              {initial}
            </div>
          )}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading || saving}
              className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm text-zinc-700 transition-colors hover:bg-zinc-100 disabled:opacity-60 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              {uploading ? "Uploading…" : avatarUrl ? "Change avatar" : "Upload avatar"}
            </button>
            {avatarUrl && (
              <button
                type="button"
                onClick={handleRemoveAvatar}
                disabled={saving || uploading}
                className="rounded-md px-2 py-1.5 text-sm text-zinc-400 transition-colors hover:text-red-600 disabled:opacity-60 dark:hover:text-red-400"
              >
                Remove
              </button>
            )}
          </div>
          {!avatarUrl && (
            <p className="text-xs text-zinc-400 dark:text-zinc-500">Optional</p>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={handleAvatarChange}
          />
        </div>

        <form onSubmit={handleSave} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
            Name
            <input
              type="text"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Your name"
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-zinc-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
            />
          </label>

          <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
            Email
            <input
              type="email"
              value={email}
              readOnly
              disabled
              className="rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm text-zinc-500 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-400"
            />
          </label>

          {error && (
            <p
              role="alert"
              className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
            >
              {error}
            </p>
          )}
          {saved && (
            <p
              role="status"
              className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
            >
              Profile saved.
            </p>
          )}

          <button
            type="submit"
            disabled={saving || uploading}
            className="flex items-center justify-center gap-2 rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {saving && (
              <span
                aria-hidden
                className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
              />
            )}
            Save profile
          </button>
        </form>
      </div>
    </main>
  );
}
