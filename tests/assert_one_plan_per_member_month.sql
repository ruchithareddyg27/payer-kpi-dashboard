-- A member can hold only one plan in a given month.
select member_id, month, count(*) as plans
from {{ ref('fct_member_months') }}
group by member_id, month
having count(*) > 1
