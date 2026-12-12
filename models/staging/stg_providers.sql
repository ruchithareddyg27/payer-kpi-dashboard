select
    npi,
    provider_name,
    specialty,
    state
from {{ source('raw', 'providers') }}
