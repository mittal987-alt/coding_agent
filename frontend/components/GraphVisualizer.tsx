"use client";

/**
 * GraphVisualizer — Interactive React Flow LangGraph execution pipeline visualizer.
 *
 * Subscribes to the backend SSE stream for the active workflow and
 * animates node & edge status transitions in real time:
 *   idle → running → completed | failed | interrupted
 *
 * When a HITL interrupt fires, an approval dialog is shown inline.
 * The operator can approve (resume) or reject (abort) via the HITL REST API.
 */

import React, { memo, useMemo, useState } from "react";
import {
  ReactFlow,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Handle,
  Position,
  MarkerType,
  type Node,
  type Edge,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Play,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Layers,
  ShieldAlert,
  Wifi,
  WifiOff,
  RotateCcw,
} from "lucide-react";
import { useWorkflowStream, sendHitlAction } from "@/services/workflowStream";

// ------------------------------------------------------------------
// Types (re-exported for consumers)
// ------------------------------------------------------------------

export type AgentNodeStatus = "idle" | "running" | "completed" | "failed" | "interrupted";

export interface LangGraphNode {
  id: string;
  name: string;
  role: string;
  status: AgentNodeStatus;
  details?: string;
}

// ------------------------------------------------------------------
// Props
// ------------------------------------------------------------------

interface GraphVisualizerProps {
  /**
   * Active workflow ID to subscribe to.
   * When null/undefined the visualizer shows the static idle pipeline.
   */
  workflowId?: string | null;
  /**
   * Static node overrides — used in Storybook / testing without a live stream.
   * Ignored when workflowId is provided.
   */
  staticNodes?: LangGraphNode[];
  /** Called after a successful HITL approve or reject action. */
  onHitlAction?: (workflowId: string, action: "approve" | "reject") => void;
  /** Optional height class for the React Flow canvas. */
  heightClass?: string;
}

// ------------------------------------------------------------------
// Graph Topology (positions & directed edges)
// ------------------------------------------------------------------

const NODE_POSITIONS: Record<string, { x: number; y: number }> = {
  supervisor: { x: 20,  y: 120 },
  planner:    { x: 260, y: 20  },
  repository: { x: 500, y: 20  },
  retriever:  { x: 740, y: 20  },
  coder:      { x: 260, y: 150 },
  reviewer:   { x: 500, y: 150 },
  terminal:   { x: 740, y: 150 },
  tester:     { x: 980, y: 150 },
  evaluator:  { x: 740, y: 280 },
  git:        { x: 500, y: 280 },
  memory:     { x: 260, y: 280 },
  responder:  { x: 20,  y: 280 },
};

const PIPELINE_EDGE_DEFS: Array<{
  id: string;
  source: string;
  target: string;
  label?: string;
  dashed?: boolean;
}> = [
  { id: "e-sup-plan",  source: "supervisor", target: "planner" },
  { id: "e-plan-repo", source: "planner",    target: "repository" },
  { id: "e-repo-ret",  source: "repository", target: "retriever" },
  { id: "e-ret-cod",   source: "retriever",  target: "coder" },
  { id: "e-sup-cod",   source: "supervisor", target: "coder", dashed: true },
  { id: "e-cod-rev",   source: "coder",      target: "reviewer" },
  { id: "e-rev-term",  source: "reviewer",   target: "terminal" },
  { id: "e-term-test", source: "terminal",   target: "tester" },
  { id: "e-test-eval", source: "tester",     target: "evaluator" },
  { id: "e-eval-cod",  source: "evaluator",  target: "coder", label: "retry", dashed: true },
  { id: "e-eval-git",  source: "evaluator",  target: "git" },
  { id: "e-git-mem",   source: "git",        target: "memory" },
  { id: "e-mem-resp",  source: "memory",     target: "responder" },
];

// ------------------------------------------------------------------
// Status helpers
// ------------------------------------------------------------------

