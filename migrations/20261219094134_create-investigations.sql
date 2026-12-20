-- Investigations table: progress + diagnosis + history in one.
CREATE TABLE public.investigations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL DEFAULT 'running',
  progress_step text,
  root_cause text,
  explanation text,
  fix text,
  kubectl_command text,
  prevention text,
  namespace text,
  confidence int,
  error text
);

ALTER TABLE public.investigations ENABLE ROW LEVEL SECURITY;

CREATE POLICY investigations_select_own ON public.investigations
  FOR SELECT TO authenticated
  USING (user_id = (SELECT auth.uid()));

CREATE POLICY investigations_insert_own ON public.investigations
  FOR INSERT TO authenticated
  WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY investigations_update_own ON public.investigations
  FOR UPDATE TO authenticated
  USING (user_id = (SELECT auth.uid()))
  WITH CHECK (user_id = (SELECT auth.uid()));

-- Realtime channel pattern for progress updates.
INSERT INTO realtime.channels (pattern, description, enabled)
VALUES ('investigation:%', 'Investigation progress updates', true)
ON CONFLICT (pattern) DO UPDATE
SET description = EXCLUDED.description,
    enabled = EXCLUDED.enabled;

-- Only the investigation owner may subscribe to its channel.
ALTER TABLE realtime.channels ENABLE ROW LEVEL SECURITY;

CREATE POLICY investigation_channels_owner ON realtime.channels
  FOR SELECT TO authenticated
  USING (
    pattern = 'investigation:%'
    AND EXISTS (
      SELECT 1 FROM public.investigations i
      WHERE i.id = NULLIF(split_part(realtime.channel_name(), ':', 2), '')::uuid
        AND i.user_id = (SELECT auth.uid())
    )
  );

-- Publish progress on every row update (backend PATCHes via service key).
CREATE OR REPLACE FUNCTION public.notify_investigation_progress()
RETURNS TRIGGER AS $$
BEGIN
  PERFORM realtime.publish(
    'investigation:' || NEW.id::text,
    'progress',
    to_jsonb(NEW)
  );
  RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER investigation_progress_trigger
AFTER UPDATE ON public.investigations
FOR EACH ROW
EXECUTE FUNCTION public.notify_investigation_progress();
