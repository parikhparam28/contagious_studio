-- Production PostgreSQL 16 Schema for Contagious Autonomous CMO Platform
-- Supports Multi-Tenant Row-Level Security (RLS), pgvector Brand Memory, and Double-Entry Credit Ledger.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    plan_tier TEXT NOT NULL DEFAULT 'pro' CHECK (plan_tier IN ('starter', 'pro', 'ultimate')),
    stripe_customer_id TEXT,
    ad_spend_fee_bps INTEGER NOT NULL DEFAULT 1000, -- 1500=15%, 1000=10%, 500=5%
    overage_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    overage_cap_cents INTEGER NOT NULL DEFAULT 10000,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS workspaces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    domain_url TEXT,
    monthly_budget_cents INTEGER NOT NULL DEFAULT 300000,
    autopilot_mode TEXT NOT NULL DEFAULT 'bounded_autopilot' CHECK (autopilot_mode IN ('copilot', 'bounded_autopilot')),
    primary_goal TEXT NOT NULL DEFAULT 'purchases' CHECK (primary_goal IN ('purchases', 'leads', 'installs')),
    target_cpa_cents INTEGER NOT NULL DEFAULT 3000,
    target_roas NUMERIC(6,2) NOT NULL DEFAULT 3.20,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS brand_kits (
    workspace_id UUID PRIMARY KEY REFERENCES workspaces(id) ON DELETE CASCADE,
    brand_name TEXT NOT NULL,
    tagline TEXT,
    tone_of_voice TEXT NOT NULL,
    colors_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    fonts_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    products_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    icps_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    banned_claims_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    brand_embedding vector(768),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS credit_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(id) ON DELETE SET NULL,
    tx_type TEXT NOT NULL CHECK (tx_type IN ('grant', 'reserve', 'commit', 'refund', 'overage')),
    amount INTEGER NOT NULL,
    reference_id TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, tx_type, reference_id)
);

CREATE TABLE IF NOT EXISTS ad_connections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider TEXT NOT NULL CHECK (provider IN ('meta_ads', 'google_ads', 'youtube_ads', 'ctv_dsp', 'resend', 'lob', 'stripe')),
    account_label TEXT NOT NULL,
    encrypted_credentials TEXT NOT NULL, -- KMS envelope encrypted JSON
    status TEXT NOT NULL DEFAULT 'connected',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS creatives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    format TEXT NOT NULL CHECK (format IN ('ugc_video', 'static_ad', 'carousel', 'ctv_spot', 'motion_ad')),
    aspect_ratio TEXT NOT NULL DEFAULT '9:16',
    hook_text TEXT NOT NULL,
    script_json JSONB NOT NULL,
    media_url TEXT NOT NULL,
    thumbnail_url TEXT,
    qa_score INTEGER NOT NULL DEFAULT 0,
    qa_notes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'ready',
    credits_cost INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS landing_pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    icp_name TEXT NOT NULL,
    headline TEXT NOT NULL,
    html_content TEXT NOT NULL,
    pixel_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published',
    views INTEGER NOT NULL DEFAULT 0,
    conversions INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('meta_ads', 'google_ads', 'youtube_ads', 'streaming_tv', 'email_outreach', 'direct_mail', 'social_organic')),
    status TEXT NOT NULL DEFAULT 'paused' CHECK (status IN ('draft', 'paused', 'active', 'completed')),
    daily_budget_cents INTEGER NOT NULL DEFAULT 5000,
    spend_cents INTEGER NOT NULL DEFAULT 0,
    revenue_cents INTEGER NOT NULL DEFAULT 0,
    impressions INTEGER NOT NULL DEFAULT 0,
    clicks INTEGER NOT NULL DEFAULT 0,
    conversions INTEGER NOT NULL DEFAULT 0,
    frequency NUMERIC(5,2) NOT NULL DEFAULT 1.00,
    creative_id UUID REFERENCES creatives(id) ON DELETE SET NULL,
    landing_page_id UUID REFERENCES landing_pages(id) ON DELETE SET NULL,
    external_campaign_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    agent_name TEXT NOT NULL,
    action_type TEXT NOT NULL,
    summary TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'dismissed', 'executed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    agent_name TEXT NOT NULL,
    workflow_name TEXT NOT NULL,
    status TEXT NOT NULL,
    input_json JSONB NOT NULL,
    output_json JSONB NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS memberships (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'owner',
    PRIMARY KEY (user_id, org_id)
);

CREATE TABLE IF NOT EXISTS outreach_leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    outreach_id TEXT NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    company TEXT,
    role TEXT,
    address_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'enrolled',
    current_step INTEGER NOT NULL DEFAULT 0,
    next_send_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS stripe_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Enable Row-Level Security for multi-tenant isolation
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE creatives ENABLE ROW LEVEL SECURITY;
ALTER TABLE landing_pages ENABLE ROW LEVEL SECURITY;