function NodeStatusIcon({ status }: { status: AgentNodeStatus }) {
  switch (status) {
    case "running":
      return <RefreshCw className="animate-spin text-blue-400" size={13} />;
    case "completed":
      return <CheckCircle2 className="text-green-400" size={13} />;
    case "interrupted":
      return <ShieldAlert className="text-amber-400" size={13} />;
    case "failed":
      return <AlertCircle className="text-red-400" size={13} />;
    default:
      return <Play className="text-gray-500" size={12} />;
  }
}

function nodeCardClass(status: AgentNodeStatus, selected?: boolean): string {
  const base =
    "w-[190px] flex flex-col p-3 rounded-lg border transition-all duration-300 backdrop-blur-sm ";
  const ring = selected ? " ring-2 ring-indigo-400/80 " : " ";
  switch (status) {
    case "running":
      return (
        base +
        ring +
        "bg-blue-950/80 border-blue-500/80 shadow-lg shadow-blue-950/50 text-blue-100"
      );
    case "completed":
      return base + ring + "bg-green-950/60 border-green-700/60 text-green-200";
    case "failed":
      return base + ring + "bg-red-950/70 border-red-700/70 text-red-200";
    case "interrupted":
      return base + ring + "bg-amber-950/70 border-amber-500/70 text-amber-200";
    default:
      return base + ring + "bg-[#1a1a22]/90 border-gray-800 text-gray-300";
  }
}

function minimapNodeColor(node: Node<PipelineNodeData>): string {
  switch (node.data?.status) {
    case "running":
      return "#3b82f6";
    case "completed":
      return "#22c55e";
    case "failed":
      return "#ef4444";
    case "interrupted":
      return "#f59e0b";
    default:
      return "#3f3f46";
  }
}

// ------------------------------------------------------------------
// Custom React Flow Node
// ------------------------------------------------------------------

type PipelineNodeData = LangGraphNode & Record<string, unknown>;

