with current_plan as (
    select member_id, plan_code
    from {{ ref('stg_eligibility') }}
    qualify row_number() over (partition by member_id order by coverage_start desc) = 1
)

select
    m.member_id,
    m.date_of_birth,
    date_diff('year', m.date_of_birth, cast('{{ var("data_cutoff") }}' as date))   as age,
    case
        when date_diff('year', m.date_of_birth, cast('{{ var("data_cutoff") }}' as date)) < 18 then '0-17'
        when date_diff('year', m.date_of_birth, cast('{{ var("data_cutoff") }}' as date)) < 45 then '18-44'
        when date_diff('year', m.date_of_birth, cast('{{ var("data_cutoff") }}' as date)) < 65 then '45-64'
        else '65+'
    end                                                                             as age_band,
    m.gender,
    m.state,
    c.plan_code                                                                     as current_plan_code
from {{ ref('stg_members') }} m
left join current_plan c using (member_id)
