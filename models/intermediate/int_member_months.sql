-- One row per member per month of coverage. Mid-month convention: a member counts in a month if covered on the 15th.
with months as (
    select cast(unnest(generate_series(
        (select date_trunc('month', min(coverage_start)) from {{ ref('stg_eligibility') }}),
        date_trunc('month', cast('{{ var("data_cutoff") }}' as date)),
        interval 1 month)) as date) as month
)

select
    e.member_id,
    m.month,
    e.plan_code
from months m
join {{ ref('stg_eligibility') }} e
    on m.month + interval 14 day between e.coverage_start and e.coverage_end
