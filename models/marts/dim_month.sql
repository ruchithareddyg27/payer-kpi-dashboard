-- A month is "complete" once 60 days have passed since it ended: by then nearly all of its claims have been received.
select
    month,
    year(month)                                                         as year,
    quarter(month)                                                      as quarter,
    strftime(month, '%b %Y')                                            as month_label,
    (month + interval 1 month - interval 1 day + interval 60 day)
        <= cast('{{ var("data_cutoff") }}' as date)                     as is_complete
from (select distinct month from {{ ref('int_member_months') }})
