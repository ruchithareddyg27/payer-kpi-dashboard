select
    member_id,
    plan_code,
    cast(coverage_start as date)                                as coverage_start,
    coalesce(cast(coverage_end as date), date '9999-12-31')     as coverage_end,
    coverage_end is null                                        as is_active
from {{ source('raw', 'eligibility') }}
