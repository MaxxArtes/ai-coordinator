export interface RouteCandidate {
  client: string;
  model: string;
}
export interface TaskView {
  task: {id: string; goal: string; revision: number; status: string};
  recent_runs: Array<{id: string; status: string}>;
}
type Operation = 'describe' | 'route.list' | 'task.get';
type Result = {contract: number; product: string; effects: false; capabilities: Operation[]}
  | Record<string, {candidates: RouteCandidate[]}>
  | TaskView;
export function reader(python: string, script: string, env: Record<string, string>): {
  request(operation: Operation, args?: {task_id?: string}, version?: number): Promise<
    ({id: number; result: Result} | {id: number; error: string})
  >;
  disconnect(): void;
  close(): void;
};
