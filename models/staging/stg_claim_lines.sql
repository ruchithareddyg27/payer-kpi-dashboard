select
    claim_id,
    line_no,
    cpt_code,
    units,
    cast(allowed_amount as decimal(12, 2)) as allowed_amount
from {{ source('raw', 'claim_lines') }}
