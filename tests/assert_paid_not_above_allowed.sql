select claim_id, allowed_amount, paid_amount
from {{ ref('fct_claims') }}
where paid_amount > allowed_amount + 0.01
