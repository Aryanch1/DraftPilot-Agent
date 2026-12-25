export interface DraftApproval {
  id: number; kind: string; title: string; risk: string;
  consequence: string; status: string; createdAt: string;
  snoozedUntil: string | null; note: string;
}
export interface DraftItem {
  id: number; title: string; body: string; status: string;
  createdAt: string; updatedAt: string;
}
export interface DraftReminder { id: number; title: string; due: string; done: boolean }
export interface DraftFollowUp { id: number; title: string; done: boolean; createdAt: string }
export interface DraftSession { date: string; words: number }
export interface DraftState {
  preferences: Record<string, string>;
  drafts: DraftItem[];
  approvals: DraftApproval[];
  reminders: DraftReminder[];
  followUps: DraftFollowUp[];
  sessions: DraftSession[];
  counters: { draft: number; approval: number; reminder: number; followUp: number };
}
export interface DraftResult {
  state: DraftState; tool: string; plan: string; reply: string;
  verified: boolean; mode: string;
}
export function blankState(): DraftState;
export function handle(
  state: DraftState,
  command: string,
  options?: { now?: Date | string; geminiAnswer?: string; mode?: string }
): DraftResult;
export function briefing(state: DraftState, now: Date): string;
export function wordsOf(text: string): string[];
