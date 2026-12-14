-- Restricted tiers come from tenant config (synced at boot), not from the schema. Remove the tier seeded by 001.
DELETE FROM rls_tier_roles;
