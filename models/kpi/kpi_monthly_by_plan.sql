with mm as (
    select month, plan_code, count(*) as member_months
    from {{ ref('fct_member_months') }}
    group by month, plan_code
),

claims as (
    select
        service_month                                               as month,
        plan_code,
        count(*)                                                    as claims,
        sum(allowed_amount)                                         as allowed,
        count(*) filter (where status = 'denied')                   as denied,
        count(*) filter (where status in ('paid', 'denied'))        as adjudicated
    from {{ ref('fct_claims') }}
    group by service_month, plan_code
)

select
    d.month,
    d.month_label,
    d.is_complete,
    mm.plan_code,
    mm.member_months,
    c.claims,
    round(c.allowed / mm.member_months, 2)                          as allowed_pmpm,
    round(c.claims * 12000.0 / mm.member_months, 1)                 as claims_per_1000,
    round(c.denied::double / nullif(c.adjudicated, 0), 4)           as denial_rate
from {{ ref('dim_month') }} d
join mm using (month)
left join claims c using (month, plan_code)
order by d.month, mm.plan_code
