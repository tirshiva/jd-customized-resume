import { FormEvent, useEffect, useState } from "react";
import { api, CustomizationResult, ResumeRecord, UserProfile, getAccessToken, setAccessToken } from "./api/client";

const SAMPLE_JD = `Senior Agentic AI Developer

We are looking for an engineer to design autonomous AI agents that customize workflows using RAG and MCP integrations.

Requirements:
- Python and FastAPI backend development
- RAG pipelines with vector search and embeddings
- LLM agent orchestration and tool calling
- MCP connectors for email, calendar, and job portals
- Production deployment and observability best practices`;

function scoreLabel(score: number) {
  if (score >= 0.85) return "Apply-Ready";
  if (score >= 0.7) return "Good Match";
  if (score >= 0.5) return "Partial Match";
  return "Needs Improvement";
}

function confidenceText(agreement?: number) {
  if (typeof agreement !== "number") return "Signal confidence unavailable for this run.";
  if (agreement >= 0.8) return "High confidence: scoring signals are strongly aligned.";
  if (agreement >= 0.6) return "Medium confidence: most signals align with moderate variance.";
  return "Low confidence: review evidence closely before finalizing edits.";
}

function titleCase(input: string) {
  return input
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function componentHelp(key: string) {
  const map: Record<string, string> = {
    must_have_match: "Required JD skills found in resume evidence",
    nice_to_have_match: "Preferred skills that strengthen ranking",
    experience_relevance: "Role/domain and experience alignment",
    impact_quality: "Quantified outcomes in work bullets",
    keyword_coverage: "Important JD terms covered naturally",
    ats_format: "Parseability and section structure quality",
  };
  return map[key] ?? "Scoring component";
}

export default function App() {
  type ResumeModalView = "add" | "manage";
  const LAST_ANALYZED_KEY = "resume_ai_last_analyzed_map";

  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [resumeId, setResumeId] = useState("");
  const [resumeName, setResumeName] = useState("");
  const [resumeText, setResumeText] = useState("");
  const [resumeFile, setResumeFile] = useState<File | null>(null);

  const [jobDescription, setJobDescription] = useState(SAMPLE_JD);
  const [jobTitle, setJobTitle] = useState("Senior Agentic AI Developer");
  const [company, setCompany] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CustomizationResult | null>(null);
  const [resumeModalOpen, setResumeModalOpen] = useState(false);
  const [resumeModalView, setResumeModalView] = useState<ResumeModalView>("add");
  const [lastAnalyzedByResume, setLastAnalyzedByResume] = useState<Record<string, string>>(() => {
    try {
      const raw = localStorage.getItem(LAST_ANALYZED_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw) as unknown;
      if (!parsed || typeof parsed !== "object") return {};
      return parsed as Record<string, string>;
    } catch {
      return {};
    }
  });

  useEffect(() => {
    void bootstrap();
  }, []);

  useEffect(() => {
    localStorage.setItem(LAST_ANALYZED_KEY, JSON.stringify(lastAnalyzedByResume));
  }, [lastAnalyzedByResume]);

  useEffect(() => {
    if (!resumeModalOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        closeResumeModal();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [resumeModalOpen]);

  async function bootstrap() {
    try {
      if (!getAccessToken()) {
        setAuthLoading(false);
        return;
      }
      const me = await api.me();
      setUser(me);
      await loadResumes();
    } catch {
      setAccessToken(null);
      setUser(null);
    } finally {
      setAuthLoading(false);
    }
  }

  async function loadResumes() {
    const list = await api.listResumes();
    setResumes(list);
    const preferred = list.find((r) => r.is_default) ?? list[0];
    setResumeId(preferred?.id ?? "");
    if (list.length === 0) {
      setResumeModalView("add");
      setResumeModalOpen(true);
    }
  }

  async function onLoginSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthError(null);
    const form = new FormData(event.currentTarget);
    try {
      const response =
        authMode === "login"
          ? await api.login({
              email: String(form.get("email") || ""),
              password: String(form.get("password") || ""),
            })
          : await api.register({
              username: String(form.get("username") || ""),
              email: String(form.get("email") || ""),
              password: String(form.get("password") || ""),
              full_name: String(form.get("full_name") || ""),
            });

      setAccessToken(response.access_token);
      const me = await api.me();
      setUser(me);
      await loadResumes();
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Authentication failed");
    }
  }

  function logout() {
    setAccessToken(null);
    setUser(null);
    setResumes([]);
    setResumeId("");
    setResult(null);
  }

  async function uploadResume() {
    setError(null);
    if (!resumeName.trim()) {
      setError("Resume name is required.");
      return;
    }
    try {
      if (resumeFile) {
        await api.uploadResumeFile(resumeName.trim(), resumeFile);
      } else {
        if (!resumeText.trim()) {
          setError("Paste resume text or select a file.");
          return;
        }
        await api.uploadResumeText({ name: resumeName.trim(), content: resumeText });
      }
      setResumeName("");
      setResumeText("");
      setResumeFile(null);
      await loadResumes();
      setResumeModalOpen(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to upload resume");
    }
  }

  function openResumeModal(view: ResumeModalView) {
    setError(null);
    setResumeModalView(view);
    setResumeModalOpen(true);
  }

  function closeResumeModal() {
    setError(null);
    setResumeModalOpen(false);
  }

  async function runAgent() {
    if (!resumeId) {
      setError("Upload/select a resume first.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const started = await api.customize({
        job_description: jobDescription,
        job_title: jobTitle || undefined,
        company: company || undefined,
        resume_id: resumeId,
      });
      const full = await api.getCustomization(started.job_id);
      setResult(full);
      if (resumeId) {
        const analyzedAt = new Date().toISOString();
        setLastAnalyzedByResume((prev) => ({ ...prev, [resumeId]: analyzedAt }));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Customization failed");
    } finally {
      setLoading(false);
    }
  }

  const atsScore = result?.ats_score ?? result?.semantic_score ?? 0;
  const roleScore = result?.role_match_score ?? result?.semantic_score ?? 0;
  const atsPct = Math.round(atsScore * 100);
  const rolePct = Math.round(roleScore * 100);
  const confidence = result?.ats_confidence;
  const componentEntries = Object.entries(result?.ats_details?.component_scores ?? {});
  const evidenceEntries = Object.entries(result?.ats_details?.evidence_map ?? {});
  const sortedGaps = [...(result?.skill_gaps ?? [])].sort((a, b) => {
    const statusRank: Record<string, number> = { missing: 0, partial: 1, present: 2 };
    const aRank = statusRank[a.status] ?? 3;
    const bRank = statusRank[b.status] ?? 3;
    if (aRank !== bRank) {
      return aRank - bRank;
    }
    return a.skill.localeCompare(b.skill);
  });

  const topMissing = sortedGaps.filter((g) => g.status === "missing").slice(0, 5);
  const partialGaps = sortedGaps.filter((g) => g.status === "partial").slice(0, 4);
  const suggestions = (
    result?.ats_details?.suggestions
    ?? result?.suggested_improvements
    ?? result?.semantic_details?.suggestions
    ?? []
  ).slice(0, 6);

  const strengths = [...componentEntries]
    .filter(([, value]) => value >= 0.75)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);

  const weakSignals = [...componentEntries]
    .filter(([, value]) => value < 0.65)
    .sort((a, b) => a[1] - b[1])
    .slice(0, 3);

  const atsReadiness =
    atsScore >= 0.85
      ? "You are likely application-ready for ATS screening on this role."
      : atsScore >= 0.7
        ? "You are close; targeted edits can raise your rank for this role."
        : atsScore >= 0.5
          ? "You have a partial match; focus on critical JD requirements first."
          : "Significant gaps remain; align resume content to required skills before applying.";

  const activeResume = resumes.find((r) => r.id === resumeId) ?? null;
  const defaultResume = resumes.find((r) => r.is_default) ?? null;
  const activeLastAnalyzed = resumeId ? lastAnalyzedByResume[resumeId] : undefined;
  const activeLastAnalyzedText = activeLastAnalyzed
    ? new Date(activeLastAnalyzed).toLocaleString()
    : "Not analyzed yet";

  if (authLoading) {
    return (
      <div className="app-shell">
        <p className="muted">Loading...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="app-shell auth-wrap">
        <section className="panel auth-panel">
          <p className="kicker">ATS Resume Intelligence</p>
          <h1>Resume ATS Analyzer</h1>
          <p className="muted">Sign in to analyze role fit, identify critical skill gaps, and get focused improvements for each JD.</p>
          <form onSubmit={onLoginSubmit} className="auth-form">
            {authMode === "register" && (
              <>
                <input name="full_name" placeholder="Full name" />
                <input name="username" placeholder="Username" required minLength={3} />
              </>
            )}
            <input name="email" placeholder="Email" type="email" required />
            <input name="password" placeholder="Password" type="password" required minLength={8} />
            <button type="submit">{authMode === "login" ? "Sign In" : "Create Account"}</button>
          </form>
          <div className="row">
            <button className="secondary" onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}>
              {authMode === "login" ? "Need an account? Register" : "Already have an account? Login"}
            </button>
          </div>
          {authError && <p className="error">{authError}</p>}
        </section>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header>
        <div className="hero-copy">
          <p className="kicker">ATS-Only Workflow</p>
          <h1>Resume ATS Analyzer</h1>
          <p>Analyze JD and resume alignment with explainable scoring, confidence indicators, and focused rewrite actions.</p>
        </div>
        <div className="row">
          <span className="badge">{user.email}</span>
          <button className="secondary" onClick={logout}>Logout</button>
        </div>
      </header>

      <div className="analysis-layout">
        <section className="panel rail-panel">
          <h2>Resume Profile</h2>
          <p className="muted">Keep this compact. Add or manage resumes only when needed.</p>
          <div className="resume-mini-block">
            <div className="field-stack">
              <label className="field-label" htmlFor="active-resume">Active resume</label>
              <select
                id="active-resume"
                value={resumeId}
                onChange={(e) => setResumeId(e.target.value)}
                disabled={resumes.length === 0}
              >
                {resumes.length === 0 && <option value="">No resumes yet</option>}
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}{r.is_default ? " (default)" : ""}
                  </option>
                ))}
              </select>
            </div>

            <div className="rail-meta">
              <span>{resumes.length} saved</span>
              <span>Default: {defaultResume?.name ?? "None"}</span>
              <span>Selected: {activeResume?.name ?? "None"}</span>
              <span>Last analyzed: {activeLastAnalyzedText}</span>
            </div>

            <div className="row rail-actions">
              <button onClick={() => openResumeModal("add")}>Add Resume</button>
              <button className="secondary" onClick={() => openResumeModal("manage")} disabled={resumes.length === 0}>Manage</button>
            </div>
          </div>
        </section>

        <section className="panel">
          <h2>Target Role</h2>
          <p className="muted">Add requirements, responsibilities, tools, and qualifications for better ATS signal quality.</p>
          <div className="field-stack">
            <label className="field-label" htmlFor="job-title">Job title</label>
            <input id="job-title" placeholder="Senior Agentic AI Developer" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} />
          </div>
          <div className="field-stack">
            <label className="field-label" htmlFor="company">Company (optional)</label>
            <input id="company" placeholder="Acme AI" value={company} onChange={(e) => setCompany(e.target.value)} />
          </div>
          <div className="field-stack">
            <label className="field-label" htmlFor="job-description">Job description</label>
            <textarea id="job-description" value={jobDescription} onChange={(e) => setJobDescription(e.target.value)} />
          </div>
          <div className="row">
            <button onClick={runAgent} disabled={loading}>{loading ? "Analyzing..." : "Analyze ATS Match"}</button>
          </div>
          {error && <p className="error">{error}</p>}
        </section>
      </div>

      {resumeModalOpen && (
        <div className="modal-overlay" role="presentation" onClick={closeResumeModal}>
          <section className="panel modal-panel" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h2>{resumeModalView === "add" ? "Add Resume" : "Manage Resumes"}</h2>
              <button className="secondary" onClick={closeResumeModal}>Close</button>
            </div>

            {resumeModalView === "add" && (
              <>
                <p className="muted">Upload from file or paste text. Resume name is required.</p>
                <div className="field-stack">
                  <label className="field-label" htmlFor="resume-name">Resume name</label>
                  <input
                    id="resume-name"
                    value={resumeName}
                    onChange={(e) => setResumeName(e.target.value)}
                    placeholder="e.g. Backend Engineer v2"
                  />
                </div>
                <div className="field-stack">
                  <label className="field-label" htmlFor="resume-text">Resume text</label>
                  <textarea
                    id="resume-text"
                    value={resumeText}
                    onChange={(e) => setResumeText(e.target.value)}
                    placeholder="Paste resume text here, or upload a file below."
                  />
                </div>
                <div className="field-stack">
                  <label className="field-label" htmlFor="resume-file">Resume file</label>
                  <input
                    id="resume-file"
                    type="file"
                    accept=".txt,.pdf,.doc,.docx"
                    onChange={(e) => setResumeFile(e.target.files?.[0] ?? null)}
                  />
                </div>
                <div className="row">
                  <button onClick={uploadResume}>Save Resume</button>
                </div>
              </>
            )}

            {resumeModalView === "manage" && (
              <>
                <p className="muted">Set default, choose active profile for analysis, or remove outdated versions.</p>
                <div className="list">
                  {resumes.map((r) => (
                    <div key={r.id} className="list-item modal-list-item">
                      <div className="modal-item-main">
                        <label>
                          <input
                            className="resume-radio"
                            type="radio"
                            name="resume-id"
                            checked={resumeId === r.id}
                            onChange={() => setResumeId(r.id)}
                          />
                          {r.name} {r.is_default ? "(default)" : ""}
                        </label>
                      </div>
                      <div className="row row-tight">
                        {!r.is_default && (
                          <button className="secondary" onClick={async () => { await api.setDefaultResume(r.id); await loadResumes(); }}>
                            Set Default
                          </button>
                        )}
                        <button className="secondary" onClick={async () => { await api.deleteResume(r.id); await loadResumes(); }}>
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}

            {error && <p className="error">{error}</p>}
          </section>
        </div>
      )}

      {result && (
        <>
          <div className="section-spacer" />

          <section className="panel summary-hero">
            <div className="summary-hero-grid">
              <article className="score-orb-card">
                <div
                  className="score-orb"
                  style={{
                    background: `conic-gradient(var(--accent-strong) ${atsPct}%, rgba(56, 79, 92, 0.18) ${atsPct}% 100%)`,
                  }}
                >
                  <div className="score-orb-inner">
                    <span className="score-orb-value">{atsPct}%</span>
                    <span className="score-orb-label">ATS Fit</span>
                  </div>
                </div>
                <p className="muted">{scoreLabel(atsScore)} for this specific JD.</p>
              </article>

              <article className="summary-main">
                <h2>ATS Match Summary</h2>
                <p className="muted">{atsReadiness}</p>
                <div className="summary-pills">
                  <span className="pill">Role Match {rolePct}%</span>
                  <span className="pill">Missing Skills {topMissing.length}</span>
                  <span className="pill">Evidence Signals {evidenceEntries.length}</span>
                </div>
                {confidence && (
                  <p className="muted summary-confidence">
                    Confidence
                    <span className={`confidence-${confidence.label}`}>{confidence.label.toUpperCase()}</span>
                    {typeof confidence.agreement === "number" ? ` · agreement ${Math.round(confidence.agreement * 100)}%` : ""}
                  </p>
                )}
                <p className="muted">{confidenceText(confidence?.agreement)}</p>
              </article>
            </div>
          </section>

          <div className="section-spacer" />
          <div className="grid">
            <section className="panel">
              <h2>Why You Got This Score</h2>
              <p className="muted">Key drivers of your ATS result based on JD coverage and resume evidence.</p>

              <div className="reason-block">
                <h3>Strong Signals</h3>
                <ul className="suggestion-list">
                  {strengths.length === 0 && <li>No strong component signals yet.</li>}
                  {strengths.map(([key, value]) => (
                    <li key={key}>{titleCase(key)} at {Math.round(value * 100)}%</li>
                  ))}
                </ul>
              </div>

              <div className="reason-block">
                <h3>Weak Signals</h3>
                <ul className="suggestion-list">
                  {weakSignals.length === 0 && <li>No weak components detected in this run.</li>}
                  {weakSignals.map(([key, value]) => (
                    <li key={key}>{titleCase(key)} at {Math.round(value * 100)}% needs reinforcement</li>
                  ))}
                </ul>
              </div>

              <div className="reason-block">
                <h3>Critical Skill Gaps</h3>
                <ul className="suggestion-list">
                  {topMissing.length === 0 && <li>No critical missing skills detected.</li>}
                  {topMissing.map((gap) => (
                    <li key={gap.skill}>{gap.skill}</li>
                  ))}
                  {partialGaps.map((gap) => (
                    <li key={gap.skill}>Partial: {gap.skill}</li>
                  ))}
                </ul>
              </div>
            </section>

            <section className="panel">
              <h2>Action Plan</h2>
              <p className="muted">Apply these edits in order to increase ATS fit and role relevance.</p>
              <ol className="ordered-list">
                {suggestions.length === 0 && <li>No suggestions generated.</li>}
                {suggestions.map((s, idx) => <li key={idx}>{s}</li>)}
              </ol>

              <div className="section-spacer" />
              <h3>Score Meters</h3>
              <div className="score-wrap compact">
                <div className="score-meter">
                  <div className="score-fill" style={{ width: `${atsPct}%` }} />
                </div>
                <div className="score-text">{atsPct}% · {scoreLabel(atsScore)}</div>
              </div>
              <div className="score-wrap compact">
                <div className="score-meter">
                  <div className="score-fill role-fill" style={{ width: `${rolePct}%` }} />
                </div>
                <div className="score-text">{rolePct}% · {scoreLabel(roleScore)}</div>
              </div>
            </section>
          </div>

          <div className="section-spacer" />
          <div className="grid">
            <section className="panel">
              <h2>Skill Gap Matrix</h2>
              <p className="muted">Missing skills are sorted first, then partial matches with evidence snippets.</p>
              <div className="skill-grid">
                {sortedGaps.map((gap) => (
                  <div key={gap.skill} className="skill-item">
                    <div>
                      <div>{gap.skill}</div>
                      {gap.evidence && <div className="muted skill-evidence">{gap.evidence}</div>}
                    </div>
                    <span className={`status-${gap.status}`}>{gap.status}</span>
                  </div>
                ))}
              </div>
            </section>

            <section className="panel">
              <h2>Evidence Map</h2>
              <p className="muted">Evidence excerpts are shown for quick verification before editing your resume.</p>
              {evidenceEntries.length === 0 && <p className="muted">No explicit skill evidence found in current resume.</p>}
              <div className="evidence-grid">
                {evidenceEntries.slice(0, 10).map(([skill, evidence]) => (
                  <div key={skill} className="evidence-item">
                    <strong>{skill}</strong>
                    <p>{evidence}</p>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <div className="section-spacer" />
          <section className="panel">
            <h2>Component Breakdown</h2>
            {componentEntries.length === 0 && <p className="muted">Component scores not available for this run. Re-run analysis to generate a full ATS breakdown.</p>}
            <div className="component-grid">
              {componentEntries.map(([key, value]) => (
                <div key={key} className="component-item">
                  <div>
                    <div>{titleCase(key)}</div>
                    <div className="muted component-help">{componentHelp(key)}</div>
                  </div>
                  <div className="component-right">
                    <strong>{Math.round(value * 100)}%</strong>
                    <span className={`component-status ${value >= 0.75 ? "is-good" : value >= 0.65 ? "is-mid" : "is-low"}`}>
                      {value >= 0.75 ? "Strong" : value >= 0.65 ? "Moderate" : "Weak"}
                    </span>
                    <div className="mini-meter">
                      <div className="mini-fill" style={{ width: `${Math.round(value * 100)}%` }} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      <footer className="app-footer">
        <p className="author-note">Dedicated to Sakshi for being the inspiration behind this project.</p>
      </footer>
    </div>
  );
}
