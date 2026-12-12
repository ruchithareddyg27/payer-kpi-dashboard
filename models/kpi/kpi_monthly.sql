-- Plan-wide KPIs by service month.
--   PMPM           = cost per member per month (allowed or paid / member months)
--   claims_per_1000 = annualized claims per 1,000 members (claims / member months * 12,000)
--   denial_rate    = denied / adjudicated claims
with mm as (
    select month, count(*) as member_months
    from {{ ref('fct_member_months') }}
    group by month
),

claims as (
    select
        service_month                                               as month,
        count(*)                                                    as claims,
        sum(allowed_amount)                                         as allowed,
        sum(paid_amount)                                            as paid,
        count(*) filter (where status = 'denied')                   as denied,
        count(*) filter (where status in ('paid', 'denied'))        as adjudicated,
        count(*) filter (where status = 'pending')                  as pending
    from {{ ref('fct_claims') }}
    group by service_month
)

select
    d.month,
    d.month_label,
    d.is_complete,
    mm.member_months,
    c.claims,
    round(c.allowed, 2)                                             as allowed,
    round(c.paid, 2)                                                as paid,
    round(c.allowed / mm.member_months, 2)                          as allowed_pmpm,
    round(c.paid / mm.member_months, 2)                             as paid_pmpm,
    round(c.claims * 12000.0 / mm.member_months, 1)                 as claims_per_1000,
    round(c.denied::double / nullif(c.adjudicated, 0), 4)           as denial_rate,
    c.pending
from {{ ref('dim_month') }} d
join mm using (month)
left join claims c using (month)
order by d.month
