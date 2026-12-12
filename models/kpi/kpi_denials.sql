-- Denials by the month they were decided and by reason, plus the advanced-imaging subset (prior-auth rule from Mar 2026).
select
    adjudicated_month                                                           as month,
    coalesce(denial_code, 'PAID')                                               as outcome,
    any_value(denial_reason)                                                    as reason,
    count(*)                                                                    as claims,
    count(*) filter (where has_advanced_imaging)                                as imaging_claims
from {{ ref('fct_claims') }}
where status in ('paid', 'denied')
group by 1, 2
order by 1, 2
