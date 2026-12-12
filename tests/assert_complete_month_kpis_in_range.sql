-- Sanity bounds on finished months: a PMPM or denial rate outside these ranges means a join or filter broke.
select month, allowed_pmpm, denial_rate
from {{ ref('kpi_monthly') }}
where is_complete
  and (allowed_pmpm not between 50 and 2000 or denial_rate not between 0 and 0.5)
