"use client";
import React, { useState, useEffect } from "react";
import { X, Loader2, Trash2, Eye, EyeOff, GitBranch, Key, Bot, Settings2, AlertTriangle, Cpu, Plus, RefreshCw, Layers, Camera, Brain, Palette, Sun, Moon, Check, BarChart3, Database, History as HistoryIcon, HelpCircle, Wrench } from "lucide-react";
import { Project, ProjectService, ProjectUpdate, MCPServerConfig, MCPDiscoveryResult } from "@/services/projects";
import GraphVisualizer from "@/components/GraphVisualizer";
import AgentMemoryPanel from "@/components/AgentMemoryPanel";
import { applyColorTheme, COLOR_THEME_PRESETS, getSavedTheme, ThemeMode } from "@/lib/theme";

interface ProjectSettingsModalProps {
  isOpen: boolean;
  project: Project;
  onClose: () => void;
  onSaved: (updated: Project) => void;
  workflowId?: string | null;
  isIndexing?: boolean;
  onIndexProject?: () => void;
  onOpenHistory?: () => void;
  onOpenDashboard?: () => void;
  onOpenShortcuts?: () => void;
  onOpenSnapshots?: () => void;
  onHitlAction?: () => void;
}

type Tab = "general" | "appearance" | "tools" | "git" | "ai" | "mcp" | "env" | "pipeline" | "snapshots" | "memory" | "danger";

