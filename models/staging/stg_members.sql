select
    member_id,
    cast(date_of_birth as date) as date_of_birth,
    gender,
    state
from {{ source('raw', 'members') }}