const PipelineNode = memo(function PipelineNode({
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  return (
    <div className={nodeCardClass(data.status, selected)}>
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-gray-500 !border-gray-900"
      />
      <div className="flex items-center justify-between gap-2 mb-1">
        <span className="text-xs font-bold truncate">{data.name}</span>
        <NodeStatusIcon status={data.status} />
      </div>
      <span className="text-[11px] text-gray-400 truncate">{data.role}</span>
      {data.details && (
        <span className="mt-1.5 text-[10px] text-gray-400/90 line-clamp-2 leading-tight">
          {data.details}
        </span>
      )}
      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-gray-500 !border-gray-900"
      />
    </div>
  );
});

const nodeTypes = {
  pipelineNode: PipelineNode,
};

// ------------------------------------------------------------------
// HITL Approval Dialog (inline)
// ------------------------------------------------------------------

interface HitlDialogProps {
  workflowId: string;
  nodeId: string;
  onComplete: (action: "approve" | "reject") => void;
}

function HitlApprovalDialog({ workflowId, nodeId, onComplete }: HitlDialogProps) {
  const [comment, setComment] = useState("");
  const [loading, setLoading] = useState<"approve" | "reject" | null>(null);
  const [result, setResult] = useState<string | null>(null);

  async function handleAction(action: "approve" | "reject") {
    setLoading(action);
    const res = await sendHitlAction(workflowId, action, comment);
    setResult(res.message);
    setLoading(null);
    if (res.success) {
      setTimeout(() => onComplete(action), 800);
    }
  }

  return (
    <div className="p-3 rounded-lg bg-amber-950/60 border border-amber-600/50 text-xs text-amber-100 space-y-2">
      <p className="font-semibold flex items-center gap-1.5">
        <ShieldAlert size={12} />
        HITL Approval Required — node: <code className="font-mono">{nodeId}</code>
      </p>
      <p className="text-amber-300/80">
        The agent wants to execute a potentially destructive operation.
        Review the planned action before proceeding.
      </p>
      <textarea
        className="w-full text-[11px] bg-black/30 border border-amber-700/40 rounded p-1.5
                   text-amber-100 placeholder-amber-600/60 resize-none focus:outline-none"
        rows={2}
        placeholder="Optional comment / review note…"
        value={comment}
        onChange={(e) => setComment(e.target.value)}
      />
      {result && (
        <p className="text-green-400 text-[11px]">{result}</p>
      )}
      <div className="flex gap-2">
        <button
          id={`hitl-approve-${workflowId}`}
          disabled={loading !== null}
          onClick={() => handleAction("approve")}
          className="flex-1 py-1 rounded text-[11px] font-semibold bg-green-600 hover:bg-green-500
                     disabled:opacity-50 disabled:cursor-not-allowed transition-all text-white"
        >
          {loading === "approve" ? "Approving…" : "✓ Approve & Resume"}
        </button>
        <button
          id={`hitl-reject-${workflowId}`}
          disabled={loading !== null}
          onClick={() => handleAction("reject")}
          className="flex-1 py-1 rounded text-[11px] font-semibold bg-red-700 hover:bg-red-600
                     disabled:opacity-50 disabled:cursor-not-allowed transition-all text-white"
        >
          {loading === "reject" ? "Rejecting…" : "✗ Reject & Abort"}
        </button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------
// Main component
// ------------------------------------------------------------------

export default function GraphVisualizer({
  workflowId,
  staticNodes,
  onHitlAction,
  heightClass = "h-[440px]",
}: GraphVisualizerProps) {
  const {
    nodes: liveNodes,
    hitlPending,
    hitlNodeId,
    error,
    connected,
    reset,
  } = useWorkflowStream(workflowId ?? null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // Use live nodes when a workflowId is provided, otherwise static fallback
  const pipelineNodes = workflowId ? liveNodes : (staticNodes ?? liveNodes);

  const nodeMap = useMemo(() => {
    const map = new Map<string, LangGraphNode>();
    for (const n of pipelineNodes) {
      map.set(n.id, n);
    }
    return map;
  }, [pipelineNodes]);

  const rfNodes: Node<PipelineNodeData>[] = useMemo(() => {
    let extraIdx = 0;
    return pipelineNodes.map((node) => {
      const pos = NODE_POSITIONS[node.id] ?? {
        x: 20 + (extraIdx++ % 4) * 240,
        y: 410 + Math.floor((extraIdx - 1) / 4) * 120,
      };
      return {
        id: node.id,
        type: "pipelineNode",
        position: pos,
        data: { ...node },
      };
    });
  }, [pipelineNodes]);

  const rfEdges: Edge[] = useMemo(() => {
    const presentIds = new Set(pipelineNodes.map((n) => n.id));
    return PIPELINE_EDGE_DEFS.filter(
      (e) => presentIds.has(e.source) && presentIds.has(e.target)
    ).map((e) => {
      const srcStatus = nodeMap.get(e.source)?.status ?? "idle";
      const tgtStatus = nodeMap.get(e.target)?.status ?? "idle";

      let stroke = "#3f3f46";
      let animated = false;

      if (tgtStatus === "failed") {
        stroke = "#ef4444";
      } else if (tgtStatus === "interrupted") {
        stroke = "#f59e0b";
        animated = true;
      } else if (tgtStatus === "running" || (srcStatus === "running" && tgtStatus === "idle")) {
        stroke = "#3b82f6";
        animated = true;
      } else if (srcStatus === "completed" && tgtStatus === "completed") {
        stroke = "#22c55e";
      }

      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label,
        animated,
        style: {
          stroke,
          strokeWidth: animated ? 2.2 : 1.5,
          strokeDasharray: e.dashed ? "5 5" : undefined,
        },
        labelStyle: { fill: "#9ca3af", fontSize: 10 },
        labelBgStyle: { fill: "#141414", fillOpacity: 0.8 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stroke,
          width: 14,
          height: 14,
        },
      };
    });
  }, [pipelineNodes, nodeMap]);

  const selectedNode = selectedNodeId ? nodeMap.get(selectedNodeId) ?? null : null;

  function handleHitlComplete(action: "approve" | "reject") {
    reset();
    if (workflowId) onHitlAction?.(workflowId, action);
  }

  return (
    <div className="flex flex-col bg-[#141414] border border-gray-800 rounded-xl p-4 shadow-xl text-gray-200 w-full gap-3">
      {/* ── Header ── */}
      <div className="flex items-center justify-between pb-3 border-b border-gray-800">
        <div className="flex items-center gap-2">
          <Layers className="text-blue-400" size={18} />
          <h3 className="text-sm font-semibold tracking-wide text-gray-100">
            LangGraph Execution Pipeline
          </h3>
        </div>
        <div className="flex items-center gap-2">
          {workflowId ? (
            <span
              className={`flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full border font-medium ${
                connected
                  ? "bg-green-950/50 border-green-700/50 text-green-400"
                  : error
                  ? "bg-red-950/40 border-red-700/40 text-red-400"
                  : "bg-gray-900 border-gray-700 text-gray-500"
              }`}
            >
              {connected ? (
                <><Wifi size={10} /> Live</>
              ) : error ? (
                <><WifiOff size={10} /> Disconnected</>
              ) : (
                <><WifiOff size={10} /> Idle</>
              )}
            </span>
          ) : (
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-blue-950/60 border border-blue-800/40 text-blue-400 font-medium">
              Interactive Graph
            </span>
          )}

          <button
            id="graph-reset-btn"
            onClick={reset}
            title="Reset pipeline to idle"
            className="p-1 rounded hover:bg-gray-800 text-gray-500 hover:text-gray-300 transition-all"
          >
            <RotateCcw size={13} />
          </button>
        </div>
      </div>

      {/* ── Error banner ── */}
      {error && (
        <div className="text-xs text-red-400 bg-red-950/30 border border-red-800/40 rounded px-3 py-2">
          {error}
        </div>
      )}

      {/* ── HITL approval dialog ── */}
      {hitlPending && hitlNodeId && workflowId && (
        <HitlApprovalDialog
          workflowId={workflowId}
          nodeId={hitlNodeId}
          onComplete={handleHitlComplete}
        />
      )}

      {/* ── React Flow Interactive Canvas ── */}
      <div className={`w-full ${heightClass} rounded-lg border border-gray-800/90 bg-[#0d0d12] overflow-hidden`}>
        <ReactFlow
          nodes={rfNodes}
          edges={rfEdges}
          nodeTypes={nodeTypes}
          onNodeClick={(_e, node) => setSelectedNodeId(node.id)}
          onPaneClick={() => setSelectedNodeId(null)}
          fitView
          fitViewOptions={{ padding: 0.18 }}
          minZoom={0.35}
          maxZoom={1.8}
          proOptions={{ hideAttribution: true }}
        >
          <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="#27272a" />
          <Controls className="!bg-[#18181b] !border-gray-800 !text-gray-300" />
          <MiniMap
            nodeColor={minimapNodeColor}
            maskColor="rgba(10, 10, 14, 0.75)"
            className="!bg-[#141418] !border !border-gray-800 !rounded-md"
          />
        </ReactFlow>
      </div>

      {/* ── Selected node inspector footer ── */}
      {selectedNode && (
        <div className="flex items-center justify-between gap-4 px-3 py-2 rounded-lg bg-[#1a1a22] border border-gray-800 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <NodeStatusIcon status={selectedNode.status} />
            <span className="font-semibold text-gray-100">{selectedNode.name}</span>
            <span className="text-gray-500">·</span>
            <span className="text-gray-400 truncate">{selectedNode.role}</span>
            {selectedNode.details && (
              <>
                <span className="text-gray-500">·</span>
                <span className="text-gray-300 truncate">{selectedNode.details}</span>
              </>
            )}
          </div>
          <span className="uppercase text-[10px] font-semibold px-2 py-0.5 rounded bg-gray-800 text-gray-300 shrink-0">
            {selectedNode.status}
          </span>
        </div>
      )}
    </div>
  );
}
