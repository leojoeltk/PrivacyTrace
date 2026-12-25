-- PRIVACYTRACE PostgreSQL Initialization
-- Executed automatically on first container startup.
-- Provides UUID generation and case-insensitive text support.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
