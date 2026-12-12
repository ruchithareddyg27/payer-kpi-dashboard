-- Every claim must fall in a month where the member was covered by the plan on the claim.
select c.claim_id, c.member_id, c.service_month, c.plan_code
from {{ ref('fct_claims') }} c
left join {{ ref('fct_member_months') }} mm
    on mm.member_id = c.member_id and mm.month = c.service_month and mm.plan_code = c.plan_code
where mm.member_id is null