export const ProjectSettingsModal: React.FC<ProjectSettingsModalProps> = ({
  isOpen,
  project,
  onClose,
  onSaved,
  workflowId,
  isIndexing,
  onIndexProject,
  onOpenHistory,
  onOpenDashboard,
  onOpenShortcuts,
  onOpenSnapshots,
  onHitlAction,
}) => {
  const [tab, setTab] = useState<Tab>("general");

  // General
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description || "");
  const [language, setLanguage] = useState(project.language || "");
  const [framework, setFramework] = useState(project.framework || "");

  // Git
  const [repositoryUrl, setRepositoryUrl] = useState(project.repository_url || "");
  const [defaultBranch, setDefaultBranch] = useState(project.default_branch || "main");
  const [githubToken, setGithubToken] = useState(project.github_token || "");
  const [showToken, setShowToken] = useState(false);

  // AI
  const [llmModel, setLlmModel] = useState(project.llm_model === "gemini-2.5-flash" ? "gemini-3.6-flash" : (project.llm_model || "gemini-3.6-flash"));
  const [systemPrompt, setSystemPrompt] = useState(project.system_prompt || "");

  // MCP Servers
  const [mcpServers, setMcpServers] = useState<MCPServerConfig[]>([]);
  const [isLoadingMcp, setIsLoadingMcp] = useState(false);
  const [isDiscoveringMcp, setIsDiscoveringMcp] = useState(false);
  const [mcpDiscovery, setMcpDiscovery] = useState<MCPDiscoveryResult | null>(null);
  const [newMcpName, setNewMcpName] = useState("");
  const [newMcpUrl, setNewMcpUrl] = useState("");
  const [newMcpKey, setNewMcpKey] = useState("");

  // Env vars
  const [envVars, setEnvVars] = useState<{ key: string; value: string }[]>([]);
  const [isLoadingEnv, setIsLoadingEnv] = useState(false);

  // Danger
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);

  // Shared
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Appearance / Color Theme
  const [themeMode, setThemeMode] = useState<ThemeMode>(() => getSavedTheme().mode);
  const [themeAccent, setThemeAccent] = useState<string>(() => getSavedTheme().accent);

  useEffect(() => {
    const timer = setTimeout(() => {
      setName(project.name);
      setDescription(project.description || "");
      setLanguage(project.language || "");
      setFramework(project.framework || "");
      setRepositoryUrl(project.repository_url || "");
      setDefaultBranch(project.default_branch || "main");
      setGithubToken(project.github_token || "");
      setLlmModel(project.llm_model === "gemini-2.5-flash" ? "gemini-3.6-flash" : (project.llm_model || "gemini-3.6-flash"));
      setSystemPrompt(project.system_prompt || "");
      setError(null);
      setSuccess(null);
      setDeleteConfirm("");
    }, 0);
    return () => clearTimeout(timer);
  }, [project]);

  useEffect(() => {
    if (tab !== "env" || !isOpen) return;
    let active = true;
    const timer = setTimeout(() => {
      if (!active) return;
      setIsLoadingEnv(true);
      ProjectService.getEnvVars(project.id)
        .then((vars) => {
          if (active) setEnvVars(vars.map((e) => ({ key: e.key, value: e.value })));
        })
        .catch(() => {})
        .finally(() => {
          if (active) setIsLoadingEnv(false);
        });
    }, 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [tab, isOpen, project.id]);

  useEffect(() => {
    if (tab !== "mcp" || !isOpen) return;
    let active = true;
    const timer = setTimeout(() => {
      if (!active) return;
      setIsLoadingMcp(true);
      ProjectService.getMcpServers(project.id)
        .then((servers) => {
          if (active) setMcpServers(servers);
        })
        .catch(() => {})
        .finally(() => {
          if (active) setIsLoadingMcp(false);
        });
    }, 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [tab, isOpen, project.id]);

  if (!isOpen) return null;

  const handleSave = async () => {
    if (!name.trim()) return;
    setIsSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const updates: ProjectUpdate = {
        name,
        description,
        language,
        framework,
        repository_url: repositoryUrl || undefined,
        default_branch: defaultBranch || "main",
        github_token: githubToken || undefined,
        llm_model: llmModel,
        system_prompt: systemPrompt || undefined,
      };
      const updated = await ProjectService.updateProject(project.id, updates);
      onSaved(updated);
      setSuccess("Settings saved!");
      setTimeout(() => setSuccess(null), 3000);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleSaveEnv = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await ProjectService.saveEnvVars(project.id, envVars.map((e) => ({ key: e.key, value: e.value })));
      setSuccess("Environment variables saved!");
      setTimeout(() => setSuccess(null), 3000);
    } catch {
      setError("Failed to save environment variables.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleSaveMcp = async () => {
    setIsSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const saved = await ProjectService.saveMcpServers(project.id, mcpServers);
      setMcpServers(saved);
      setSuccess("MCP configuration saved!");
      setTimeout(() => setSuccess(null), 3000);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save MCP configuration.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDiscoverMcp = async () => {
    setIsDiscoveringMcp(true);
    setError(null);
    setSuccess(null);
    try {
      const saved = await ProjectService.saveMcpServers(project.id, mcpServers);
      setMcpServers(saved);
      const result = await ProjectService.discoverMcpTools(project.id);
      setMcpDiscovery(result);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to discover MCP tools.");
    } finally {
      setIsDiscoveringMcp(false);
    }
  };

  const handleDelete = async () => {
    if (deleteConfirm !== project.name) return;
    setIsDeleting(true);
    try {
      await ProjectService.deleteProject(project.id);
      window.location.href = "/projects";
    } catch {
      setError("Failed to delete project.");
      setIsDeleting(false);
    }
  };

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "general", label: "General", icon: <Settings2 size={14} /> },
    { id: "appearance", label: "Color Theme", icon: <Palette size={14} /> },
    { id: "tools", label: "Workspace Tools", icon: <Wrench size={14} /> },
    { id: "git", label: "Git & GitHub", icon: <GitBranch size={14} /> },
    { id: "ai", label: "AI Agent", icon: <Bot size={14} /> },
    { id: "mcp", label: "MCP Tools", icon: <Cpu size={14} /> },
    { id: "env", label: "Environment", icon: <Key size={14} /> },
    { id: "pipeline", label: "Pipeline Graph", icon: <Layers size={14} /> },
    { id: "snapshots", label: "Snapshots", icon: <Camera size={14} /> },
    { id: "memory", label: "Agent Memory", icon: <Brain size={14} /> },
    { id: "danger", label: "Danger Zone", icon: <AlertTriangle size={14} /> },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="bg-[#161616] border border-gray-700/60 rounded-2xl w-full max-w-2xl shadow-2xl overflow-hidden flex flex-col"
        style={{ maxHeight: "90vh" }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <div>
            <h2 className="text-base font-semibold text-white">Project Settings</h2>
            <p className="text-xs text-gray-500 mt-0.5">{project.name}</p>
          </div>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors p-1">
            <X size={18} />
          </button>
        </div>

        {/* Tabs + Content */}
        <div className="flex flex-1 min-h-0 overflow-hidden">
          {/* Sidebar Tabs */}
          <nav className="w-44 shrink-0 border-r border-gray-800 py-3 flex flex-col gap-0.5 px-2">
            {tabs.map((t) => (
              <button
                key={t.id}
                onClick={() => { setTab(t.id); setError(null); setSuccess(null); }}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors text-left ${
                  tab === t.id
                    ? "bg-blue-600/20 text-blue-400"
                    : "text-gray-400 hover:text-gray-200 hover:bg-gray-800/60"
                } ${t.id === "danger" ? "text-red-500 hover:text-red-400 hover:bg-red-900/20 mt-auto" : ""}`}
              >
                {t.icon}
                {t.label}
              </button>
            ))}
          </nav>

          {/* Tab content */}
          <div className="flex-1 overflow-y-auto p-6 flex flex-col gap-4">
            {error && (
              <div className="p-3 rounded-lg bg-red-900/30 border border-red-700/40 text-red-400 text-xs">
                {error}
              </div>
            )}
            {success && (
              <div className="p-3 rounded-lg bg-green-900/30 border border-green-700/40 text-green-400 text-xs">
                {success}
              </div>
            )}

            {/* ── GENERAL ── */}
            {tab === "general" && (
              <>
                <Field label="Project Name">
                  <input type="text" value={name} onChange={(e) => setName(e.target.value)}
                    className={INPUT} placeholder="My Project" />
                </Field>
                <Field label="Description">
                  <textarea value={description} onChange={(e) => setDescription(e.target.value)}
                    className={`${INPUT} resize-none h-20`} placeholder="What does this project do?" />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Language">
                    <select value={language} onChange={(e) => setLanguage(e.target.value)} className={INPUT}>
                      <option value="">Select...</option>
                      <option value="python">Python</option>
                      <option value="typescript">TypeScript</option>
                      <option value="javascript">JavaScript</option>
                      <option value="rust">Rust</option>
                      <option value="go">Go</option>
                      <option value="java">Java</option>
                      <option value="cpp">C++</option>
                    </select>
                  </Field>
                  <Field label="Framework">
                    <select value={framework} onChange={(e) => setFramework(e.target.value)} className={INPUT}>
                      <option value="">None / Other</option>
                      <option value="nextjs">Next.js</option>
                      <option value="react">React</option>
                      <option value="fastapi">FastAPI</option>
                      <option value="django">Django</option>
                      <option value="flask">Flask</option>
                      <option value="express">Express</option>
                      <option value="streamlit">Streamlit</option>
                      <option value="vue">Vue</option>
                    </select>
                  </Field>
                </div>
                <SaveBtn onClick={handleSave} loading={isSaving} />
              </>
            )}

            {/* ── COLOR THEME ── */}
            {tab === "appearance" && (
              <div className="flex flex-col gap-5">
                <div>
                  <h3 className="text-xs font-semibold text-gray-200 mb-1">Display Mode</h3>
                  <p className="text-[11px] text-gray-500 mb-3">
                    Switch between Dark and Light workspace surfaces.
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    {(["dark", "light"] as ThemeMode[]).map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => {
                          setThemeMode(m);
                          applyColorTheme(m, themeAccent);
                        }}
                        className={`flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl border text-xs font-medium transition-all ${
                          themeMode === m
                            ? "border-accent bg-accent/15 text-white"
                            : "border-gray-800 bg-gray-900/60 text-gray-400 hover:border-gray-700 hover:text-gray-200"
                        }`}
                      >
                        {m === "dark" ? <Moon size={14} /> : <Sun size={14} />}
                        {m === "dark" ? "Dark Mode" : "Light Mode"}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold text-gray-200 mb-1">Accent Color Theme</h3>
                  <p className="text-[11px] text-gray-500 mb-3">
                    Choose a preset theme color or pick your own custom accent color.
                  </p>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                    {COLOR_THEME_PRESETS.map((preset) => {
                      const active = themeAccent.toLowerCase() === preset.accent.toLowerCase();
                      return (
                        <button
                          key={preset.id}
                          type="button"
                          onClick={() => {
                            setThemeAccent(preset.accent);
                            applyColorTheme(themeMode, preset.accent);
                          }}
                          className={`flex items-center gap-2.5 px-3 py-2 rounded-xl border text-xs font-medium transition-all ${
                            active
                              ? "border-white/40 bg-gray-800 text-white"
                              : "border-gray-800 bg-gray-900/50 text-gray-300 hover:border-gray-700"
                          }`}
                        >
                          <span
                            className="w-4 h-4 rounded-full shrink-0 flex items-center justify-center"
                            style={{ backgroundColor: preset.accent }}
                          >
                            {active && <Check size={10} className="text-white" />}
                          </span>
                          <span className="truncate">{preset.name}</span>
                        </button>
                      );
                    })}
                  </div>

                  <div className="mt-4 flex items-center justify-between p-3 rounded-xl border border-gray-800 bg-gray-900/50">
                    <div>
                      <div className="text-xs font-medium text-gray-200">Custom Color</div>
                      <div className="text-[11px] text-gray-500 font-mono">{themeAccent}</div>
                    </div>
                    <input
                      type="color"
                      value={themeAccent}
                      onChange={(e) => {
                        const val = e.target.value;
                        setThemeAccent(val);
                        applyColorTheme(themeMode, val);
                      }}
                      className="w-10 h-8 rounded cursor-pointer bg-transparent border-0"
                    />
                  </div>
                </div>
              </div>
            )}

            {/* ── WORKSPACE TOOLS ── */}
            {tab === "tools" && (
              <div className="flex flex-col gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-gray-200 mb-1">Workspace Tools</h3>
                  <p className="text-[11px] text-gray-500">
                    Access analytics, commit history, search indexing, and keyboard shortcuts.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <button
                    type="button"
                    onClick={() => { onClose(); onOpenDashboard?.(); }}
                    className="flex items-center gap-3 p-3 rounded-xl border border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/70 text-left transition-colors"
                  >
                    <div className="p-2 rounded-lg bg-blue-500/15 text-blue-400">
                      <BarChart3 size={16} />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-gray-200">Project Dashboard</div>
                      <div className="text-[11px] text-gray-500">View live files, lines, and test stats</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => { onClose(); onOpenHistory?.(); }}
                    className="flex items-center gap-3 p-3 rounded-xl border border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/70 text-left transition-colors"
                  >
                    <div className="p-2 rounded-lg bg-purple-500/15 text-purple-400">
                      <HistoryIcon size={16} />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-gray-200">Commit History</div>
                      <div className="text-[11px] text-gray-500">Inspect commits &amp; rollback</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    disabled={isIndexing}
                    onClick={() => onIndexProject?.()}
                    className="flex items-center gap-3 p-3 rounded-xl border border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/70 text-left transition-colors disabled:opacity-50"
                  >
                    <div className="p-2 rounded-lg bg-emerald-500/15 text-emerald-400">
                      {isIndexing ? <Loader2 size={16} className="animate-spin" /> : <Database size={16} />}
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-gray-200">
                        {isIndexing ? "Indexing..." : "Rebuild Search Index"}
                      </div>
                      <div className="text-[11px] text-gray-500">Refresh AI semantic embeddings</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => { onClose(); onOpenShortcuts?.(); }}
                    className="flex items-center gap-3 p-3 rounded-xl border border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/70 text-left transition-colors"
                  >
                    <div className="p-2 rounded-lg bg-amber-500/15 text-amber-400">
                      <HelpCircle size={16} />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-gray-200">Keyboard Shortcuts</div>
                      <div className="text-[11px] text-gray-500">View IDE hotkeys (?)</div>
                    </div>
                  </button>
                </div>
              </div>
            )}

            {/* ── GIT ── */}
            {tab === "git" && (
              <>
                <Field label="Repository URL" hint="GitHub HTTPS URL of this project">
                  <input type="url" value={repositoryUrl} onChange={(e) => setRepositoryUrl(e.target.value)}
                    className={INPUT} placeholder="https://github.com/owner/repo" />
                </Field>
                <Field label="Default Branch">
                  <input type="text" value={defaultBranch} onChange={(e) => setDefaultBranch(e.target.value)}
                    className={INPUT} placeholder="main" />
                </Field>
                <Field label="GitHub Personal Access Token (PAT)" hint="Used for git push authentication. Stored securely.">
                  <div className="relative">
                    <input
                      type={showToken ? "text" : "password"}
                      value={githubToken}
                      onChange={(e) => setGithubToken(e.target.value)}
                      className={`${INPUT} pr-10`}
                      placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                    />
                    <button
                      type="button"
                      onClick={() => setShowToken(!showToken)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-300"
                    >
                      {showToken ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  </div>
                  <p className="text-xs text-gray-600 mt-1">
                    Generate a token at <a href="https://github.com/settings/tokens" target="_blank" rel="noopener noreferrer" className="text-blue-400 hover:underline">github.com/settings/tokens</a> with <code className="bg-gray-800 px-1 rounded text-xs">repo</code> scope.
                  </p>
                </Field>
                <SaveBtn onClick={handleSave} loading={isSaving} />
              </>
            )}

            {/* ── AI AGENT ── */}
            {tab === "ai" && (
              <>
                <Field label="AI Model">
                  <select value={llmModel} onChange={(e) => setLlmModel(e.target.value)} className={INPUT}>
                    <option value="mistral-small-latest">Mistral Small (Cloud API - Configured)</option>
                    <option value="codestral-latest">Mistral Codestral (Cloud API)</option>
                    <option value="gpt-4o">OpenAI GPT-4o</option>
                    <option value="gemini-3.6-flash">Google Gemini 3.6 Flash</option>
                    <option value="qwen2.5-coder:1.5b">Qwen 2.5 Coder 1.5B (Ollama Local)</option>
                    <option value="qwen2.5-coder:7b">Qwen 2.5 Coder 7B (Ollama Local)</option>
                    <option value="llama3.1:8b">Llama 3.1 8B (Ollama Local)</option>
                    <option value="deepseek-r1:1.5b">DeepSeek R1 1.5B (Ollama Local)</option>
                  </select>
                </Field>
                <Field label="System Prompt" hint="Custom instructions for the AI agent for this project. Leave blank to use the default.">
                  <textarea
                    value={systemPrompt}
                    onChange={(e) => setSystemPrompt(e.target.value)}
                    className={`${INPUT} resize-none h-40 font-mono text-xs`}
                    placeholder={`You are an expert ${language || "software"} developer working on this project.\nAlways write clean, well-documented code.\n...`}
                  />
                </Field>
                <SaveBtn onClick={handleSave} loading={isSaving} />
              </>
            )}

            {/* ── MCP TOOLS ── */}
            {tab === "mcp" && (
              <div className="flex flex-col gap-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="text-xs font-semibold text-gray-200 mb-1">Model Context Protocol (MCP) Servers</h3>
                    <p className="text-[11px] text-gray-500">
                      Connect HTTP JSON-RPC 2.0 MCP endpoints so the coding agent can discover and invoke external tools during chat runs.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleDiscoverMcp}
                    disabled={isDiscoveringMcp || mcpServers.length === 0}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-gray-700 hover:border-blue-500/60 bg-gray-900 hover:bg-gray-800 text-xs text-gray-200 disabled:opacity-40 transition-colors shrink-0"
                  >
                    {isDiscoveringMcp ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                    Discover Tools
                  </button>
                </div>

                {isLoadingMcp ? (
                  <div className="flex items-center justify-center h-20">
                    <Loader2 size={16} className="animate-spin text-gray-400" />
                  </div>
                ) : mcpServers.length === 0 ? (
                  <div className="p-4 rounded-lg border border-dashed border-gray-800 text-center text-xs text-gray-500">
                    No MCP servers configured for this project yet.
                  </div>
                ) : (
                  <div className="flex flex-col gap-2">
                    {mcpServers.map((srv, idx) => (
                      <div key={srv.id ?? idx} className="flex items-center justify-between p-2.5 rounded-lg border border-gray-800 bg-gray-900/60">
                        <div className="flex flex-col min-w-0 pr-2">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-medium text-gray-200 truncate">{srv.name}</span>
                            {srv.has_api_key && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-gray-800 text-gray-400">API Key</span>
                            )}
                          </div>
                          <span className="text-[10px] text-gray-500 font-mono truncate">{srv.url}</span>
                        </div>
                        <div className="flex items-center gap-3 shrink-0">
                          <label className="relative inline-flex items-center cursor-pointer">
                            <input
                              type="checkbox"
                              checked={srv.enabled}
                              onChange={(e) => {
                                const updated = [...mcpServers];
                                updated[idx] = { ...updated[idx], enabled: e.target.checked };
                                setMcpServers(updated);
                              }}
                              className="sr-only peer"
                            />
                            <div className="w-8 h-4 bg-gray-700 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-3 after:w-3 after:transition-all peer-checked:bg-blue-600"></div>
                          </label>
                          <button
                            onClick={() => setMcpServers(mcpServers.filter((_, i) => i !== idx))}
                            className="text-gray-500 hover:text-red-400 p-1 transition-colors"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="p-3 rounded-lg border border-gray-800 bg-gray-900/40 flex flex-col gap-2">
                  <span className="text-[11px] font-medium text-gray-400">Add New MCP Server</span>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="text"
                      placeholder="Server name (e.g. Linear Issues)"
                      value={newMcpName}
                      onChange={(e) => setNewMcpName(e.target.value)}
                      className={`${INPUT} flex-1`}
                    />
                    <input
                      type="text"
                      placeholder="HTTP endpoint URL (http://...)"
                      value={newMcpUrl}
                      onChange={(e) => setNewMcpUrl(e.target.value)}
                      className={`${INPUT} flex-1`}
                    />
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="password"
                      placeholder="Optional Bearer API key"
                      value={newMcpKey}
                      onChange={(e) => setNewMcpKey(e.target.value)}
                      className={`${INPUT} flex-1`}
                    />
                    <button
                      type="button"
                      onClick={() => {
                        if (!newMcpName.trim() || !newMcpUrl.trim()) return;
                        setMcpServers([
                          ...mcpServers,
                          {
                            name: newMcpName.trim(),
                            url: newMcpUrl.trim(),
                            transport: "http",
                            api_key: newMcpKey.trim() || undefined,
                            enabled: true,
                          },
                        ]);
                        setNewMcpName("");
                        setNewMcpUrl("");
                        setNewMcpKey("");
                      }}
                      className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium flex items-center gap-1 transition-colors shrink-0"
                    >
                      <Plus size={13} />
                      Add
                    </button>
                  </div>
                </div>

                {mcpDiscovery && (
                  <div className="p-3 rounded-lg border border-gray-800 bg-gray-900/50 space-y-2 text-xs">
                    <div className="font-semibold text-gray-300">Discovery Results</div>
                    {mcpDiscovery.servers.map((s) => (
                      <div key={s.id} className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="text-gray-300 truncate">{s.name}</span>
                        {s.connected ? (
                          <span className="text-green-400 shrink-0">Connected ({s.tool_count} tools)</span>
                        ) : (
                          <span className="text-red-400 truncate">{s.error || "Failed"}</span>
                        )}
                      </div>
                    ))}
                    {mcpDiscovery.tools.length > 0 && (
                      <div className="pt-2 border-t border-gray-800 space-y-1 max-h-32 overflow-y-auto">
                        {mcpDiscovery.tools.map((t) => (
                          <div key={`${t.server_id}-${t.name}`} className="text-[11px] text-gray-400">
                            <span className="font-mono text-blue-400">{t.name}</span>
                            {t.description && <span> — {t.description}</span>}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <SaveBtn onClick={handleSaveMcp} loading={isSaving} label="Save MCP Configuration" />
              </div>
            )}

            {/* ── ENV VARS ── */}
            {tab === "env" && (
              <>
                <p className="text-xs text-gray-500">Environment variables are stored server-side and injected at runtime. They are never committed to Git.</p>
                {isLoadingEnv ? (
                  <div className="flex items-center justify-center h-20">
                    <Loader2 size={16} className="animate-spin text-gray-400" />
                  </div>
                ) : (
                  <div className="flex flex-col gap-2">
                    {envVars.map((v, i) => (
                      <div key={i} className="flex gap-2 items-center">
                        <input
                          type="text"
                          value={v.key}
                          onChange={(e) => setEnvVars(envVars.map((x, j) => j === i ? { ...x, key: e.target.value } : x))}
                          placeholder="KEY"
                          className={`${INPUT} flex-1 font-mono text-xs`}
                        />
                        <input
                          type="text"
                          value={v.value}
                          onChange={(e) => setEnvVars(envVars.map((x, j) => j === i ? { ...x, value: e.target.value } : x))}
                          placeholder="value"
                          className={`${INPUT} flex-[2] font-mono text-xs`}
                        />
                        <button
                          onClick={() => setEnvVars(envVars.filter((_, j) => j !== i))}
                          className="p-2 text-gray-600 hover:text-red-400 transition-colors shrink-0"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}
                    <button
                      onClick={() => setEnvVars([...envVars, { key: "", value: "" }])}
                      className="text-xs text-blue-400 hover:underline text-left mt-1"
                    >
                      + Add variable
                    </button>
                  </div>
                )}
                <SaveBtn onClick={handleSaveEnv} loading={isSaving} label="Save Variables" />
              </>
            )}

            {/* ── PIPELINE GRAPH ── */}
            {tab === "pipeline" && (
              <div className="flex flex-col gap-3">
                <GraphVisualizer
                  workflowId={workflowId ?? null}
                  heightClass="h-[360px]"
                  onHitlAction={onHitlAction}
                />
              </div>
            )}

            {/* ── SNAPSHOTS ── */}
            {tab === "snapshots" && (
              <div className="flex flex-col gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-gray-200 mb-1">Workspace Snapshots</h3>
                  <p className="text-[11px] text-gray-500">
                    Create point-in-time archives of your project workspace and restore or delete previous snapshots.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    onOpenSnapshots?.();
                  }}
                  className="self-start inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition-colors"
                >
                  <Camera size={14} />
                  Manage Workspace Snapshots
                </button>
              </div>
            )}

            {/* ── AGENT MEMORY ── */}
            {tab === "memory" && (
              <div className="h-[400px] rounded-xl overflow-hidden border border-gray-800">
                <AgentMemoryPanel projectId={project.id} />
              </div>
            )}

            {/* ── DANGER ZONE ── */}
            {tab === "danger" && (
              <div className="flex flex-col gap-4">
                <div className="border border-red-700/40 rounded-xl p-4 bg-red-900/10">
                  <h3 className="text-sm font-semibold text-red-400 flex items-center gap-2 mb-2">
                    <AlertTriangle size={15} />
                    Delete Project
                  </h3>
                  <p className="text-xs text-gray-400 mb-3">
                    This will permanently delete <span className="font-semibold text-white">{project.name}</span> including all files, chats, and settings. <span className="text-red-400">This cannot be undone.</span>
                  </p>
                  <p className="text-xs text-gray-500 mb-2">
                    Type <span className="font-mono text-white bg-gray-800 px-1.5 py-0.5 rounded">{project.name}</span> to confirm:
                  </p>
                  <input
                    type="text"
                    value={deleteConfirm}
                    onChange={(e) => setDeleteConfirm(e.target.value)}
                    className={`${INPUT} mb-3`}
                    placeholder={project.name}
                  />
                  <button
                    onClick={handleDelete}
                    disabled={deleteConfirm !== project.name || isDeleting}
                    className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    {isDeleting ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                    Delete Project Forever
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

const INPUT = "w-full px-3 py-2 rounded-lg border border-gray-700 bg-gray-900 text-gray-100 text-xs focus:ring-1 focus:ring-blue-500 focus:border-blue-500 outline-none transition-colors placeholder-gray-600";

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-xs font-medium text-gray-300">{label}</label>
      {hint && <p className="text-[11px] text-gray-600 -mt-0.5">{hint}</p>}
      {children}
    </div>
  );
}

function SaveBtn({ onClick, loading, label = "Save Changes" }: { onClick: () => void; loading: boolean; label?: string }) {
  return (
    <button
      onClick={onClick}
      disabled={loading}
      className="self-start mt-2 flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium transition-colors disabled:opacity-50"
    >
      {loading && <Loader2 size={13} className="animate-spin" />}
      {label}
    </button>
  );
}