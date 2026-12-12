select
    claim_id,
    member_id,
    npi,
    plan_code,
    cast(service_date as date)                                  as service_date,
    cast(received_date as date)                                 as received_date,
    cast(adjudicated_date as date)                              as adjudicated_date,
    status,
    denial_code,
    denial_reason,
    cast(billed_amount as decimal(12, 2))                       as billed_amount,
    cast(allowed_amount as decimal(12, 2))                      as allowed_amount,
    cast(paid_amount as decimal(12, 2))                         as paid_amount,
    date_trunc('month', cast(service_date as date))::date       as service_month,
    date_diff('day', cast(service_date as date), cast(received_date as date))         as days_to_receive,
    date_diff('day', cast(received_date as date), cast(adjudicated_date as date))     as days_to_adjudicate
from {{ source('raw', 'claims') }}
