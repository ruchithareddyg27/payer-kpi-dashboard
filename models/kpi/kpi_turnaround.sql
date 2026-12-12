-- Adjudication speed by decision month: median days from receipt to decision, and the share decided within 30 days.
select
    adjudicated_month                                                           as month,
    count(*)                                                                    as adjudicated,
    median(days_to_adjudicate)                                                  as median_days,
    round(quantile_cont(days_to_adjudicate, 0.9), 1)                            as p90_days,
    round(avg(adjudicated_within_30_days::int), 4)                              as within_30_days
from {{ ref('fct_claims') }}
where status in ('paid', 'denied')
  and adjudicated_month <= date_trunc('month', cast('{{ var("data_cutoff") }}' as date))
group by 1
order by 1
