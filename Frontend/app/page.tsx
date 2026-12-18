"use client";

import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";

type RetrievalType = "Backend API" | "Access control";
type Citation = {
  document: string;
  section: string;
};
type UserProfile = {
  username: string;
  role: string;
  collections: string[];
  matters: string[];
};
type ChatMessage = {
  id: number;
  kind: "user" | "assistant";
  text: string;
  retrievalType?: RetrievalType;
  citations?: Citation[];
  blocked?: boolean;
};

type LoginResponse = {
  access_token: string;
};
type UserProfileResponse = {
  username: string;
  role: string;
  collections: string[];
  matters: string[];
};
type ChatResponse = {
  answer: string;
  sources: Array<{
    source: string;
    category?: string | null;
  }>;
};

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_COUNSELBOT_API_URL ?? "http://localhost:8000"
).replace(/\/$/, "");
const TOKEN_STORAGE_KEY = "counselbot_access_token";

const collectionLabels: Record<string, string> = {
  general: "General",
  contracts: "Contracts",
  litigation: "Litigation",
  compliance: "Compliance",
  ip: "Intellectual Property",
};

const samplePrompts = [
  "What is the standard contract notice period?",
  "How many active contracts are in the register?",
  "Summarize litigation case preparation.",
];

function formatRole(role: string): string {
  return role
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatUsername(username: string): string {
  return username
    .split(/[._-]/)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function getInitials(username: string): string {
  const parts = username.split(/[._-]/).filter(Boolean);
  return parts.slice(0, 2).map((part) => part[0].toUpperCase()).join("");
}

function getAvatarColor(role: string): string {
  if (role.includes("compliance")) return "mint";
  if (role.includes("litigation")) return "blue";
  if (role.includes("paralegal")) return "peach";
  return "lavender";
}

async function getResponseError(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
    ) {
      return body.detail;
    }
  } catch {
    // Use the HTTP status when the server does not return JSON.
  }
  return `Request failed (${response.status})`;
}

function Icon({
  name,
  size = 18,
}: {
  name: "shield" | "plus" | "send" | "sparkles" | "logout" | "arrow";
  size?: number;
}) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true as const,
  };

  switch (name) {
    case "shield":
      return (
        <svg {...common}>
          <path d="M12 3 19 6v5c0 4.6-2.8 8-7 10-4.2-2-7-5.4-7-10V6l7-3Z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case "plus":
      return (
        <svg {...common}>
          <path d="M12 5v14M5 12h14" />
        </svg>
      );
    case "send":
      return (
        <svg {...common}>
          <path d="m22 2-7 20-4-9-9-4 20-7Z" />
          <path d="M22 2 11 13" />
        </svg>
      );
    case "sparkles":
      return (
        <svg {...common}>
          <path d="m12 3 1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6L12 3Z" />
          <path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" />
        </svg>
      );
    case "logout":
      return (
        <svg {...common}>
          <path d="M10 17l5-5-5-5M15 12H3" />
          <path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
        </svg>
      );
    case "arrow":
      return (
        <svg {...common}>
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      );
  }
}

