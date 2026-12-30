"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Plus,
  LayoutGrid,
  Loader2,
  FolderGit2,
  Trash2,
  ArrowUpRight,
  Sparkles,
  Layers,
  Search,
  Clock3,
  Code2,
  ChevronDown,
  Bot,
  LogOut,
  User as UserIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AuthUser, clearAuthSession, getAuthToken, getAuthUser } from "@/lib/auth";

import {
  ProjectService,
  Project,
  ProjectCreate,
} from "@/services/projects";

import { CreateProjectModal } from "@/components/CreateProjectModal";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const router = useRouter();
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [viewMode, setViewMode] = useState<"grid" | "compact">("grid");

  /* =========================================================
     FETCH PROJECTS
  ========================================================= */

  const fetchProjects = async () => {
    setIsLoading(true);

    try {
      const data = await ProjectService.getProjects();
      setProjects(data);
    } catch (error) {
      console.error("Failed to fetch projects:", error);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    const timer = setTimeout(() => {
      setCurrentUser(getAuthUser());
      fetchProjects();
    }, 0);
    return () => clearTimeout(timer);
  }, [router]);

  const handleLogout = () => {
    clearAuthSession();
    router.push("/login");
  };

  /* =========================================================
     CREATE PROJECT
  ========================================================= */

  const handleCreateProject = async (data: ProjectCreate) => {
    try {
      await ProjectService.createProject(data);
      await fetchProjects();
      setIsModalOpen(false);
    } catch (error) {
      console.error("Failed to create project:", error);
      alert("Failed to create workspace.");
    }
  };

  /* =========================================================
     DELETE PROJECT
  ========================================================= */

  const handleDeleteProject = async (projectId: string) => {
    if (deletingId === projectId) return;

    const confirmed = window.confirm(
      "Delete this workspace? This will permanently remove its files and vector memory."
    );

    if (!confirmed) return;

    setDeletingId(projectId);

    const previousProjects = projects;

    setProjects((prev) =>
      prev.filter((project) => project.id !== projectId)
    );

    try {
      await ProjectService.deleteProject(projectId);
      await fetchProjects();
    } catch (error: unknown) {
      const status = (error as { response?: { status?: number } })?.response?.status;
      if (status === 404) {
        return;
      }

      setProjects(previousProjects);

      alert("Failed to delete workspace.");
    } finally {
      setDeletingId(null);
    }
  };

  /* =========================================================
     SEARCH
  ========================================================= */

  const filteredProjects = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    if (!query) {
      return projects;
    }

    return projects.filter((project) => {
      return (
        project.name.toLowerCase().includes(query) ||
        project.description?.toLowerCase().includes(query) ||
        project.language?.toLowerCase().includes(query) ||
        project.framework?.toLowerCase().includes(query)
      );
    });
  }, [projects, searchQuery]);

  const totalProjects = projects.length;

  /* =========================================================
     UI
  ========================================================= */

  return (
    <div className="min-h-screen overflow-hidden bg-[#f5f5f7] text-[#111118]">

      {/* =====================================================
          BACKGROUND
      ===================================================== */}

      <div className="pointer-events-none fixed inset-0 overflow-hidden">

        <div
          className="absolute inset-0 opacity-[0.012]"
          style={{
            backgroundImage:
              "linear-gradient(#6366f1 1px, transparent 1px), linear-gradient(90deg, #6366f1 1px, transparent 1px)",
            backgroundSize: "48px 48px",
          }}
        />

      </div>

      {/* =====================================================
          NAVBAR
      ===================================================== */}

      <header className="sticky top-0 z-50 border-b border-[#e5e5ea] bg-[#f8f8fa]/95 backdrop-blur-xl">

        <div className="mx-auto flex h-[68px] max-w-6xl items-center justify-between px-6 sm:px-8">

          {/* Logo */}

          <Link
            href="/"
            className="group flex items-center gap-3"
          >

            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#19191f] text-indigo-400 transition-colors group-hover:bg-indigo-600">
              <Bot size={18} />
            </div>

            <div className="flex items-center">

              <span className="text-[16px] font-bold tracking-[-0.02em]">
                CodeVerse
              </span>

              <span className="mx-2 text-gray-300">
                /
              </span>

              <span className="text-sm font-medium text-gray-400">
                Workspaces
              </span>

            </div>

          </Link>

          {/* Right */}

          <div className="flex items-center gap-3">

            <div className="hidden items-center gap-2 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-500 shadow-sm sm:flex">

              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />

              Agents Ready

            </div>

            {currentUser && (
              <div className="hidden items-center gap-2 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 shadow-sm sm:flex">
                <UserIcon size={13} className="text-indigo-500" />
                <span className="max-w-[140px] truncate">{currentUser.name || currentUser.email}</span>
              </div>
            )}

            <button
              onClick={handleLogout}
              title="Sign Out"
              className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs font-medium text-gray-600 transition-colors hover:bg-gray-50 hover:text-gray-950"
            >
              <LogOut size={14} />
              <span className="hidden sm:inline">Sign Out</span>
            </button>

            <button
              onClick={() => setIsModalOpen(true)}
              className="flex items-center gap-2 rounded-lg bg-[#19191f] px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-indigo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
            >

              <Plus size={16} />

              <span>
                New Project
              </span>

            </button>

          </div>

        </div>

      </header>

      {/* =====================================================
          MAIN
      ===================================================== */}

      <main className="relative z-10 mx-auto max-w-6xl px-6 py-10 sm:px-8 lg:py-12">

        {/* ===================================================
            PAGE HEADER
        =================================================== */}

        <section className="mb-9 px-0.5">

          <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">

            <div>

              {/* Badge */}

              <div className="mb-3 inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-indigo-600">

                <Sparkles size={13} />

                Autonomous Development

              </div>

              <h1 className="text-4xl font-extrabold tracking-[-0.055em] text-gray-950 sm:text-5xl">

                Your Workspaces

              </h1>

              <p className="mt-3 max-w-2xl text-sm leading-6 text-gray-500 sm:text-base">

                Connect your repositories and let CodeVerse agents
                understand, build, debug, test, and improve your codebase.

              </p>

            </div>

            {/* Active workspace */}

            <div className="flex min-w-[184px] items-center gap-3 rounded-2xl border border-gray-200/90 bg-white px-4 py-3.5 shadow-[0_12px_30px_-20px_rgba(17,17,24,0.35)] transition hover:-translate-y-0.5 hover:shadow-lg">

              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">

                <Layers size={17} />

              </div>

              <div>

                <div className="text-[11px] font-medium text-gray-400">
                  Active Workspaces
                </div>

                <div className="text-lg font-bold text-gray-950">
                  {totalProjects}
                </div>

              </div>

            </div>

          </div>

        </section>

        {/* ===================================================
            SEARCH + FILTER BAR
        =================================================== */}

        <section className="mb-8 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">

          {/* Search */}

          <div className="relative w-full sm:max-w-md">

            <Search
              size={17}
              className="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400"
            />

            <input
              type="text"
              value={searchQuery}
              onChange={(event) =>
                setSearchQuery(event.target.value)
              }
              placeholder="Search workspaces..."
              className="h-12 w-full rounded-xl border border-gray-200/90 bg-white pl-10 pr-4 text-sm text-gray-900 outline-none shadow-[0_8px_24px_-20px_rgba(17,17,24,0.45)] transition placeholder:text-gray-400 hover:border-gray-300 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10"
            />

          </div>

          {/* Controls */}

          <div className="flex items-center gap-2">

            <button
              className="flex h-12 items-center gap-2 rounded-xl border border-gray-200/90 bg-white px-4 text-xs font-semibold text-gray-600 shadow-[0_8px_24px_-20px_rgba(17,17,24,0.45)] transition hover:border-indigo-200 hover:text-indigo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/30"
            >

              <Layers size={14} />

              All Projects

              <ChevronDown size={13} />

            </button>

            <button
              onClick={() =>
                setViewMode(
                  viewMode === "grid"
                    ? "compact"
                    : "grid"
                )
              }
              className="flex h-12 items-center gap-2 rounded-xl border border-gray-200/90 bg-white px-4 text-xs font-semibold text-gray-600 shadow-[0_8px_24px_-20px_rgba(17,17,24,0.45)] transition hover:border-indigo-200 hover:text-indigo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/30"
            >

              <LayoutGrid size={14} />

              {viewMode === "grid"
                ? "Grid"
                : "Compact"}

            </button>

          </div>

        </section>

        {/* ===================================================
            LOADING
        =================================================== */}

        {isLoading && (

          <div className="flex flex-col items-center justify-center py-32">

            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">

              <Loader2
                size={22}
                className="animate-spin"
              />

            </div>

            <p className="mt-4 text-sm font-medium text-gray-600">
              Loading your workspaces...
            </p>

            <p className="mt-1 text-xs text-gray-400">
              Preparing your development environment
            </p>

          </div>

        )}

        {/* ===================================================
            EMPTY STATE
        =================================================== */}

        {!isLoading && projects.length === 0 && (

          <div className="relative overflow-hidden rounded-3xl border border-gray-200 bg-white px-6 py-20 text-center shadow-sm">

            <div className="absolute left-1/2 top-0 h-40 w-72 -translate-x-1/2 rounded-full bg-indigo-500/10 blur-[80px]" />

            <div className="relative">

              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">

                <FolderGit2 size={28} />

              </div>

              <h3 className="mt-6 text-xl font-bold text-gray-950">
                No workspaces yet
              </h3>

              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-gray-500">

                Connect your first repository and let CodeVerse
                create an autonomous development environment for it.

              </p>

              <button
                onClick={() => setIsModalOpen(true)}
                className="mt-7 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition hover:-translate-y-0.5 hover:bg-indigo-700"
              >

                <Plus size={16} />

                Create Workspace

              </button>

            </div>

          </div>

        )}

        {/* ===================================================
            NO SEARCH RESULTS
        =================================================== */}

        {!isLoading &&
          projects.length > 0 &&
          filteredProjects.length === 0 && (

            <div className="rounded-2xl border border-gray-200 bg-white px-6 py-16 text-center shadow-sm">

              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-gray-100 text-gray-500">

                <Search size={21} />

              </div>

              <h3 className="mt-4 text-base font-bold">
                No matching workspaces
              </h3>

              <p className="mt-1 text-sm text-gray-500">
                Try searching with a different project name or technology.
              </p>

            </div>

          )}

        {/* ===================================================
            PROJECT GRID
        =================================================== */}

        {!isLoading &&
          filteredProjects.length > 0 && (

            <div
              className={
                viewMode === "grid"
                  ? "grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3"
                  : "grid grid-cols-1 gap-3"
              }
            >

              {filteredProjects.map((project, index) => (

                <div
                  key={project.id}
                  style={{ animationDelay: `${index * 70}ms` }}
                  className={`group animate-fade-in-up relative flex min-h-[232px] flex-col overflow-hidden rounded-[10px] border border-[#dedee5] bg-[#fbfbfc] shadow-[0_1px_2px_rgba(17,17,24,0.04)] transition duration-200 hover:border-indigo-300 hover:bg-white hover:shadow-[0_8px_24px_rgba(17,17,24,0.08)] ${
                    viewMode === "grid"
                      ? "p-4"
                      : "p-4"
                  }`}
                >

                  {/* Top gradient */}

                  <div className="absolute inset-x-0 top-0 h-px bg-transparent transition-colors group-hover:bg-indigo-500" />

                  {/* Card */}

                  <div>

                    {/* Top row */}

                    <div className="flex items-center justify-between">

                      <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#eef0ff] text-indigo-600 transition-colors group-hover:bg-indigo-100">

                        <FolderGit2 size={17} />

                      </div>

                      <span className="rounded-md border border-gray-200 bg-gray-50 px-2 py-1 font-mono text-[10px] text-gray-400">

                        {project.id.slice(0, 8)}

                      </span>

                    </div>

                    {/* Project name */}

                    <h3 className="mt-4 truncate text-[16px] font-semibold tracking-[-0.015em] text-gray-950 transition group-hover:text-indigo-600">

                      {project.name}

                    </h3>

                    {/* Description */}

                    <p className="mt-1.5 line-clamp-2 min-h-[32px] text-xs leading-4.5 text-gray-500">

                      {project.description ||
                        "No description provided for this codebase workspace."}

                    </p>

                    {/* Metadata */}

                    <div className="mt-3 flex min-h-5 flex-wrap gap-1.5">

                      {project.language && (

                        <span className="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-gray-50 px-1.5 py-0.5 text-[10px] font-medium text-gray-600">

                          <Code2 size={11} />

                          {project.language}

                        </span>

                      )}

                      {project.framework && (

                        <span className="rounded-md border border-gray-200 bg-gray-50 px-1.5 py-0.5 text-[10px] font-medium text-gray-600">

                          {project.framework}

                        </span>

                      )}

                    </div>

                    {/* Agent status */}

                    <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-100 bg-emerald-50/50 px-2.5 py-1.5">

                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />

                      <span className="text-[10px] font-semibold text-emerald-700">

                        AI agents ready

                      </span>

                    </div>

                  </div>

                  {/* Footer */}

                  <div className="mt-3 flex items-center justify-between border-t border-gray-100 pt-3">

                    <Link
                      href={`/projects/${project.id}`}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-600 transition hover:text-indigo-600"
                    >

                      Open workspace

                      <ArrowUpRight
                        size={14}
                        className="transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                      />

                    </Link>

                    <div className="flex items-center gap-1">

                      <span className="mr-2 hidden items-center gap-1 text-[10px] text-gray-400 sm:flex">

                        <Clock3 size={11} />

                        Active

                      </span>

                      <button
                        onClick={() =>
                          handleDeleteProject(project.id)
                        }
                        disabled={
                          deletingId === project.id
                        }
                        className="rounded-lg p-2 text-gray-400 transition hover:bg-red-50 hover:text-red-500"
                        title="Delete workspace"
                      >

                        {deletingId === project.id ? (

                          <Loader2
                            size={14}
                            className="animate-spin"
                          />

                        ) : (

                          <Trash2 size={14} />

                        )}

                      </button>

                    </div>

                  </div>

                </div>

              ))}

            </div>

          )}

        {/* ===================================================
            BOTTOM INFO
        =================================================== */}

        {!isLoading && projects.length > 0 && (

          <div className="mt-8 flex flex-col items-center justify-between gap-3 rounded-2xl border border-indigo-100 bg-indigo-50/50 px-5 py-4 sm:flex-row">

            <div className="flex items-center gap-3">

              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-indigo-600 shadow-sm">

                <Bot size={15} />

              </div>

              <div>

                <p className="text-xs font-semibold text-indigo-950">
                  CodeVerse agents are ready.
                </p>

                <p className="text-[11px] text-indigo-700/60">
                  Select a workspace to start coding with AI.
                </p>

              </div>

            </div>

            {currentUser && (
              <div className="hidden items-center gap-2 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 shadow-sm sm:flex">
                <UserIcon size={13} className="text-indigo-500" />
                <span className="max-w-[140px] truncate">{currentUser.name || currentUser.email}</span>
              </div>
            )}

            <button
              onClick={handleLogout}
              title="Sign Out"
              className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs font-medium text-gray-600 transition-colors hover:bg-gray-50 hover:text-gray-950"
            >
              <LogOut size={14} />
              <span className="hidden sm:inline">Sign Out</span>
            </button>

            <button
              onClick={() => setIsModalOpen(true)}
              className="text-xs font-semibold text-indigo-600 transition hover:text-indigo-800"
            >
              + Create another workspace
            </button>

          </div>

        )}

      </main>

      {/* =====================================================
          MODAL
      ===================================================== */}

      <CreateProjectModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSubmit={handleCreateProject}
      />

    </div>
  );
}
