"use client";

import { FormEvent, KeyboardEvent, useRef, useState } from "react";

type Collection = "general" | "contracts" | "litigation";
type RetrievalType = "Hybrid RAG" | "SQL RAG";
type Citation = {
  document: string;
  section: string;
};
type DemoUser = {
  id: string;
  name: string;
  role: string;
  initials: string;
  color: string;
  collections: Collection[];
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

const demoUsers: DemoUser[] = [
  {
    id: "adv.rao",
    name: "Ananya Rao",
    role: "Advocate",
    initials: "AR",
    color: "lavender",
    collections: ["general", "contracts", "litigation"],
    matters: ["M-104"],
  },
  {
    id: "adv.nair",
    name: "Arjun Nair",
    role: "Advocate",
    initials: "AN",
    color: "blue",
    collections: ["general", "contracts", "litigation"],
    matters: ["M-208"],
  },
  {
    id: "paralegal.shah",
    name: "Mira Shah",
    role: "Paralegal",
    initials: "MS",
    color: "peach",
    collections: ["general", "contracts"],
    matters: ["M-104"],
  },
  {
    id: "paralegal.khan",
    name: "Zoya Khan",
    role: "Paralegal",
    initials: "ZK",
    color: "mint",
    collections: ["general", "contracts"],
    matters: ["M-208"],
  },
  {
    id: "associate.joshi",
    name: "Dev Joshi",
    role: "Associate",
    initials: "DJ",
    color: "blue",
    collections: ["general", "contracts", "litigation"],
    matters: ["M-104", "M-208"],
  },
  {
    id: "clerk.iyer",
    name: "Kavya Iyer",
    role: "Court Clerk",
    initials: "KI",
    color: "peach",
    collections: ["general", "litigation"],
    matters: ["M-104"],
  },
  {
    id: "admin.mehta",
    name: "Rohan Mehta",
    role: "Knowledge Admin",
    initials: "RM",
    color: "mint",
    collections: ["general", "contracts", "litigation"],
    matters: ["M-104", "M-208"],
  },
  {
    id: "trainee.patel",
    name: "Ishaan Patel",
    role: "Trainee",
    initials: "IP",
    color: "lavender",
    collections: ["general"],
    matters: [],
  },
];

const collectionLabels: Record<Collection, string> = {
  general: "General",
  contracts: "Contracts",
  litigation: "Litigation",
};

const samplePrompts = [
  "What is the standard contract notice period?",
  "How many active contracts are in the register?",
  "Summarize litigation case preparation.",
];

const neutralNoResults =
  "I couldn't find anything relevant in the documents you are authorised to access.";

function getCollection(query: string): Collection {
  if (/\b(litigation|trial|pleading|court|evidence|appeal)\b/i.test(query)) {
    return "litigation";
  }
  if (/\b(contracts?|agreements?|termination|notice period|vendors?)\b/i.test(query)) {
    return "contracts";
  }
  return "general";
}

function getRequestedMatter(query: string): string | undefined {
  const match = query.match(/\b(?:matter\s*)?m[- ]?(104|208)\b/i);
  return match ? `M-${match[1]}` : undefined;
}

function isSqlQuery(query: string): boolean {
  return /\b(count|how many|total|average|sum|number of|list all|active contracts)\b/i.test(
    query,
  );
}

function answerQuery(user: DemoUser, query: string): Omit<ChatMessage, "id" | "kind"> {
  const collection = getCollection(query);
  if (!user.collections.includes(collection)) {
    const accessible = user.collections.map((item) => item).join(" and ");
    const readableCollections = accessible.replace(/ and /, " and ");
    return {
      text: `As a ${user.role.toLowerCase()}, you don't have access to ${collectionLabels[collection].toLowerCase()} documents. I can only answer questions from the ${readableCollections} collections.`,
      blocked: true,
    };
  }

  const requestedMatter = getRequestedMatter(query);
  if (requestedMatter && !user.matters.includes(requestedMatter)) {
    return {
      text: neutralNoResults,
      retrievalType: "Hybrid RAG",
    };
  }

  if (requestedMatter) {
    return {
      text: `Here is the authorised matter overview for ${requestedMatter}: the current file summary and next procedural steps are available to you.`,
      retrievalType: "Hybrid RAG",
      citations: [
        {
          document: `Matter File ${requestedMatter}`,
          section: "2.1 — Matter overview",
        },
      ],
    };
  }

  if (isSqlQuery(query) && collection === "contracts") {
    return {
      text: "The demo register contains 3 active contracts. This count is limited to records available in your authorised collections.",
      retrievalType: "SQL RAG",
      citations: [
        {
          document: "Contracts Register",
          section: "Active contract records",
        },
      ],
    };
  }

  if (collection === "contracts") {
    return {
      text: "The standard notice period is 30 days unless the agreement specifies a different period. Check the termination clause and any applicable notice requirements before relying on the default.",
      retrievalType: "Hybrid RAG",
      citations: [
        {
          document: "Contract Playbook",
          section: "4.2 — Notice and termination",
        },
      ],
    };
  }

  if (collection === "litigation") {
    return {
      text: "For case preparation, confirm the applicable deadlines, organise pleadings and evidence, and review the procedural directions before each hearing.",
      retrievalType: "Hybrid RAG",
      citations: [
        {
          document: "Litigation Practice Manual",
          section: "6.1 — Case preparation",
        },
      ],
    };
  }

  return {
    text: "I can help with general legal knowledge available to your account. For advice on a specific situation, consult the relevant matter file or a qualified legal professional.",
    retrievalType: "Hybrid RAG",
    citations: [
      {
        document: "CounselBot Knowledge Guide",
        section: "1.3 — General legal information",
      },
    ],
  };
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
  const [activeUser, setActiveUser] = useState<DemoUser | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const nextId = useRef(1);
  const inputRef = useRef<HTMLInputElement>(null);

  function startNewChat() {
    setMessages([]);
    setInput("");
    inputRef.current?.focus();
  }

  function sendMessage(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const query = input.trim();
    if (!activeUser || !query) return;

    const userMessage: ChatMessage = {
      id: nextId.current++,
      kind: "user",
      text: query,
    };
    const assistantMessage: ChatMessage = {
      id: nextId.current++,
      kind: "assistant",
      ...answerQuery(activeUser, query),
    };
    setMessages((current) => [...current, userMessage, assistantMessage]);
    setInput("");
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  }

  function selectUser(user: DemoUser) {
    setActiveUser(user);
    setMessages([]);
    nextId.current = 1;
  }

  function signOut() {
    setActiveUser(null);
    setMessages([]);
    setInput("");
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
            <div className="eyebrow"><span className="status-dot" /> SECURE WORKSPACE DEMO</div>
            <h1 id="login-title">Welcome to your<br /><span>legal workspace.</span></h1>
            <p>Choose a demo account to explore role-based collections and matter-level access.</p>
          </div>

          <div className="account-heading">
            <span>SELECT A DEMO ACCOUNT</span>
            <span className="account-count">08 ACCOUNTS</span>
          </div>
          <div className="account-grid">
            {demoUsers.map((user) => (
              <button
                type="button"
                className="account-card"
                key={user.id}
                onClick={() => selectUser(user)}
                aria-label={`Continue as ${user.id}, ${user.role}`}
              >
                <span className={`avatar avatar-${user.color}`}>{user.initials}</span>
                <span className="account-details">
                  <span className="account-name">{user.id}</span>
                  <span className="account-role">{user.role}</span>
                </span>
                <span className="account-arrow"><Icon name="arrow" size={16} /></span>
              </button>
            ))}
          </div>

          <footer className="login-footer">
            <Icon name="shield" size={16} />
            <span>Demo environment · No real client data</span>
          </footer>
        </section>
      </main>
    );
  }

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
                <span className={`avatar avatar-${activeUser.color} profile-avatar`}>{activeUser.initials}</span>
                <div><strong>{activeUser.role}</strong><span>@{activeUser.id}</span></div>
              </div>
              <div className="profile-divider" />
              <div className="profile-label">ACCESSIBLE COLLECTIONS</div>
              <div className="badge-list">
                {activeUser.collections.map((collection) => (
                  <span className={`collection-badge badge-${collection}`} key={collection}>
                    <span className="badge-dot" />{collectionLabels[collection]}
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
            <span className={`avatar avatar-${activeUser.color} signout-avatar`}>{activeUser.initials}</span>
            <span className="signout-user"><strong>{activeUser.name}</strong><span>{activeUser.role}</span></span>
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
            <span className="online-label">Demo mode</span>
          </div>
        </header>
        <div className="mobile-access-strip" aria-label="Your access profile">
          <div className="mobile-access-group">
            <span className="mobile-access-label">ROLE</span>
            <strong>{activeUser.role}</strong>
          </div>
          <div className="mobile-access-group">
            <span className="mobile-access-label">COLLECTIONS</span>
            <span>{activeUser.collections.map((collection) => collectionLabels[collection]).join(" · ")}</span>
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
              <h2>Good to have you here,<br /><span>{activeUser.name.split(" ")[0]}.</span></h2>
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
              <div className="demo-hint"><span className="hint-spark">✳</span> Try <strong>adv.rao</strong> and <strong>adv.nair</strong> to see matter-level access in action.</div>
            </div>
          ) : (
            <div className="message-list" aria-live="polite">
              {messages.map((message) => (
                <article className={`message-row message-${message.kind}`} key={message.id}>
                  {message.kind === "assistant" ? (
                    <div className="bot-avatar"><span className="brand-monogram">C</span><span className="brand-spark">✳</span></div>
                  ) : (
                    <div className={`avatar message-avatar avatar-${activeUser.color}`}>{activeUser.initials}</div>
                  )}
                  <div className="message-body">
                    <div className="message-heading">
                      <strong>{message.kind === "assistant" ? "CounselBot" : activeUser.name}</strong>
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
              placeholder="Ask a question about your authorised documents..."
              autoComplete="off"
            />
            <span className="composer-shortcut">↵</span>
            <button type="submit" className="send-button" disabled={!input.trim()} aria-label="Send message">
              <Icon name="send" size={17} />
            </button>
          </form>
          <div className="composer-disclaimer">
            <Icon name="shield" size={13} />
            <span>Responses are limited to your accessible collections and assigned matters.</span>
            <span className="disclaimer-separator">·</span>
            <span>Demo answers are illustrative, not legal advice.</span>
          </div>
        </div>
      </section>
    </main>
  );
}
