import React from "react";
import { Avatar, Brand } from "./Brand.jsx";

const sourcesPattern = /\n\n(Sources?): ([\s\S]+)$/;
const webSearchOffer =
  "Would you like me to search the web for a general answer? Reply yes or no.";
const evidenceRequestMarker =
  "I may have missed something. To verify the answer, please provide:";
const evidenceFormatPrompt =
  "Choose the PDF and provide its page number and an exact quote.";

function getEvidenceDocuments(content) {
  const documentList = content.split("Available documents:\n")[1];
  if (!documentList) return [];

  return documentList
    .split(/\r?\n/)
    .map((line) => line.match(/^\s*-\s*(.+?)\s*$/)?.[1])
    .filter(Boolean);
}

function getEvidenceMessage(content) {
  const details = content
    .slice(evidenceRequestMarker.length)
    .split(evidenceFormatPrompt)[0]
    .trim();

  return (
    details ||
    "Select the source PDF, enter its page number, and paste the exact passage."
  );
}

function EvidenceForm({ documents, disabled, onSubmit }) {
  const [document, setDocument] = React.useState("");
  const [page, setPage] = React.useState("");
  const [quote, setQuote] = React.useState("");

  function submitEvidence(event) {
    event.preventDefault();
    if (!document || !page || !quote.trim()) return;

    onSubmit(
      `Document: ${document}\nPage: ${page}\nQuote: ${quote.trim()}`,
    );
  }

  return (
    <form className="evidence-form" onSubmit={submitEvidence}>
      <label>
        PDF document
        <select
          aria-label="PDF document"
          onChange={(event) => setDocument(event.target.value)}
          required
          value={document}
        >
          <option value="">Choose a document</option>
          {documents.map((filename) => (
            <option key={filename} value={filename}>
              {filename}
            </option>
          ))}
        </select>
      </label>
      <label>
        Page number
        <input
          aria-label="Page number"
          min="1"
          onChange={(event) => setPage(event.target.value)}
          required
          type="number"
          value={page}
        />
      </label>
      <label>
        Exact quote from the page
        <textarea
          aria-label="Exact quote from the page"
          onChange={(event) => setQuote(event.target.value)}
          required
          rows="3"
          value={quote}
        />
      </label>
      <button
        disabled={disabled || !document || !page || !quote.trim()}
        type="submit"
      >
        Submit evidence
      </button>
    </form>
  );
}

function Message({
  message,
  displayName,
  onQuickReply,
  busy,
  isLastMessage,
}) {
  const isUser = message.role === "user";
  const content = message.content || "";
  const citation = isUser ? null : content.match(sourcesPattern);
  const isEvidenceRequest =
    !isUser && content.startsWith(evidenceRequestMarker);
  const evidenceDocuments = isEvidenceRequest
    ? getEvidenceDocuments(content)
    : [];
  const messageContent = isEvidenceRequest
    ? getEvidenceMessage(content)
    : citation
      ? content.slice(0, citation.index)
      : content;

  return (
    <article className={`message-row ${isUser ? "from-user" : ""}`}>
      {isUser ? (
        <Avatar name={displayName} small />
      ) : (
        <div className="assistant-avatar">
          <Brand compact />
        </div>
      )}
      <div className="message-body">
        <div className="message-meta">
          <strong>{isUser ? displayName : "HR Assistant"}</strong>
          <span>{isUser ? "YOU" : "PEOPLE & CULTURE"}</span>
        </div>
        <p>{messageContent}</p>
        {citation && (
          <small className="message-source">
            {citation[1]}: {citation[2]}
          </small>
        )}
        {!isUser && isLastMessage && content.includes(webSearchOffer) && (
          <div className="web-search-choices" aria-label="Web search choice">
            <button
              type="button"
              disabled={busy}
              onClick={() => onQuickReply("Yes")}
            >
              Yes, search
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onQuickReply("No")}
            >
              No, thanks
            </button>
          </div>
        )}
        {isEvidenceRequest && isLastMessage && evidenceDocuments.length > 0 && (
          <EvidenceForm
            documents={evidenceDocuments}
            disabled={busy}
            onSubmit={onQuickReply}
          />
        )}
      </div>
    </article>
  );
}

export default function MessageList({
  messages,
  displayName,
  busy,
  feedRef,
  onQuickReply,
}) {
  return (
    <div className="message-list" ref={feedRef} aria-live="polite">
      <div className="conversation-date">YOUR CONVERSATION</div>
      {messages.map((message, index) => (
        <Message
          key={message.localId || `${index}-${message.role}`}
          message={message}
          displayName={displayName}
          busy={busy}
          onQuickReply={onQuickReply}
          isLastMessage={index === messages.length - 1}
        />
      ))}
      {busy && (
        <article className="message-row">
          <div className="assistant-avatar">
            <Brand compact />
          </div>
          <div className="typing-indicator" aria-label="Assistant is typing">
            <i />
            <i />
            <i />
          </div>
        </article>
      )}
    </div>
  );
}
