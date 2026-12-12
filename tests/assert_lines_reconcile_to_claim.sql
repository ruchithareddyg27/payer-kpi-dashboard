-- Header allowed amount must equal the sum of its lines (to the cent, allowing rounding).
select claim_id, allowed_amount, line_allowed
from {{ ref('fct_claims') }}
where abs(allowed_amount - line_allowed) > 0.05
