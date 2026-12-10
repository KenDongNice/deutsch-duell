-- Bảng xếp hạng cho Deutsch & English Duel
-- Dán toàn bộ file này vào Supabase > SQL Editor > New query, rồi bấm Run.

create table if not exists public.scores (
  id bigint generated always as identity primary key,
  name text not null check (char_length(btrim(name)) between 1 and 16),
  lang text not null check (lang in ('de','en')),
  lv text not null check (lv in ('A1','A2','B1','B2')),
  nq int not null check (nq in (10,15,20)),
  tl int not null check (tl in (5,8)),
  hero text not null default 'minh' check (char_length(hero) <= 12),
  score int not null check (score between 0 and 6000),
  correct int not null check (correct between 0 and 20),
  total int not null check (total between 1 and 20 and correct <= total),
  created_at timestamptz not null default now()
);

create index if not exists scores_board on public.scores (lang, lv, nq, score desc);

alter table public.scores enable row level security;

-- Ai cũng xem được bảng xếp hạng
drop policy if exists "scores read" on public.scores;
create policy "scores read" on public.scores for select to anon using (true);

-- Ai cũng gửi được điểm mới, nhưng không sửa hay xóa được điểm của người khác
drop policy if exists "scores insert" on public.scores;
create policy "scores insert" on public.scores for insert to anon with check (true);

grant select, insert on public.scores to anon;
