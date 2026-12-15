// Operation-discriminated typings for the laboratory reader client (same runtime as reader_client.mjs).
import type {TaskGetResult} from './contract.generated.js';
export interface RouteCandidate { client: string; model: string; }
export interface Describe { contract: number; product: string; effects: false; capabilities: Array<'route.list' | 'task.get'>; }
export type Reply<T> = {id: number; result: T} | {id: number; error: string};
export interface ReaderClient {
  request(operation: 'describe', args?: Record<string, never>, version?: number): Promise<Reply<Describe>>;
  request(operation: 'route.list', args?: Record<string, never>, version?: number): Promise<Reply<Record<string, {candidates: RouteCandidate[]}>>>;
  request(operation: 'task.get', args: {task_id: string}, version?: number): Promise<Reply<TaskGetResult>>;
  disconnect(): void;
  close(): void;
}
export function reader(python: string, script: string, env: Record<string, string>): ReaderClient;
