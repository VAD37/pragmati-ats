-- New second checks identify the exact masked model request they assessed.
ALTER TABLE second_pass ADD COLUMN IF NOT EXISTS request_key text;
