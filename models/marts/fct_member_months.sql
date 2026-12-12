select
    mm.member_id,
    mm.month,
    mm.plan_code,
    d.age_band
from {{ ref('int_member_months') }} mm
join {{ ref('dim_member') }} d using (member_id)
