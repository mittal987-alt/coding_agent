"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Camera,
  RotateCcw,
  Trash2,
  X,
  Loader2,
  Plus,
  Archive,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { ProjectService, WorkspaceSnapshot } from "@/services/projects";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function SnapshotsModal({
  isOpen,
  onClose,
  projectId,
  onRestored,
}: {
  isOpen: boolean;
  onClose: () => void;
  projectId: string;
  onRestored?: () => void;
}) {
  const [snapshots, setSnapshots] = useState<WorkspaceSnapshot[]>([]);
  const [label, setLabel] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadSnapshots = useCallback(async () => {
    if (!projectId) return;
    setIsLoading(true);
    setError(null);
    try {
      const list = await ProjectService.listSnapshots(projectId);
      setSnapshots(list);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load snapshots.");
    } finally {
      setIsLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    if (!isOpen) return;
    const timer = setTimeout(() => {
      loadSnapshots();
    }, 0);
    return () => clearTimeout(timer);
  }, [isOpen, loadSnapshots]);

  if (!isOpen) return null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    setError(null);
    setMessage(null);
    try {
      const created = await ProjectService.createSnapshot(projectId, label);
      setSnapshots((prev) => [created, ...prev]);
      setLabel("");
      setMessage(`Snapshot "${created.label || created.id}" created.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create snapshot.");
    } finally {
      setIsCreating(false);
    }
  };

  const handleRestore = async (snap: WorkspaceSnapshot) => {
    const confirmed = window.confirm(
      `Restore workspace to "${snap.label || snap.id}"? Current uncommitted workspace files will be replaced.`
    );
    if (!confirmed) return;

    setBusyId(snap.id);
    setError(null);
    setMessage(null);
    try {
      const restored = await ProjectService.restoreSnapshot(projectId, snap.id);
      setSnapshots((prev) =>
        prev.map((s) => (s.id === restored.id ? restored : s))
      );
      setMessage(`Workspace restored to "${snap.label || snap.id}".`);
      onRestored?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to restore snapshot.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (snap: WorkspaceSnapshot) => {
    setBusyId(snap.id);
    setError(null);
    setMessage(null);
    try {
      await ProjectService.deleteSnapshot(projectId, snap.id);
      setSnapshots((prev) => prev.filter((s) => s.id !== snap.id));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to delete snapshot.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[150] flex items-center justify-center bg-black/65 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl bg-[#16161c] border border-gray-800 rounded-xl shadow-2xl overflow-hidden text-gray-200 flex flex-col max-h-[80vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-800">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-indigo-500/15 text-indigo-400">
              <Camera size={17} />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">Workspace Snapshots</h2>
              <p className="text-xs text-gray-400">
                Capture and restore point-in-time archives of your project files.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-gray-400 hover:text-white hover:bg-gray-800 transition-colors"
          >
            <X size={16} />
          </button>
        </div>

        {/* Create Form */}
        <form
          onSubmit={handleCreate}
          className="flex items-center gap-2 px-5 py-3.5 border-b border-gray-800/80 bg-[#121217]"
        >
          <input
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Optional snapshot label (e.g. before-auth-refactor)..."
            className="flex-1 bg-[#1b1b22] border border-gray-800 rounded-lg px-3 py-2 text-xs text-gray-100 placeholder-gray-500 focus:outline-none focus:border-indigo-500"
          />
          <button
            type="submit"
            disabled={isCreating}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition-colors shrink-0"
          >
            {isCreating ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
            Create Snapshot
          </button>
        </form>

        {/* Alerts */}
        {error && (
          <div className="mx-5 mt-3 flex items-center gap-2 px-3 py-2 rounded-lg bg-red-950/40 border border-red-800/50 text-xs text-red-300">
            <AlertCircle size={14} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {message && (
          <div className="mx-5 mt-3 flex items-center gap-2 px-3 py-2 rounded-lg bg-green-950/40 border border-green-800/50 text-xs text-green-300">
            <CheckCircle2 size={14} className="shrink-0" />
            <span>{message}</span>
          </div>
        )}

        {/* Snapshot List */}
        <div className="flex-1 overflow-y-auto p-5 space-y-2.5">
          {isLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-xs text-gray-400">
              <Loader2 size={15} className="animate-spin" />
              Loading snapshots...
            </div>
          ) : snapshots.length === 0 ? (
            <div className="py-12 text-center space-y-2">
              <Archive size={26} className="mx-auto text-gray-600" />
              <p className="text-xs text-gray-400">No workspace snapshots yet.</p>
              <p className="text-[11px] text-gray-600">
                Create a snapshot above before running major edits or agent tasks.
              </p>
            </div>
          ) : (
            snapshots.map((snap) => (
              <div
                key={snap.id}
                className="flex items-center justify-between gap-3 p-3.5 rounded-lg bg-[#1b1b22] border border-gray-800/90 hover:border-gray-700 transition-colors"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-gray-100 truncate">
                      {snap.label || snap.id}
                    </span>
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded font-medium uppercase ${
                        snap.status === "restored"
                          ? "bg-green-500/15 text-green-400"
                          : "bg-gray-800 text-gray-400"
                      }`}
                    >
                      {snap.status}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-gray-500">
                    <span>{new Date(snap.created_at).toLocaleString()}</span>
                    <span>{snap.file_count} files</span>
                    <span>{formatBytes(snap.size_bytes)}</span>
                    <span className="font-mono">sha256:{snap.checksum.slice(0, 8)}</span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    onClick={() => handleRestore(snap)}
                    disabled={busyId === snap.id}
                    title="Restore this snapshot"
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-[11px] font-medium bg-gray-800 hover:bg-indigo-600 text-gray-200 hover:text-white disabled:opacity-50 transition-colors"
                  >
                    {busyId === snap.id ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <RotateCcw size={12} />
                    )}
                    Restore
                  </button>
                  <button
                    onClick={() => handleDelete(snap)}
                    disabled={busyId === snap.id}
                    title="Delete snapshot"
                    className="p-1.5 rounded-md text-gray-400 hover:text-red-400 hover:bg-red-950/40 disabled:opacity-50 transition-colors"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
