// 開発中は手元の採点サーバー、公開後は画面と同じ URL の API を呼ぶ（振り分けは vercel.json）
// サーバーの場所を変えるときは apps/web/.env に VITE_API_URL=... と書く
const BASE: string = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

// ---- 型（server/schemas.py と同じ形） ----

export interface Question {
  id: string;
  theme: string;
  question: string;
}

export type Judgement = "full" | "partial" | "keyword" | "none";

export interface PointResult {
  text: string;
  max_score: number;
  earned: number;
  judgement: Judgement;
  matched_keywords: string[];
  confidence: number;
  needs_review: boolean;
}

export interface GradeResult {
  score: number;
  raw_score: number;
  max_score: number;
  needs_review: boolean;
  contradiction_suspected: boolean;
  points: PointResult[];
  model_answer: string;
}

// ---- 通信 ----

async function request<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  } catch {
    throw new Error("採点サーバーに接続できません。サーバーが起動しているか確認してください。");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `サーバーのエラーです（${res.status}）`);
  return data;
}

export const getQuestions = () => request<Question[]>("/api/questions");
export const gradeAnswer = (id: string, answer: string) => request<GradeResult>(`/api/questions/${id}/grade`, { answer });
