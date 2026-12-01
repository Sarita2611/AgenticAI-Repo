import React from "react";
import { Avatar, Brand } from "./Brand.jsx";

const sourcesPattern = /\n\n(Sources?): ([\s\S]+)$/;
const webSearchOffer =
  "Would you like me to search the web for a general answer? Reply yes or no.";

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
  const messageContent = citation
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
