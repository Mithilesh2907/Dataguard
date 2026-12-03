import { useMemo } from "react";
import {
  Background,
  Controls,
  MarkerType,
  Position,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

export default function TaskGraph({ tasks }: { tasks: string[] }) {
  const nodes = useMemo(
    () =>
      tasks.map((task, index) => ({
        id: task,
        position: { x: index * 175, y: 0 },
        data: { label: task },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        type:
          index === 0
            ? "input"
            : index === tasks.length - 1
              ? "output"
              : "default",
      })),
    [tasks],
  );
  const edges = useMemo(
    () =>
      tasks.slice(1).map((task, index) => ({
        id: tasks[index] + "-" + task,
        source: tasks[index],
        target: task,
        markerEnd: { type: MarkerType.ArrowClosed },
      })),
    [tasks],
  );
  return (
    <div
      className="taskgraph"
      aria-label="Sequential Lakeflow task dependencies"
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
      >
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
