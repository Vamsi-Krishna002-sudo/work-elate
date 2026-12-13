PRAGMA foreign_keys = ON;
-- Build all tables, indexes and imported data in one atomic transaction.
BEGIN;

CREATE TABLE staff (
    org TEXT, id TEXT, name TEXT NOT NULL, email TEXT NOT NULL,
    role TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0, 1)),
    PRIMARY KEY (org, id)
) STRICT;

CREATE TABLE documents (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, effective INTEGER NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, author TEXT, docket TEXT NOT NULL,
    parent TEXT, status TEXT NOT NULL, text TEXT NOT NULL, series TEXT,
    revision INTEGER, lot TEXT, access_ends INTEGER,
    PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX document_history ON documents(org, room, at, id);

CREATE TABLE tasks (
    org TEXT, id TEXT, room TEXT NOT NULL, at INTEGER NOT NULL, due INTEGER NOT NULL,
    source TEXT NOT NULL, origin TEXT NOT NULL, owner TEXT NOT NULL,
    title TEXT NOT NULL, summary TEXT NOT NULL,
    PRIMARY KEY (org, id),
    FOREIGN KEY (org, room, source) REFERENCES documents(org, room, id),
    FOREIGN KEY (org, owner) REFERENCES staff(org, id)
) STRICT;

CREATE TABLE questions (
    org TEXT, id TEXT, viewer TEXT NOT NULL, task TEXT NOT NULL,
    at INTEGER NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (org, id),
    FOREIGN KEY (org, task) REFERENCES tasks(org, id)
) STRICT;
CREATE INDEX question_lookup ON questions(id);
CREATE INDEX question_timeline ON questions(org, task, viewer, at, id);

CREATE TABLE mail (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, thread TEXT NOT NULL,
    sender TEXT NOT NULL, "to" TEXT NOT NULL, subject TEXT NOT NULL,
    body TEXT NOT NULL, delivery TEXT NOT NULL,
    PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX mail_history ON mail(org, room, at, id);

-- Keep unresolved file references. Only a scoped join can establish a match.
CREATE TABLE mail_attachments (
    org TEXT, room TEXT, mail_id TEXT, position INTEGER, document_id TEXT NOT NULL,
    PRIMARY KEY (org, room, mail_id, position),
    FOREIGN KEY (org, room, mail_id) REFERENCES mail(org, room, id)
) STRICT;

CREATE TABLE access (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL,
    viewer TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX access_history ON access(org, room, viewer, at DESC, (state='grant'));

CREATE TABLE chat (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, writer TEXT NOT NULL,
    link TEXT NOT NULL, text TEXT NOT NULL, PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX chat_history ON chat(org, room, link, at, id);

CREATE TABLE policy (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, vp TEXT NOT NULL,
    finance TEXT NOT NULL, max_bps INTEGER NOT NULL, year_one_limit INTEGER NOT NULL,
    note TEXT NOT NULL, PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX policy_history ON policy(org, room, at, id);

CREATE TABLE signoffs (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, quote TEXT NOT NULL,
    "by" TEXT NOT NULL, decision TEXT NOT NULL, PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX vote_history ON signoffs(org, room, at, id);

CREATE TABLE handoffs (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, task TEXT NOT NULL,
    "to" TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX handoff_history ON handoffs(org, room, task, at, id);

CREATE TABLE reminders (
    org TEXT, room TEXT, id TEXT, at INTEGER NOT NULL, task TEXT NOT NULL,
    owner TEXT NOT NULL, due INTEGER NOT NULL, status TEXT NOT NULL,
    PRIMARY KEY (org, room, id)
) STRICT;
CREATE INDEX reminder_history ON reminders(org, room, task, at, id);
