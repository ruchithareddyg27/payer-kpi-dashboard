-- Last 12 complete months by specialty: where the money goes and where denials concentrate.
with window_months as (
    select month from {{ ref('dim_month') }} where is_complete order by month desc limit 12
)

select
    specialty,
    count(*)                                                                    as claims,
    round(sum(allowed_amount), 2)                                               as allowed,
    round(sum(allowed_amount) / sum(sum(allowed_amount)) over (), 4)            as share_of_allowed,
    round(avg(allowed_amount), 2)                                               as avg_allowed_per_claim,
    round((count(*) filter (where status = 'denied'))::double
          / nullif(count(*) filter (where status in ('paid', 'denied')), 0), 4) as denial_rate
from {{ ref('fct_claims') }}
where service_month in (select month from window_months)
group by specialty
order by allowed desc
