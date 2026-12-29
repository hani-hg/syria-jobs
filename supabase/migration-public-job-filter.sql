-- إصلاح تسرب الأخبار/السجلات القديمة إلى صفحة الوظائف.
-- نفّذ هذا الملف مرة واحدة في Supabase SQL Editor.

drop function if exists public.list_public_jobs();
create or replace function public.list_public_jobs()
returns table (
  id uuid, listing_type text, title text, company text, governorate text,
  field text, "type" text, deadline date, source text, description text,
  contact text, contact_whatsapp text, contact_email text, experience text,
  work_arrangement text, view_count bigint, created_at timestamptz
)
language sql stable security definer
set search_path = pg_catalog, public, pg_temp
as $$
  select job.id, job.listing_type, job.title, job.company, job.governorate,
    job.field, job.type, job.deadline, job.source, job.description,
    case when job.contact_public then job.contact else null::text end,
    case when job.contact_public then job.contact_whatsapp else null::text end,
    case when job.contact_public then job.contact_email else null::text end,
    job.experience, job.work_arrangement, job.view_count, job.created_at
  from public.job_submissions as job
  where job.status = 'approved'
    and job.listing_type in ('job','seeker')
    and job.type in ('حكومي','خاص')
    and job.deadline >= current_date
  order by job.created_at desc;
$$;
revoke all on function public.list_public_jobs() from public, anon, authenticated;
grant execute on function public.list_public_jobs() to anon, authenticated;
