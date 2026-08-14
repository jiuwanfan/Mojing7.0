import type { Edge, Node } from '@xyflow/react';

export type PortType = 'text' | 'image' | 'video' | 'json' | 'number' | 'boolean' | 'image[]' | 'video[]';

export type NodePort = {
  name: string;
  type: PortType;
};

export type NodeField = {
  key: string;
  label: string;
  type: 'text' | 'textarea' | 'number' | 'select';
  options?: string[];
  default?: string | number | boolean;
};

export type NodeSchema = {
  id: string;
  name: string;
  category: string;
  inputs: NodePort[];
  outputs: NodePort[];
  fields: NodeField[];
};

export type RuntimeStatus = 'idle' | 'queued' | 'running' | 'success' | 'failed' | 'skipped' | 'cancelled';

export type WorkflowNodeData = {
  schema: NodeSchema;
  params: Record<string, unknown>;
  status: RuntimeStatus;
  output?: Record<string, unknown>;
  skipped?: boolean;
  locked?: boolean;
};

export type WorkflowNode = Node<WorkflowNodeData>;
export type WorkflowEdge = Edge;
