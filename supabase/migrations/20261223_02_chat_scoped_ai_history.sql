-- Partition AI conversation history by both Telegram user and chat.
-- Historical rows remain chat_id NULL because their originating chat cannot be
-- reconstructed reliably. The application only loads rows for an explicit chat_id.

alter table public.chat_history
    add column if not exists chat_id bigint;

create index if not exists chat_history_user_chat_created_idx
    on public.chat_history (user_id, chat_id, created_at desc, id desc);

comment on column public.chat_history.chat_id is
    'Telegram chat ID. NULL is reserved for legacy history with unknown chat provenance.';

notify pgrst, 'reload schema';
