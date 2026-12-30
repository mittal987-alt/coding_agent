"use client";
import { apiBaseUrl, authFetch } from "@/lib/api";

import React, { useEffect, useState, useCallback } from "react";
import { Brain, Loader2, Database, Trash2, ArrowRight, Plus, RefreshCw } from "lucide-react";

type MemoryItem = {
  id: string;
  content: string;
  created_at: string;
  metadata?: Record<string, unknown>;
};

export default function AgentMemoryPanel({ projectId }: { projectId: string }) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isAdding, setIsAdding] = useState(false);
  const [newMemory, setNewMemory] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadMemory = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await authFetch(`${apiBaseUrl}/memory/session/${projectId}`);
      const data = await res.json();
      if (Array.isArray(data)) {
        setMemories(data);
      } else if (data && data.success && Array.isArray(data.data)) {
        setMemories(data.data);
      } else {
        setMemories([]);
      }
    } catch (err: unknown) {
      console.error("Failed to load memory:", err);
      setError("Could not load agent memory.");
    } finally {
      setIsLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadMemory();
    }, 0);
    return () => clearTimeout(timer);
  }, [loadMemory]);

  const addMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    const content = newMemory.trim();
    if (!content) return;
    setIsAdding(true);
    setError(null);
    try {
      const res = await authFetch(`${apiBaseUrl}/memory/session/${projectId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
      });
      const data = await res.json();
      if (data?.success && data?.data) {
        setMemories((prev) => [data.data, ...prev]);
        setNewMemory("");
      }
    } catch (err: unknown) {
      console.error(err);
      setError("Failed to save memory.");
    } finally {
      setIsAdding(false);
    }
  };

  const deleteMemory = async (id: string) => {
    try {
      await authFetch(`${apiBaseUrl}/memory/session/${projectId}/${id}`, {
        method: "DELETE",
      });
      setMemories((prev) => prev.filter((m) => m.id !== id));
    } catch (err: unknown) {
      console.error(err);
      setError("Failed to delete memory.");
    }
  };

  const clearMemory = async () => {
    if (!confirm("Are you sure you want to clear the agent's memory for this project?")) return;
    setIsLoading(true);
    try {
      await authFetch(`${apiBaseUrl}/memory/session/${projectId}`, {
        method: "DELETE",
      });
      setMemories([]);
    } catch (err: unknown) {
      console.error(err);
      setError("Failed to clear memory.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-[#1e1e1e] text-gray-200">
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-800 shrink-0">
        <div className="flex items-center gap-2 text-sm font-medium text-gray-200">
          <Database size={15} className="text-pink-400" />
          Agent Memory
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadMemory}
            title="Refresh"
            className="p-1 rounded text-gray-400 hover:text-white hover:bg-gray-800 transition-colors"
          >
            <RefreshCw size={13} />
          </button>
          {memories.length > 0 && (
            <button
              onClick={clearMemory}
              className="text-[10px] uppercase font-bold tracking-wider text-gray-400 hover:text-red-400 transition-colors px-2 py-1 rounded bg-gray-800 hover:bg-red-950"
            >
              Clear
            </button>
          )}
        </div>
      </div>

      <form onSubmit={addMemory} className="flex items-center gap-2 px-4 py-2.5 border-b border-gray-800/80 bg-[#18181b]">
        <input
          type="text"
          value={newMemory}
          onChange={(e) => setNewMemory(e.target.value)}
          placeholder="Add a persistent note or rule for the agent..."
          className="flex-1 bg-[#252526] border border-gray-700/60 rounded-md px-2.5 py-1.5 text-xs text-gray-100 placeholder-gray-500 focus:outline-none focus:border-pink-500/70"
        />
        <button
          type="submit"
          disabled={isAdding || !newMemory.trim()}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium bg-pink-600 hover:bg-pink-500 disabled:opacity-40 text-white transition-colors"
        >
          {isAdding ? <Loader2 size={12} className="animate-spin" /> : <Plus size={12} />}
          Add
        </button>
      </form>

      {isLoading ? (
        <div className="flex flex-col items-center justify-center flex-1 text-gray-500 gap-3 py-12">
          <Loader2 size={24} className="animate-spin text-blue-400" />
          <span className="text-sm">Recalling memories...</span>
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center flex-1 text-gray-500 gap-2 p-6 text-center">
          <Brain size={32} className="text-red-400 opacity-50 mb-2" />
          <span className="text-sm text-red-400">{error}</span>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto p-4">
          {memories.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center text-gray-500 gap-3 max-w-[240px] mx-auto py-10">
              <Brain size={40} className="text-gray-700 mb-2" />
              <p className="text-sm">The agent hasn&apos;t learned anything about this project yet.</p>
              <p className="text-xs text-gray-600">
                Add notes above or context discovered during tasks will appear here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {memories.map((mem) => (
                <div key={mem.id} className="p-3 bg-[#252526] border border-gray-700/50 rounded-lg group">
                  <div className="flex items-center justify-between gap-2 mb-1.5 text-xs text-gray-500">
                    <div className="flex items-center gap-2">
                      <ArrowRight size={12} className="text-pink-400" />
                      <span className="font-mono">{new Date(mem.created_at).toLocaleString()}</span>
                    </div>
                    <button
                      onClick={() => deleteMemory(mem.id)}
                      title="Delete memory"
                      className="opacity-0 group-hover:opacity-100 p-1 rounded text-gray-500 hover:text-red-400 hover:bg-red-950/40 transition-all"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                  <div className="text-sm text-gray-300 leading-relaxed whitespace-pre-wrap">
                    {mem.content}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