export default function Home() {
  const [activeUser, setActiveUser] = useState<UserProfile | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [isSigningIn, setIsSigningIn] = useState(false);
  const [isRestoringSession, setIsRestoringSession] = useState(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const nextId = useRef(1);
  const authSession = useRef(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    const storedToken = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!storedToken) {
      setIsRestoringSession(false);
      return () => {
        cancelled = true;
      };
    }

    async function restoreSession() {
      try {
        const response = await fetch(`${API_BASE_URL}/me`, {
          headers: { Authorization: `Bearer ${storedToken}` },
        });
        if (!response.ok) {
          if (response.status === 401) {
            window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
          }
          throw new Error(await getResponseError(response));
        }
        const profile = (await response.json()) as UserProfileResponse;
        if (!cancelled) {
          authSession.current += 1;
          setAccessToken(storedToken);
          setActiveUser(profile);
        }
      } catch (error) {
        if (!cancelled) {
          setAuthError(
            error instanceof Error
              ? error.message
              : "Could not restore your sign-in session.",
          );
        }
      } finally {
        if (!cancelled) setIsRestoringSession(false);
      }
    }

    void restoreSession();
    return () => {
      cancelled = true;
    };
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthError("");
    setIsSigningIn(true);
    try {
      const loginResponse = await fetch(`${API_BASE_URL}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      if (!loginResponse.ok) {
        throw new Error(await getResponseError(loginResponse));
      }
      const login = (await loginResponse.json()) as LoginResponse;
      const profileResponse = await fetch(`${API_BASE_URL}/me`, {
        headers: { Authorization: `Bearer ${login.access_token}` },
      });
      if (!profileResponse.ok) {
        throw new Error(await getResponseError(profileResponse));
      }
      const profile = (await profileResponse.json()) as UserProfileResponse;

      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, login.access_token);
      authSession.current += 1;
      setAccessToken(login.access_token);
      setActiveUser(profile);
      setPassword("");
      setMessages([]);
      nextId.current = 1;
    } catch (error) {
      setAuthError(
        error instanceof Error
          ? error.message
          : "Sign-in failed. Please try again.",
      );
    } finally {
      setIsSigningIn(false);
    }
  }

  function startNewChat() {
    setMessages([]);
    setInput("");
    inputRef.current?.focus();
  }

  async function sendMessage(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const query = input.trim();
    if (!activeUser || !accessToken || !query || isSending) return;
    const requestSession = authSession.current;

    const userMessage: ChatMessage = {
      id: nextId.current++,
      kind: "user",
      text: query,
    };
    setMessages((current) => [...current, userMessage]);
    setInput("");
    setIsSending(true);
    try {
      const response = await fetch(`${API_BASE_URL}/chat`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ question: query }),
      });
      if (requestSession !== authSession.current) return;
      if (response.status === 401) {
        window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
        setAccessToken(null);
        setActiveUser(null);
        setMessages([]);
        setAuthError("Your session expired. Please sign in again.");
        return;
      }
      if (!response.ok) {
        const errorMessage = await getResponseError(response);
        setMessages((current) => [
          ...current,
          {
            id: nextId.current++,
            kind: "assistant",
            text: errorMessage,
            retrievalType: "Access control",
            blocked: response.status === 403,
          },
        ]);
        return;
      }

      const result = (await response.json()) as ChatResponse;
      setMessages((current) => [
        ...current,
        {
          id: nextId.current++,
          kind: "assistant",
          text: result.answer,
          retrievalType: "Backend API",
          citations: result.sources.map((source) => ({
            document: source.source,
            section: source.category ?? "Retrieved source",
          })),
        },
      ]);
    } catch (error) {
      if (requestSession === authSession.current) {
        setMessages((current) => [
          ...current,
          {
            id: nextId.current++,
            kind: "assistant",
            text:
              error instanceof Error
                ? `Could not reach CounselBot: ${error.message}`
                : "Could not reach the CounselBot backend.",
            retrievalType: "Backend API",
          },
        ]);
      }
    } finally {
      if (requestSession === authSession.current) setIsSending(false);
    }
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  }

  function signOut() {
    authSession.current += 1;
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setAccessToken(null);
    setActiveUser(null);
    setMessages([]);
    setInput("");
    setPassword("");
    setIsSending(false);
    setAuthError("");
  }

  if (!activeUser) {
    return (
      <main className="login-page">
        <div className="login-glow login-glow-one" />
        <div className="login-glow login-glow-two" />
        <section className="login-shell" aria-labelledby="login-title">
          <header className="login-header">
            <div className="brand-mark">
              <span className="brand-monogram">C</span>
              <span className="brand-spark">✳</span>
            </div>
            <div className="brand-copy">
              <span className="brand-name">CounselBot</span>
              <span className="brand-caption">LEGAL KNOWLEDGE, WITH GUARDRAILS</span>
            </div>
          </header>

          <div className="login-intro">
            <div className="eyebrow"><span className="status-dot" /> SECURE WORKSPACE SIGN-IN</div>
            <h1 id="login-title">Welcome to your<br /><span>legal workspace.</span></h1>
            <p>Sign in with your CounselBot account to access your authorised workspace.</p>
          </div>

          <div className="account-heading">
            <span>ACCOUNT SIGN-IN</span>
            <span className="account-count">BACKEND AUTHENTICATION</span>
          </div>
          <form className="login-form" onSubmit={signIn}>
            <label htmlFor="login-username">Username</label>
            <input
              id="login-username"
              name="username"
              autoComplete="username"
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              disabled={isSigningIn || isRestoringSession}
            />
            <label htmlFor="login-password">Password</label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={isSigningIn || isRestoringSession}
            />
            {authError && <p className="login-error" role="alert">{authError}</p>}
            <button
              type="submit"
              className="login-submit"
              disabled={isSigningIn || isRestoringSession}
            >
              {isRestoringSession
                ? "Restoring session..."
                : isSigningIn
                  ? "Signing in..."
                  : "Sign in"}
              {!isSigningIn && !isRestoringSession && <Icon name="arrow" size={16} />}
            </button>
          </form>

          <footer className="login-footer">
            <Icon name="shield" size={16} />
            <span>Your role and matter access are verified by the backend</span>
          </footer>
        </section>
      </main>
    );
  }

  const displayName = formatUsername(activeUser.username);
  const initials = getInitials(activeUser.username);
  const avatarColor = getAvatarColor(activeUser.role);
  const roleLabel = formatRole(activeUser.role);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-top">
          <a className="sidebar-brand" href="#" aria-label="CounselBot home">
            <span className="brand-mark small"><span className="brand-monogram">C</span><span className="brand-spark">✳</span></span>
            <span className="brand-name">CounselBot</span>
          </a>
          <button type="button" className="new-chat-button" onClick={startNewChat}>
            <Icon name="plus" size={17} /> New conversation
            <span className="shortcut">⌘ K</span>
          </button>

          <div className="sidebar-section">
            <div className="section-label">YOUR WORKSPACE</div>
            <div className="workspace-card">
              <div className="workspace-icon"><Icon name="shield" size={17} /></div>
              <div>
                <div className="workspace-name">Legal Knowledge</div>
                <div className="workspace-subtitle">Access policy active</div>
              </div>
              <span className="online-dot" aria-label="Active" />
            </div>
          </div>

          <div className="sidebar-section access-section">
            <div className="section-label">ACCESS PROFILE</div>
            <div className="profile-card">
              <div className="profile-label">YOUR ROLE</div>
              <div className="profile-role">
                <span className={`avatar avatar-${avatarColor} profile-avatar`}>{initials}</span>
                <div><strong>{roleLabel}</strong><span>@{activeUser.username}</span></div>
              </div>
              <div className="profile-divider" />
              <div className="profile-label">ACCESSIBLE COLLECTIONS</div>
              <div className="badge-list">
                {activeUser.collections.map((collection) => (
                  <span className={`collection-badge badge-${collection}`} key={collection}>
                    <span className="badge-dot" />
                    {collectionLabels[collection] ?? formatRole(collection)}
                  </span>
                ))}
              </div>
              <div className="profile-divider" />
              <div className="profile-label">ASSIGNED MATTERS</div>
              {activeUser.matters.length ? (
                <div className="matter-list">
                  {activeUser.matters.map((matter) => (
                    <span className="matter-item" key={matter}>
                      <span className="matter-icon">M</span>{matter}
                      <span className="matter-access">Assigned</span>
                    </span>
                  ))}
                </div>
              ) : (
                <div className="no-matters">No matter assignments</div>
              )}
            </div>
          </div>

          <div className="sidebar-section recent-section">
            <div className="section-label">RECENT</div>
            {messages.length > 0 ? (
              <div className="recent-item"><span className="recent-indicator" />{messages[0].text}</div>
            ) : (
              <div className="recent-empty">Your conversations will appear here.</div>
            )}
          </div>
        </div>

        <div className="sidebar-bottom">
          <div className="policy-note">
            <Icon name="shield" size={16} />
            <span>Answers respect your role<br />and matter assignments.</span>
          </div>
          <button type="button" className="signout-button" onClick={signOut}>
            <span className={`avatar avatar-${avatarColor} signout-avatar`}>{initials}</span>
            <span className="signout-user"><strong>{displayName}</strong><span>{roleLabel}</span></span>
            <Icon name="logout" size={17} />
          </button>
        </div>
      </aside>

      <section className="chat-panel" aria-label="CounselBot chat">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><span className="breadcrumb-slash">/</span><strong>New conversation</strong></div>
          <div className="topbar-right">
            <div className="secure-label"><Icon name="shield" size={15} /> ROLE-RESTRICTED</div>
            <span className="topbar-divider" />
            <span className="online-dot" />
            <span className="online-label">Connected</span>
          </div>
        </header>
        <div className="mobile-access-strip" aria-label="Your access profile">
          <div className="mobile-access-group">
            <span className="mobile-access-label">ROLE</span>
            <strong>{roleLabel}</strong>
          </div>
          <div className="mobile-access-group">
            <span className="mobile-access-label">COLLECTIONS</span>
            <span>{activeUser.collections.map((collection) => collectionLabels[collection] ?? formatRole(collection)).join(" · ")}</span>
          </div>
          <div className="mobile-access-group">
            <span className="mobile-access-label">MATTERS</span>
            <span>{activeUser.matters.length ? activeUser.matters.join(" · ") : "None assigned"}</span>
          </div>
        </div>

        <div className={`conversation ${messages.length ? "conversation-active" : ""}`}>
          {messages.length === 0 ? (
            <div className="welcome-content">
              <div className="welcome-emblem"><Icon name="sparkles" size={24} /></div>
              <div className="eyebrow welcome-eyebrow">YOUR PRIVATE LEGAL ASSISTANT</div>
              <h2>Good to have you here,<br /><span>{displayName.split(" ")[0]}.</span></h2>
              <p className="welcome-description">Ask a question to explore your authorised legal knowledge.<br />Answers are grounded in sources you can access.</p>
              <div className="prompt-grid">
                {samplePrompts.map((prompt, index) => (
                  <button
                    type="button"
                    className="prompt-card"
                    key={prompt}
                    onClick={() => {
                      setInput(prompt);
                      inputRef.current?.focus();
                    }}
                  >
                    <span className={`prompt-symbol prompt-symbol-${index + 1}`}>{index === 0 ? "§" : index === 1 ? "↗" : "⌕"}</span>
                    <span>{prompt}</span>
                    <Icon name="arrow" size={15} />
                  </button>
                ))}
              </div>
              <div className="demo-hint"><span className="hint-spark">✳</span> Your role and matter assignments are checked by the backend.</div>
            </div>
          ) : (
            <div className="message-list" aria-live="polite">
              {messages.map((message) => (
                <article className={`message-row message-${message.kind}`} key={message.id}>
                  {message.kind === "assistant" ? (
                    <div className="bot-avatar"><span className="brand-monogram">C</span><span className="brand-spark">✳</span></div>
                  ) : (
                    <div className={`avatar message-avatar avatar-${avatarColor}`}>{initials}</div>
                  )}
                  <div className="message-body">
                    <div className="message-heading">
                      <strong>{message.kind === "assistant" ? "CounselBot" : displayName}</strong>
                      {message.kind === "assistant" && (
                        <span className={`retrieval-badge ${message.blocked ? "retrieval-policy" : ""}`}>
                          <span className="retrieval-dot" />
                          {message.retrievalType ?? "Access control"}
                        </span>
                      )}
                    </div>
                    <p className={`message-text ${message.blocked ? "message-blocked" : ""}`}>{message.text}</p>
                    {message.citations && message.citations.length > 0 && (
                      <div className="source-card">
                        <div className="source-heading"><span className="source-mark">↗</span> SOURCES</div>
                        {message.citations.map((citation) => (
                          <div className="citation" key={`${citation.document}-${citation.section}`}>
                            <span className="document-icon">▤</span>
                            <span className="citation-copy">
                              <strong>{citation.document}</strong>
                              <span>{citation.section}</span>
                            </span>
                            <span className="citation-verified">Verified</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        <div className="composer-wrap">
          <form className="composer" onSubmit={sendMessage}>
            <label className="sr-only" htmlFor="chat-input">Ask CounselBot a question</label>
            <input
              id="chat-input"
              ref={inputRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={handleInputKeyDown}
              placeholder={
                isSending
                  ? "CounselBot is preparing an answer..."
                  : "Ask a question about your authorised documents..."
              }
              autoComplete="off"
            />
            <span className="composer-shortcut">↵</span>
            <button
              type="submit"
              className="send-button"
              disabled={!input.trim() || isSending}
              aria-label={isSending ? "Sending message" : "Send message"}
            >
              <Icon name="send" size={17} />
            </button>
          </form>
          <div className="composer-disclaimer">
            <Icon name="shield" size={13} />
            <span>Responses are limited to your accessible collections and assigned matters.</span>
            <span className="disclaimer-separator">·</span>
            <span>Responses are informational, not legal advice.</span>
          </div>
        </div>
      </section>
    </main>
  );
}
