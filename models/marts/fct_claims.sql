with lines as (
    select
        claim_id,
        count(*)                                                        as line_count,
        sum(allowed_amount)                                             as line_allowed,
        bool_or(cpt_code in ('70553', '73721', '71250'))                as has_advanced_imaging
    from {{ ref('stg_claim_lines') }}
    group by claim_id
)

select
    c.claim_id,
    c.member_id,
    c.npi,
    p.specialty,
    c.plan_code,
    c.service_date,
    c.service_month,
    c.received_date,
    date_trunc('month', c.received_date)::date                          as received_month,
    c.adjudicated_date,
    date_trunc('month', c.adjudicated_date)::date                       as adjudicated_month,
    c.status,
    c.denial_code,
    c.denial_reason,
    c.billed_amount,
    c.allowed_amount,
    c.paid_amount,
    l.line_count,
    l.line_allowed,
    l.has_advanced_imaging,
    c.days_to_receive,
    c.days_to_adjudicate,
    c.days_to_adjudicate <= 30                                          as adjudicated_within_30_days
from {{ ref('stg_claims') }} c
join lines l using (claim_id)
left join {{ ref('dim_provider') }} p using (npi)
