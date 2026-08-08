const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export type DocumentType = "resume" | "job_description";

export interface DocumentRecord {
  id: string;
  title: string;
  doc_type: DocumentType;
  source_format: string;
  created_at: string;
  chunk_count: number;
}

export interface SkillGapItem {
  skill: string;
  status: "present" | "missing" | "partial";
  evidence?: string;
  relevance?: string;
}

export interface UserProfile {
  id: string;
  username: string;
  email: string;
  full_name?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_id: string;
  username: string;
  email: string;
  full_name?: string | null;
}

export interface ResumeRecord {
  id: string;
  user_id: string;
  name: string;
  file_name?: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface CustomizationResult {
  id: string;
  status: string;
  job_title?: string;
  company?: string;
  analysis?: {
    title?: string;
    company?: string;
    required_skills: string[];
    preferred_skills: string[];
    keywords: string[];
    responsibilities: string[];
    qualifications: string[];
    summary: string;
  };
  skill_gaps: SkillGapItem[];
  retrieved_context: Array<{ content: string; section?: string; score: number; document_title: string }>;
  latex_source?: string;
  semantic_score?: number;
  semantic_details?: {
    sections?: Record<string, number>;
    suggestions?: string[];
  };
  ats_score?: number;
  role_match_score?: number;
  ats_confidence?: {
    score: number;
    label: "high" | "medium" | "low";
    agreement?: number;
    required_skill_count?: number;
    preferred_skill_count?: number;
  };
  ats_details?: {
    component_scores?: Record<string, number>;
    evidence_map?: Record<string, string>;
    suggestions?: string[];
  };
  suggested_improvements?: string[];
  pdf_url?: string;
  agent_trace: Array<Record<string, unknown>>;
  created_at: string;
}

let accessToken: string | null = localStorage.getItem("resume_ai_access_token");

export function setAccessToken(token: string | null) {
  accessToken = token;
  if (token) {
    localStorage.setItem("resume_ai_access_token", token);
  } else {
    localStorage.removeItem("resume_ai_access_token");
  }
}

export function getAccessToken() {
  return accessToken;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers || {});
  const isFormData = init?.body instanceof FormData;

  if (!isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const raw = await response.text();
    try {
      const parsed = JSON.parse(raw) as { detail?: string };
      throw new Error(parsed.detail || response.statusText);
    } catch {
      throw new Error(raw || response.statusText);
    }
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health"),

  register: (payload: { username: string; email: string; password: string; full_name?: string }) =>
    request<AuthResponse>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),

  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", { method: "POST", body: JSON.stringify(payload) }),

  me: () => request<UserProfile>("/auth/me"),

  listResumes: () => request<ResumeRecord[]>("/resumes"),

  uploadResumeText: (payload: { name: string; content: string }) =>
    request<ResumeRecord>("/resumes", { method: "POST", body: JSON.stringify(payload) }),

  uploadResumeFile: async (name: string, file: File) => {
    const form = new FormData();
    form.append("name", name);
    form.append("file", file);
    return request<ResumeRecord>("/resumes/upload", { method: "POST", body: form });
  },

  setDefaultResume: (resumeId: string) => request<ResumeRecord>(`/resumes/${resumeId}/set-default`, { method: "POST" }),

  deleteResume: (resumeId: string) => request<void>(`/resumes/${resumeId}`, { method: "DELETE" }),

  listDocuments: () => request<DocumentRecord[]>("/documents"),

  indexDocument: (payload: { title: string; doc_type: DocumentType; content: string }) =>
    request<DocumentRecord>("/documents", { method: "POST", body: JSON.stringify(payload) }),

  customize: (payload: {
    job_description: string;
    job_title?: string;
    company?: string;
    base_resume_id?: string;
    base_resume_text?: string;
    resume_id?: string;
  }) => request<{ job_id: string; status: string }>("/customize", { method: "POST", body: JSON.stringify(payload) }),

  getCustomization: (jobId: string) => request<CustomizationResult>(`/customize/${jobId}`),

  listConnectors: () => request<{ connectors: Array<{ name: string; enabled: boolean; actions: string[] }> }>("/mcp/connectors"),

  runWorkflow: (jobId: string, payload: { connector: string; action_type: string; payload: Record<string, unknown>; approved: boolean }) =>
    request("/mcp/jobs/" + jobId + "/actions", { method: "POST", body: JSON.stringify(payload) }),
};
